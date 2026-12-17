use std::collections::{HashMap, HashSet};
use std::borrow::Borrow;
use std::fmt;
use std::sync::{Arc, Mutex, Weak};
use sha3::Digest;
use uuid::Uuid;
use num_bigint::BigInt;
use num_traits::{Zero, One, Signed};
use num_integer::Integer;
use k256::{ProjectivePoint, Scalar, AffinePoint};
use k256::elliptic_curve::sec1::ToEncodedPoint;
use k256::elliptic_curve::PrimeField;
use crate::transcript_backend::{ChallengeSource, ScalarTranscript, TranscriptInput, TranscriptReader};


#[derive(Debug, Clone, PartialEq, Eq)]
pub enum TranscriptError {
    ElementAddedAfterChallenge(String, String),
    UnknownElementInChallenge(String, String),
    PlaintextNotInFirstChallenge,
    GeneratorNotInFirstChallenge,
    NotEveryProverMessagesIncluded,
    DuplicateElementsInChallenge,
    EmptyElementLabel,
    DuplicateElementLabel(String),
    UnknownElement(String),
    DifferentTranscripts,
    InspectionUnavailable,
    InspectionStatePoisoned,
    TypeError(String),
    /// a heuristic finding, not a proof that the protocol is insecure
    SuspiciousCrossRoundInteraction(String, String),
}

impl fmt::Display for TranscriptError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            TranscriptError::ElementAddedAfterChallenge(name, category) => write!(
                f,
                "Element '{}' (category={}) was added after the first challenge and was not included in that challenge.",
                name, category
            ),
            TranscriptError::UnknownElementInChallenge(challenge_name, element_name) => write!(
                f, "Challenge '{}' uses unknown element '{}'!", challenge_name, element_name
            ),
            TranscriptError::PlaintextNotInFirstChallenge => write!(f, "Plaintext was not included in the first challenge!"),
            TranscriptError::GeneratorNotInFirstChallenge => write!(f, "Generator-element was not included in the first challenge!"),
            TranscriptError::NotEveryProverMessagesIncluded => write!(f, "Not every prover's message was included in the challenge!"),
            TranscriptError::DuplicateElementsInChallenge => write!(f, "Challenge has duplicate objects to hash!"),
            TranscriptError::EmptyElementLabel => write!(f, "Transcript element label cannot be empty!"),
            TranscriptError::DuplicateElementLabel(label) => write!(f, "Transcript element label '{}' is already registered!", label),
            TranscriptError::UnknownElement(label) => write!(f, "Transcript element '{}' is not registered!", label),
            TranscriptError::TypeError(msg) => write!(f, "{}", msg),
            TranscriptError::DifferentTranscripts => write!(f, "Objects from different transcripts cannot interact!"),
            TranscriptError::InspectionUnavailable => write!(f, "The value's inspection context is unavailable!"),
            TranscriptError::InspectionStatePoisoned => write!(f, "The inspection state cannot be accessed after a panic!"),
            TranscriptError::SuspiciousCrossRoundInteraction(o1, o2) => write!(f,
                "Suspicious interaction between '{}' and '{}': no sufficiently late challenge in the observed computation", o1, o2),
        }
    }
}

impl std::error::Error for TranscriptError {}

/// preserve the original error from a native transcript operation or inspection
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum NativeTranscriptError<E> {
    Inspection(TranscriptError),
    Native(E),
}

impl<E> From<TranscriptError> for NativeTranscriptError<E> {
    fn from(error: TranscriptError) -> Self {
        Self::Inspection(error)
    }
}

impl<E: fmt::Display> fmt::Display for NativeTranscriptError<E> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Inspection(error) => write!(f, "Transcript inspection failed: {error}"),
            Self::Native(error) => write!(f, "Native transcript operation failed: {error}"),
        }
    }
}

impl<E: std::error::Error + 'static> std::error::Error for NativeTranscriptError<E> {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        match self {
            Self::Inspection(error) => Some(error),
            Self::Native(error) => Some(error),
        }
    }
}


#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum InspectionMode {
    /// enforce validation and apply the configured policy to round-provenance findings
    Full,
    /// preserve transcript operations without applying security checks
    Disabled,
}

/// select how full inspection reports suspicious cross-round interactions
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub enum CrossRoundPolicy {
    /// reject a suspicious interaction before running its arithmetic
    #[default]
    Error,
    /// retain a warning and allow arithmetic without changing its provenance
    Warning,
}

/// a heuristic finding, not a confirmed vulnerability
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CrossRoundWarning {
    /// none for an explicit check that does not perform arithmetic
    pub operation_id: Option<usize>,
    pub left: String,
    pub right: String,
}

impl fmt::Display for CrossRoundWarning {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        if let Some(operation_id) = self.operation_id {
            write!(f, "Operation #{operation_id}: ")?;
        }
        write!(f,
            "Suspicious interaction between '{}' and '{}': no sufficiently late challenge in the observed computation",
            self.left, self.right
        )
    }
}


#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum ObjectCategory {
    Commitment, 
    Pubkey, 
    Message, 
    Challenge, 
    Response, 
    Generator, 
    Constant,
}

impl fmt::Display for ObjectCategory {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        let s = match self {
            ObjectCategory::Commitment => "commitment",
            ObjectCategory::Pubkey => "pubkey",
            ObjectCategory::Message => "message",
            ObjectCategory::Challenge => "challenge",
            ObjectCategory::Response => "response",
            ObjectCategory::Generator => "generator",
            ObjectCategory::Constant => "const",
        };
        write!(f, "{}", s)
    }
}


#[derive(Debug, Clone)]
pub enum Value {
    Integer(BigInt),
    Point(ProjectivePoint),
    List(Vec<Value>),
}

impl PartialEq for Value {
    fn eq(&self, other: &Self) -> bool {
        match (self, other) {
            (Value::Integer(a), Value::Integer(b)) => a == b,
            (Value::Point(a), Value::Point(b)) => a == b,
            (Value::List(a), Value::List(b)) => a == b,
            _ => false,
        }
    }
}

impl Value {
    pub fn int<I: Into<BigInt>>(v: I) -> Self { Value::Integer(v.into()) }
    pub fn point(p: ProjectivePoint) -> Self { Value::Point(p) }
}

impl From<BigInt> for Value {
    fn from(value: BigInt) -> Self {
        Self::Integer(value)
    }
}

impl From<ProjectivePoint> for Value {
    fn from(value: ProjectivePoint) -> Self {
        Self::Point(value)
    }
}

impl From<Vec<Value>> for Value {
    fn from(value: Vec<Value>) -> Self {
        Self::List(value)
    }
}


pub fn secp256k1_order() -> BigInt {
    BigInt::parse_bytes(b"FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141", 16).unwrap()
}

pub fn bigint_to_scalar(n: &BigInt) -> Scalar {
    let order = secp256k1_order();
    let reduced = n.mod_floor(&order);
    let (_, mut bytes) = reduced.to_bytes_be();
    if bytes.len() < 32 {
        let mut padded = vec![0u8; 32 - bytes.len()];
        padded.extend_from_slice(&bytes);
        bytes = padded;
    }
    let arr: [u8; 32] = bytes.try_into().expect("Scalar must be 32 bytes after reduction!");
    let fb = k256::FieldBytes::from(arr);
    Option::<Scalar>::from(Scalar::from_repr(fb))
        .expect("Valid scalar bytes after reduction")
}

pub fn serialize_point(p: &ProjectivePoint) -> Option<([u8; 32], [u8; 32])> {
    let aff: AffinePoint = p.to_affine();
    let enc = aff.to_encoded_point(false);
    if enc.is_identity() { return None; }
    let x = enc.x()?;
    let y = enc.y()?;
    let mut xa = [0u8; 32]; xa.copy_from_slice(x);
    let mut ya = [0u8; 32]; ya.copy_from_slice(y);
    Some((xa, ya))
}

/// arithmetic checks transcript identity and a heuristic round-provenance policy before recording its origin
///
/// cloning preserves origin identity, while arithmetic creates a new origin without changing transcript bytes
/// full inspection requires the owning inspector to remain alive
///
/// external code cannot construct a tagged value or replace its value or transcript id
///
/// ```compile_fail
/// use fs_vuln_detection::{TaggedValue, Value};
///
/// let forged = TaggedValue {
///     value: Value::int(1),
///     transcript_id: todo!()
/// };
/// ```
///
/// arithmetic accepts only values already tagged by a transcript
///
/// ```compile_fail
/// use fs_vuln_detection::{TranscriptInspector, Value};
/// use num_bigint::BigInt;
///
/// let mut transcript = TranscriptInspector::new(b"compile-time-check");
/// let tagged = transcript.add_constant("tagged", Value::int(1)).unwrap();
/// let result = tagged + BigInt::from(2);
/// ```
#[derive(Debug, Clone)]
pub struct TaggedValue<T = Value> {
    /// algebraic value owned by this wrapper
    pub(crate) value: T,
    /// id of the only transcript in which this value may participate
    pub(crate) transcript_id: Uuid,
    /// opaque identity in the inspector's journal, absent when inspection is disabled
    origin_id: Option<usize>,
    /// non-owning connection to inspection metadata, never to another arithmetic wrapper
    inspection: Weak<Mutex<OriginJournal>>,
}

impl<T> TaggedValue<T> {
    pub(crate) fn new(value: T, transcript_id: Uuid) -> Self {
        Self { 
            value, 
            transcript_id,
            origin_id: None,
            inspection: Weak::new()
        } 
    }

    /// return the wrapped value
    pub fn value(&self) -> &T {
        &self.value
    }

    /// consume the wrapper and return its value, discarding its tracked origin
    pub fn into_value(self) -> T {
        self.value
    }

    fn ensure_same_transcript_id<U>(&self, other: &TaggedValue<U>) -> Result<(), TranscriptError> {
        if self.transcript_id != other.transcript_id {
            Err(TranscriptError::DifferentTranscripts)
        } else { Ok(()) }
    }

    // keep journal bookkeeping out of the disabled arithmetic path
    #[inline(never)]
    fn record_origin<U>(
        &self,
        operation: OriginOperation,
        compute: impl FnOnce() -> Result<U, TranscriptError>
    ) -> Result<(U, usize), TranscriptError> {
        let inspection = self.inspection.upgrade()
            .ok_or(TranscriptError::InspectionUnavailable)?;
        Self::record_origin_in(&inspection, operation, compute)
    }

    // inline the borrowed path so the caller can specialize validation for its operation
    // borrow a matching owner's journal without extending its lifetime or changing foreign operands
    #[inline(always)]
    fn record_origin_with_inspector<B, U>(
        &self,
        inspector: &TranscriptInspector<B>,
        operation: OriginOperation,
        compute: impl FnOnce() -> Result<U, TranscriptError>
    ) -> Result<(U, usize), TranscriptError> {
        if std::ptr::eq(self.inspection.as_ptr(), Arc::as_ptr(&inspector.inspection)) {
            Self::record_origin_in(&inspector.inspection, operation, compute)
        } else {
            self.record_origin(operation, compute)
        }
    }

    #[inline(always)]
    fn record_origin_in<U>(
        inspection: &Mutex<OriginJournal>,
        operation: OriginOperation,
        compute: impl FnOnce() -> Result<U, TranscriptError>
    ) -> Result<(U, usize), TranscriptError> {
        // only the round summary crosses the callback alongside the original operation
        let rounds = {
            let origins = inspection.lock()
                .map_err(|_| TranscriptError::InspectionStatePoisoned)?;
            ValueOrigin::operation_rounds(&operation, &origins)?
        };
        // evaluate native arithmetic after validation and outside the journal lock
        let value = compute()?;
        let mut origins = inspection.lock()
            .map_err(|_| TranscriptError::InspectionStatePoisoned)?;
        let origin_id = origins.push(ValueOrigin { operation, rounds });
        Ok((value, origin_id))
    }

    #[inline(always)]
    fn tag_result<U>(&self, value: U, origin_id: Option<usize>) -> TaggedValue<U> {
        TaggedValue {
            value,
            transcript_id: self.transcript_id,
            origin_id,
            inspection: if origin_id.is_some() { self.inspection.clone() } else { Weak::new() }
        }
    }

    #[inline(always)]
    fn binary_operation<U>(
        &self,
        other: &TaggedValue<U>,
        operation: fn(usize, usize) -> OriginOperation
    ) -> Result<Option<OriginOperation>, TranscriptError> {
        self.ensure_same_transcript_id(other)?;
        if self.transcript_id.is_nil() {
            return Ok(None);
        }
        let left = self.origin_id.ok_or(TranscriptError::InspectionUnavailable)?;
        let right = other.origin_id.ok_or(TranscriptError::InspectionUnavailable)?;
        if !Weak::ptr_eq(&self.inspection, &other.inspection) {
            return Err(TranscriptError::DifferentTranscripts);
        }
        Ok(Some(operation(left, right)))
    }

    #[inline(always)]
    fn binary_result<U, V>(
        &self,
        other: &TaggedValue<U>,
        operation: fn(usize, usize) -> OriginOperation,
        compute: impl FnOnce() -> Result<V, TranscriptError>
    ) -> Result<(V, Option<usize>), TranscriptError> {
        let Some(operation) = self.binary_operation(other, operation)? else {
            return Ok((compute()?, None));
        };
        let (value, origin_id) = self.record_origin(operation, compute)?;
        Ok((value, Some(origin_id)))
    }

    #[inline(always)]
    fn binary_result_with_inspector<B, U, V>(
        &self,
        inspector: &TranscriptInspector<B>,
        other: &TaggedValue<U>,
        operation: fn(usize, usize) -> OriginOperation,
        compute: impl FnOnce() -> Result<V, TranscriptError>
    ) -> Result<(V, Option<usize>), TranscriptError> {
        let Some(operation) = self.binary_operation(other, operation)? else {
            return Ok((compute()?, None));
        };
        let (value, origin_id) = self.record_origin_with_inspector(inspector, operation, compute)?;
        Ok((value, Some(origin_id)))
    }

    #[inline(always)]
    fn record_binary<U, V>(
        &self,
        other: &TaggedValue<U>,
        operation: fn(usize, usize) -> OriginOperation,
        compute: impl FnOnce() -> Result<V, TranscriptError>
    ) -> Result<TaggedValue<V>, TranscriptError> {
        let (value, origin_id) = self.binary_result(other, operation, compute)?;
        Ok(self.tag_result(value, origin_id))
    }

    #[inline(always)]
    fn ternary_operation<U, V>(
        &self,
        second: &TaggedValue<U>,
        third: &TaggedValue<V>,
        operation: fn(usize, usize, usize) -> OriginOperation
    ) -> Result<Option<OriginOperation>, TranscriptError> {
        self.ensure_same_transcript_id(second)?;
        self.ensure_same_transcript_id(third)?;
        if self.transcript_id.is_nil() {
            return Ok(None);
        }
        let first_id = self.origin_id.ok_or(TranscriptError::InspectionUnavailable)?;
        let second_id = second.origin_id.ok_or(TranscriptError::InspectionUnavailable)?;
        let third_id = third.origin_id.ok_or(TranscriptError::InspectionUnavailable)?;
        if !Weak::ptr_eq(&self.inspection, &second.inspection)
            || !Weak::ptr_eq(&self.inspection, &third.inspection)
        {
            return Err(TranscriptError::DifferentTranscripts);
        }
        Ok(Some(operation(first_id, second_id, third_id)))
    }

    #[inline(always)]
    fn record_ternary<U, V, W>(
        &self,
        second: &TaggedValue<U>,
        third: &TaggedValue<V>,
        operation: fn(usize, usize, usize) -> OriginOperation,
        compute: impl FnOnce() -> Result<W, TranscriptError>
    ) -> Result<TaggedValue<W>, TranscriptError> {
        let Some(operation) = self.ternary_operation(second, third, operation)? else {
            return Ok(TaggedValue::new(compute()?, self.transcript_id));
        };
        let (value, origin_id) = self.record_origin(operation, compute)?;
        Ok(self.tag_result(value, Some(origin_id)))
    }

    #[inline(always)]
    fn record_unary<U>(
        &self,
        operation: impl FnOnce(usize) -> OriginOperation,
        compute: impl FnOnce() -> Result<U, TranscriptError>
    ) -> Result<TaggedValue<U>, TranscriptError> {
        if self.transcript_id.is_nil() {
            return Ok(TaggedValue::new(compute()?, self.transcript_id));
        }
        let operand = self.origin_id.ok_or(TranscriptError::InspectionUnavailable)?;
        let (value, origin_id) = self.record_origin(operation(operand), compute)?;
        Ok(self.tag_result(value, Some(origin_id)))
    }

    fn checked_add<U>(
        &self,
        other: &TaggedValue<U>
    ) -> Result<TaggedValue<<T as CheckedAdd<U>>::Output>, TranscriptError>
    where T: CheckedAdd<U> {
        self.record_binary(other, OriginOperation::Add, || {
            self.value.checked_add(&other.value)
        })
    }

    fn checked_sub<U>(
        &self,
        other: &TaggedValue<U>
    ) -> Result<TaggedValue<<T as CheckedSub<U>>::Output>, TranscriptError>
    where T: CheckedSub<U> {
        self.record_binary(other, OriginOperation::Sub, || {
            self.value.checked_sub(&other.value)
        })
    }

    fn checked_mul<U>(
        &self,
        other: &TaggedValue<U>
    ) -> Result<TaggedValue<<T as CheckedMul<U>>::Output>, TranscriptError>
    where T: CheckedMul<U> {
        self.record_binary(other, OriginOperation::Mul, || {
            self.value.checked_mul(&other.value)
        })
    }

    /// compute self * (left + right), inspecting all three operands as one operation
    /// preserve this arithmetic order and record only the completed result
    /// an observed challenge in any operand may cover the other inputs
    /// no source origin is changed and ordinary operators keep their immediate checks
    #[allow(private_bounds)]
    pub fn mul_sum<U, V, S, R>(
        &self,
        left: impl Borrow<TaggedValue<U>>,
        right: impl Borrow<TaggedValue<V>>
    ) -> Result<TaggedValue<R>, TranscriptError>
    where
        U: CheckedAdd<V, Output = S>,
        T: CheckedMul<S, Output = R>
    {
        let left = left.borrow();
        let right = right.borrow();
        self.record_ternary(left, right, OriginOperation::MulSum, || {
            let sum = left.value.checked_add(&right.value)?;
            self.value.checked_mul(&sum)
        })
    }

    /// compute (self - other) * factor as one checked operation without distributing the product
    /// all three inputs contribute to the check and only the completed result enters the journal
    /// ordinary subtraction and multiplication keep their immediate checks
    #[allow(private_bounds)]
    pub fn sub_mul<U, V, D, R>(
        &self,
        other: impl Borrow<TaggedValue<U>>,
        factor: impl Borrow<TaggedValue<V>>
    ) -> Result<TaggedValue<R>, TranscriptError>
    where
        T: CheckedSub<U, Output = D>,
        D: CheckedMul<V, Output = R>
    {
        let other = other.borrow();
        let factor = factor.borrow();
        self.record_ternary(other, factor, OriginOperation::SubMul, || {
            let difference = self.value.checked_sub(&other.value)?;
            difference.checked_mul(&factor.value)
        })
    }

    /// run a native componentwise batch operation once, preserving one source per output
    ///
    /// the callback must return output i as a unary transformation of input i and fixed parameters
    /// native batching may share intermediates, as in batch inversion, but must not mix logical outputs
    /// this is a trusted integration contract, not an automatically verified property of the callback
    /// no additional protocol operands may be captured by the callback
    /// all input contexts are validated before the callback and output lengths must match
    /// an empty batch still invokes the callback once and must produce an empty result
    pub fn map_batch<U>(
        inputs: &[Self],
        operation: impl FnOnce(&[T]) -> Vec<U>
    ) -> Result<Vec<TaggedValue<U>>, TranscriptError>
    where
        T: Clone
    {
        let Some(first) = inputs.first() else {
            let values = operation(&[]);
            if !values.is_empty() {
                return Err(TranscriptError::TypeError(
                    "A componentwise batch must return one value per input".to_string()
                ));
            }
            return Ok(Vec::new());
        };
        for input in inputs {
            first.ensure_same_transcript_id(input)?;
        }
        if first.transcript_id.is_nil() {
            let values: Vec<_> = inputs.iter().map(|input| input.value.clone()).collect();
            let outputs = operation(&values);
            if outputs.len() != inputs.len() {
                return Err(TranscriptError::TypeError(
                    "A componentwise batch must return one value per input".to_string()
                ));
            }
            return Ok(outputs.into_iter().map(|value| TaggedValue::new(value, Uuid::nil())).collect());
        }
        let inspection = first.inspection.upgrade()
            .ok_or(TranscriptError::InspectionUnavailable)?;
        let origins = {
            let journal = inspection.lock().map_err(|_| TranscriptError::InspectionStatePoisoned)?;
            inputs.iter().map(|input| {
                if !Weak::ptr_eq(&first.inspection, &input.inspection) {
                    return Err(TranscriptError::DifferentTranscripts);
                }
                let source = input.origin_id.ok_or(TranscriptError::InspectionUnavailable)?;
                ValueOrigin::from_operation(OriginOperation::NativeUnary(source), &journal)
            }).collect::<Result<Vec<_>, _>>()?
        };
        // execute native arithmetic outside the lock and append nothing until its shape is validated
        let values: Vec<_> = inputs.iter().map(|input| input.value.clone()).collect();
        let outputs = operation(&values);
        if outputs.len() != inputs.len() {
            return Err(TranscriptError::TypeError(
                "A componentwise batch must return one value per input".to_string()
            ));
        }
        let mut journal = inspection.lock().map_err(|_| TranscriptError::InspectionStatePoisoned)?;
        Ok(outputs.into_iter().zip(origins).map(|(value, origin)| TaggedValue {
            value,
            transcript_id: first.transcript_id,
            origin_id: Some(journal.push(origin)),
            inspection: first.inspection.clone()
        }).collect())
    }

    /// apply a native unary operation or conversion while preserving its operand's provenance
    /// the closure must not capture additional protocol operands, use zip_map for two tracked inputs
    pub fn map<U>(&self, operation: impl FnOnce(&T) -> U) -> Result<TaggedValue<U>, TranscriptError> {
        self.record_unary(OriginOperation::NativeUnary, || Ok(operation(&self.value)))
    }

    /// apply a native operation to two tracked operands after checking their interaction
    /// dependencies are limited to these operands, not additional values captured by the closure
    pub fn zip_map<U, V>(
        &self,
        other: &TaggedValue<U>,
        operation: impl FnOnce(&T, &U) -> V
    ) -> Result<TaggedValue<V>, TranscriptError> {
        self.record_binary(other, OriginOperation::NativeBinary, || {
            Ok(operation(&self.value, &other.value))
        })
    }
    /// apply map using an already borrowed inspector when it owns this value's journal
    ///
    /// this is an optional access hint, not a transfer to another transcript
    /// a different inspector falls back to the value's own context, including lifetime checks
    /// validation, callback execution outside the lock and append order match map
    /// the callback has the same explicit-operand contract as map
    #[inline(always)]
    pub fn map_with_inspector<B, U>(
        &self,
        inspector: &TranscriptInspector<B>,
        operation: impl FnOnce(&T) -> U
    ) -> Result<TaggedValue<U>, TranscriptError> {
        if self.transcript_id.is_nil() {
            return Ok(TaggedValue::new(operation(&self.value), self.transcript_id));
        }
        let operand = self.origin_id.ok_or(TranscriptError::InspectionUnavailable)?;
        let (value, origin_id) = self.record_origin_with_inspector(
            inspector, OriginOperation::NativeUnary(operand), || Ok(operation(&self.value))
        )?;
        Ok(self.tag_result(value, Some(origin_id)))
    }

    /// compute sub_mul with the same checks and history, borrowing a matching inspector
    /// a different inspector is only an unused hint and does not replace operand provenance
    #[allow(private_bounds)]
    #[inline(always)]
    pub fn sub_mul_with_inspector<B, U, V, D, R>(
        &self,
        inspector: &TranscriptInspector<B>,
        other: impl Borrow<TaggedValue<U>>,
        factor: impl Borrow<TaggedValue<V>>
    ) -> Result<TaggedValue<R>, TranscriptError>
    where
        T: CheckedSub<U, Output = D>,
        D: CheckedMul<V, Output = R>
    {
        let other = other.borrow();
        let factor = factor.borrow();
        let compute = || {
            let difference = self.value.checked_sub(&other.value)?;
            difference.checked_mul(&factor.value)
        };
        let Some(operation) = self.ternary_operation(other, factor, OriginOperation::SubMul)? else {
            return Ok(TaggedValue::new(compute()?, self.transcript_id));
        };
        let (value, origin_id) = self.record_origin_with_inspector(inspector, operation, compute)?;
        Ok(self.tag_result(value, Some(origin_id)))
    }

    /// perform add with the same checks, borrowing a matching inspector and consuming the right operand
    /// only its service link moves into the result, native operands retain their usual clone and drop behavior
    /// a different inspector falls back to the value's own context
    #[allow(private_bounds)]
    #[inline(always)]
    pub fn add_with_inspector<B, U, R>(
        &self,
        inspector: &TranscriptInspector<B>,
        other: TaggedValue<U>
    ) -> Result<TaggedValue<R>, TranscriptError>
    where T: CheckedAdd<U, Output = R> {
        let (value, origin_id) = match self.binary_operation(&other, OriginOperation::Add)? {
            Some(operation) => {
                let (value, id) = self.record_origin_with_inspector(inspector, operation, || {
                    self.value.checked_add(&other.value)
                })?;
                (value, Some(id))
            }
            None => (self.value.checked_add(&other.value)?, None)
        };
        Ok(TaggedValue {
            value,
            transcript_id: self.transcript_id,
            origin_id,
            inspection: if origin_id.is_some() { other.inspection } else { Weak::new() }
        })
    }

    /// perform mul with the same checks, borrowing a matching inspector and consuming the right operand
    /// only its service link moves into the result, native operands retain their usual clone and drop behavior
    /// a different inspector falls back to the value's own context
    #[allow(private_bounds)]
    #[inline(always)]
    pub fn mul_with_inspector<B, U, R>(
        &self,
        inspector: &TranscriptInspector<B>,
        other: TaggedValue<U>
    ) -> Result<TaggedValue<R>, TranscriptError>
    where T: CheckedMul<U, Output = R> {
        let (value, origin_id) = match self.binary_operation(&other, OriginOperation::Mul)? {
            Some(operation) => {
                let (value, id) = self.record_origin_with_inspector(inspector, operation, || {
                    self.value.checked_mul(&other.value)
                })?;
                (value, Some(id))
            }
            None => (self.value.checked_mul(&other.value)?, None)
        };
        Ok(TaggedValue {
            value,
            transcript_id: self.transcript_id,
            origin_id,
            inspection: if origin_id.is_some() { other.inspection } else { Weak::new() }
        })
    }

}

impl<T: Clone> TaggedValue<Vec<T>> {
    /// project an element without borrowing unrelated elements' challenge provenance
    /// collections and computed registrations retain the exact original element origin
    /// a transformed or independently tagged vector retains only its aggregate provenance
    pub fn get(&self, index: usize) -> Result<TaggedValue<T>, TranscriptError> {
        self.record_unary(|list| OriginOperation::ListElement { list, index }, || {
            self.value.get(index).cloned().ok_or_else(|| TranscriptError::TypeError(
                format!("List index {} is out of bounds", index)
            ))
        })
    }
}

impl TaggedValue {
    pub fn as_bigint(&self) -> Option<&BigInt> {
        if let Value::Integer(b) = &self.value { 
            Some(b) 
        } else { None }
    }

    pub fn as_point(&self) -> Option<&ProjectivePoint> {
        if let Value::Point(p) = &self.value { 
            Some(p) 
        } else { None }
    }

    pub fn as_list(&self) -> Option<&[Value]> {
        if let Value::List(v) = &self.value { 
            Some(v) 
        } else { None }
    }

    pub fn get(&self, index: usize) -> Result<TaggedValue, TranscriptError> {
        match &self.value {
            Value::List(values) => {
                self.record_unary(|list| OriginOperation::ListElement { list, index }, || {
                    values.get(index).cloned().ok_or_else(|| TranscriptError::TypeError(
                        format!("List index {} is out of bounds", index)
                    ))
                })
            }
            _ => Err(TranscriptError::TypeError(
                "TaggedValue is not a list".to_string()
            ))
        }
    }

    pub fn modulo(&self, modulus: &TaggedValue) -> Result<TaggedValue, TranscriptError> {
        self.ensure_same_transcript_id(modulus)?;
        match (&self.value, &modulus.value) {
            (Value::Integer(a), Value::Integer(m)) => {
                if m.is_zero() {
                    return Err(TranscriptError::TypeError("Modulo by zero".to_string()));
                }
                self.record_binary(modulus, OriginOperation::Modulo, || {
                    Ok(Value::Integer(a.mod_floor(m)))
                })
            }
            _ => Err(TranscriptError::TypeError("Modulo only on Integer".to_string())),
        }
    }

    pub fn modpow(&self, exp: &BigInt, modulus: &BigInt) -> Result<TaggedValue, TranscriptError> {
        if modulus.is_zero() {
            return Err(TranscriptError::TypeError("Modulo by zero".to_string()));
        }
        match &self.value {
            Value::Integer(b) => {
                self.record_unary(OriginOperation::ModPowUntrackedParameters, || {
                    let val = if exp.is_negative() {
                        let inv = mod_inverse(b, modulus).ok_or_else(||
                            TranscriptError::TypeError("No modular inverse!".to_string()))?;
                        inv.modpow(&(-exp), modulus)
                    } else {
                        b.modpow(exp, modulus)
                    };
                    Ok(Value::Integer(val))
                })
            }
            _ => Err(TranscriptError::TypeError("Pow only on Integer!".to_string())),
        }
    }
}

pub fn mod_inverse(a: &BigInt, m: &BigInt) -> Option<BigInt> {
    let (g, x, _) = extended_gcd(a.mod_floor(m), m.clone());
    if !g.is_one() { None } else { Some(x.mod_floor(m)) }
}

fn extended_gcd(a: BigInt, b: BigInt) -> (BigInt, BigInt, BigInt) {
    if a.is_zero() { (b, BigInt::zero(), BigInt::one()) }
    else {
        let (g, x1, y1) = extended_gcd(b.mod_floor(&a), a.clone());
        let x = y1 - (b / &a) * &x1;
        (g, x, x1)
    }
}

/// fallible addition for legacy values, automatically supported for clonable native operands
/// native operators retain their own arithmetic and overflow behavior
trait CheckedAdd<Rhs = Self> {
    type Output;
    fn checked_add(&self, rhs: &Rhs) -> Result<Self::Output, TranscriptError>;
}

/// fallible subtraction for legacy values, automatically supported for clonable native operands
/// native operators retain their own arithmetic and overflow behavior
trait CheckedSub<Rhs = Self> {
    type Output;
    fn checked_sub(&self, rhs: &Rhs) -> Result<Self::Output, TranscriptError>;
}

/// fallible multiplication for legacy values, automatically supported for clonable native operands
/// native operators retain their own arithmetic and overflow behavior
trait CheckedMul<Rhs = Self> {
    type Output;
    fn checked_mul(&self, rhs: &Rhs) -> Result<Self::Output, TranscriptError>;
}

impl<T, U> CheckedAdd<U> for T
where T: Clone + std::ops::Add<U>, U: Clone {
    type Output = <T as std::ops::Add<U>>::Output;

    fn checked_add(&self, rhs: &U) -> Result<Self::Output, TranscriptError> {
        Ok(self.clone() + rhs.clone())
    }
}

impl<T, U> CheckedSub<U> for T
where T: Clone + std::ops::Sub<U>, U: Clone {
    type Output = <T as std::ops::Sub<U>>::Output;

    fn checked_sub(&self, rhs: &U) -> Result<Self::Output, TranscriptError> {
        Ok(self.clone() - rhs.clone())
    }
}

impl<T, U> CheckedMul<U> for T
where T: Clone + std::ops::Mul<U>, U: Clone {
    type Output = <T as std::ops::Mul<U>>::Output;

    fn checked_mul(&self, rhs: &U) -> Result<Self::Output, TranscriptError> {
        Ok(self.clone() * rhs.clone())
    }
}

impl CheckedAdd for Value {
    type Output = Value;

    fn checked_add(&self, rhs: &Value) -> Result<Value, TranscriptError> {
        match (self, rhs) {
            (Value::Integer(a), Value::Integer(b)) => Ok(Value::Integer(a + b)),
            (Value::Point(a), Value::Point(b)) => Ok(Value::Point(*a + *b)),
            _ => Err(TranscriptError::TypeError("Unsupported types for addition!".to_string())),
        }
    }
}

impl CheckedSub for Value {
    type Output = Value;

    fn checked_sub(&self, rhs: &Value) -> Result<Value, TranscriptError> {
        match (self, rhs) {
            (Value::Integer(a), Value::Integer(b)) => Ok(Value::Integer(a - b)),
            (Value::Point(a), Value::Point(b)) => Ok(Value::Point(*a - *b)),
            _ => Err(TranscriptError::TypeError("Unsupported types for substraction!".to_string())),
        }
    }
}

impl CheckedMul for Value {
    type Output = Value;

    fn checked_mul(&self, rhs: &Value) -> Result<Value, TranscriptError> {
        match (self, rhs) {
            (Value::Integer(a), Value::Integer(b)) => Ok(Value::Integer(a * b)),
            (Value::Integer(a), Value::Point(point)) => Ok(Value::Point(*point * bigint_to_scalar(a))),
            (Value::Point(point), Value::Integer(a)) => Ok(Value::Point(*point * bigint_to_scalar(a))),
            _ => Err(TranscriptError::TypeError("Unsupported types for multiplication!".to_string())),
        }
    }
}

macro_rules! impl_tagged_binary_operator {
    ($operator:ident, $method:ident, $checked_method:ident) => {
        impl<Rhs: Borrow<TaggedValue>> std::ops::$operator<Rhs> for TaggedValue {
            type Output = Result<TaggedValue, TranscriptError>;

            fn $method(self, other: Rhs) -> Self::Output {
                let (value, origin_id) = {
                    let other = other.borrow();
                    self.binary_result(other, OriginOperation::$operator, || {
                        self.value.$checked_method(&other.value)
                    })?
                };
                Ok(TaggedValue {
                    value,
                    transcript_id: self.transcript_id,
                    origin_id,
                    inspection: if origin_id.is_some() { self.inspection } else { Weak::new() }
                })
            }
        }

        impl<Rhs: Borrow<TaggedValue>> std::ops::$operator<Rhs> for &TaggedValue {
            type Output = Result<TaggedValue, TranscriptError>;

            fn $method(self, other: Rhs) -> Self::Output {
                self.$checked_method(other.borrow())
            }
        }

        impl<T, U> std::ops::$operator<TaggedValue<U>> for TaggedValue<T>
        where T: Clone + std::ops::$operator<U>, U: Clone {
            type Output = Result<TaggedValue<<T as std::ops::$operator<U>>::Output>, TranscriptError>;

            fn $method(self, other: TaggedValue<U>) -> Self::Output {
                let (value, origin_id) = self.binary_result(&other, OriginOperation::$operator, || {
                    self.value.$checked_method(&other.value)
                })?;
                // move only the service link, keeping native operand drops in this scope
                Ok(TaggedValue {
                    value,
                    transcript_id: self.transcript_id,
                    origin_id,
                    inspection: if origin_id.is_some() { self.inspection } else { Weak::new() }
                })
            }
        }

        impl<T, U> std::ops::$operator<&TaggedValue<U>> for TaggedValue<T>
        where T: Clone + std::ops::$operator<U>, U: Clone {
            type Output = Result<TaggedValue<<T as std::ops::$operator<U>>::Output>, TranscriptError>;

            fn $method(self, other: &TaggedValue<U>) -> Self::Output {
                let (value, origin_id) = self.binary_result(other, OriginOperation::$operator, || {
                    self.value.$checked_method(&other.value)
                })?;
                Ok(TaggedValue {
                    value,
                    transcript_id: self.transcript_id,
                    origin_id,
                    inspection: if origin_id.is_some() { self.inspection } else { Weak::new() }
                })
            }
        }

        impl<T, U> std::ops::$operator<TaggedValue<U>> for &TaggedValue<T>
        where T: Clone + std::ops::$operator<U>, U: Clone {
            type Output = Result<TaggedValue<<T as std::ops::$operator<U>>::Output>, TranscriptError>;

            fn $method(self, other: TaggedValue<U>) -> Self::Output {
                let (value, origin_id) = self.binary_result(&other, OriginOperation::$operator, || {
                    self.value.$checked_method(&other.value)
                })?;
                Ok(TaggedValue {
                    value,
                    transcript_id: self.transcript_id,
                    origin_id,
                    inspection: if origin_id.is_some() { other.inspection } else { Weak::new() }
                })
            }
        }

        impl<T, U> std::ops::$operator<&TaggedValue<U>> for &TaggedValue<T>
        where T: Clone + std::ops::$operator<U>, U: Clone {
            type Output = Result<TaggedValue<<T as std::ops::$operator<U>>::Output>, TranscriptError>;

            fn $method(self, other: &TaggedValue<U>) -> Self::Output {
                self.$checked_method(other)
            }
        }
    };
}

impl_tagged_binary_operator!(Add, add, checked_add);
impl_tagged_binary_operator!(Sub, sub, checked_sub);
impl_tagged_binary_operator!(Mul, mul, checked_mul);


// mirror operator ownership without adding another value wrapper or changing native operand drops
macro_rules! impl_inspector_binary_operation {
    ($dispatch:ident, $operator:ident, $checked_method:ident) => {
        trait $dispatch<Rhs = Self> {
            type Output;
            fn apply<B>(
                self,
                inspector: &TranscriptInspector<B>,
                other: Rhs
            ) -> Result<TaggedValue<Self::Output>, TranscriptError>;
        }

        impl<Rhs: Borrow<TaggedValue>> $dispatch<Rhs> for TaggedValue {
            type Output = Value;

            #[inline(always)]
            fn apply<B>(
                self,
                inspector: &TranscriptInspector<B>,
                other: Rhs
            ) -> Result<TaggedValue, TranscriptError> {
                let (value, origin_id) = {
                    let other = other.borrow();
                    self.binary_result_with_inspector(inspector, other, OriginOperation::$operator, || {
                        self.value.$checked_method(&other.value)
                    })?
                };
                Ok(TaggedValue {
                    value,
                    transcript_id: self.transcript_id,
                    origin_id,
                    inspection: if origin_id.is_some() { self.inspection } else { Weak::new() }
                })
            }
        }

        impl<Rhs: Borrow<TaggedValue>> $dispatch<Rhs> for &TaggedValue {
            type Output = Value;

            #[inline(always)]
            fn apply<B>(
                self,
                inspector: &TranscriptInspector<B>,
                other: Rhs
            ) -> Result<TaggedValue, TranscriptError> {
                let other = other.borrow();
                let (value, origin_id) = self.binary_result_with_inspector(
                    inspector, other, OriginOperation::$operator, || {
                        self.value.$checked_method(&other.value)
                    }
                )?;
                Ok(self.tag_result(value, origin_id))
            }
        }

        impl<T, U> $dispatch<TaggedValue<U>> for TaggedValue<T>
        where T: Clone + std::ops::$operator<U>, U: Clone {
            type Output = <T as std::ops::$operator<U>>::Output;

            #[inline(always)]
            fn apply<B>(
                self,
                inspector: &TranscriptInspector<B>,
                other: TaggedValue<U>
            ) -> Result<TaggedValue<Self::Output>, TranscriptError> {
                let (value, origin_id) = self.binary_result_with_inspector(inspector, &other, OriginOperation::$operator, || {
                    self.value.$checked_method(&other.value)
                })?;
                Ok(TaggedValue {
                    value,
                    transcript_id: self.transcript_id,
                    origin_id,
                    inspection: if origin_id.is_some() { self.inspection } else { Weak::new() }
                })
            }
        }

        impl<T, U> $dispatch<&TaggedValue<U>> for TaggedValue<T>
        where T: Clone + std::ops::$operator<U>, U: Clone {
            type Output = <T as std::ops::$operator<U>>::Output;

            #[inline(always)]
            fn apply<B>(
                self,
                inspector: &TranscriptInspector<B>,
                other: &TaggedValue<U>
            ) -> Result<TaggedValue<Self::Output>, TranscriptError> {
                let (value, origin_id) = self.binary_result_with_inspector(inspector, other, OriginOperation::$operator, || {
                    self.value.$checked_method(&other.value)
                })?;
                Ok(TaggedValue {
                    value,
                    transcript_id: self.transcript_id,
                    origin_id,
                    inspection: if origin_id.is_some() { self.inspection } else { Weak::new() }
                })
            }
        }

        impl<T, U> $dispatch<TaggedValue<U>> for &TaggedValue<T>
        where T: Clone + std::ops::$operator<U>, U: Clone {
            type Output = <T as std::ops::$operator<U>>::Output;

            #[inline(always)]
            fn apply<B>(
                self,
                inspector: &TranscriptInspector<B>,
                other: TaggedValue<U>
            ) -> Result<TaggedValue<Self::Output>, TranscriptError> {
                let (value, origin_id) = self.binary_result_with_inspector(inspector, &other, OriginOperation::$operator, || {
                    self.value.$checked_method(&other.value)
                })?;
                Ok(TaggedValue {
                    value,
                    transcript_id: self.transcript_id,
                    origin_id,
                    inspection: if origin_id.is_some() { other.inspection } else { Weak::new() }
                })
            }
        }

        impl<T, U> $dispatch<&TaggedValue<U>> for &TaggedValue<T>
        where T: Clone + std::ops::$operator<U>, U: Clone {
            type Output = <T as std::ops::$operator<U>>::Output;

            #[inline(always)]
            fn apply<B>(
                self,
                inspector: &TranscriptInspector<B>,
                other: &TaggedValue<U>
            ) -> Result<TaggedValue<Self::Output>, TranscriptError> {
                let (value, origin_id) = self.binary_result_with_inspector(inspector, other, OriginOperation::$operator, || {
                    self.value.$checked_method(&other.value)
                })?;
                Ok(self.tag_result(value, origin_id))
            }
        }
    };
}

impl_inspector_binary_operation!(InspectorAdd, Add, checked_add);
impl_inspector_binary_operation!(InspectorSub, Sub, checked_sub);
impl_inspector_binary_operation!(InspectorMul, Mul, checked_mul);


// operation kinds and inspection summaries belong to one inspector-owned journal
#[derive(Debug, Clone, PartialEq, Eq)]
enum OriginOperation {
    Registered { element_index: usize, source: Option<usize> },
    CommittedValue { commitment: usize, source: Option<usize> },
    LocalInput,
    Constant,
    Add(usize, usize),
    Sub(usize, usize),
    Mul(usize, usize),
    MulSum(usize, usize, usize),
    SubMul(usize, usize, usize),
    Modulo(usize, usize),
    Collection(Arc<[usize]>),
    ListElement { list: usize, index: usize },
    ModPowUntrackedParameters(usize),
    NativeUnary(usize),
    NativeBinary(usize, usize),
    #[cfg(test)]
    TestInput,
}

// share the sorted nonempty set and its challenge boundary across derived values
#[derive(Debug, PartialEq, Eq)]
struct SubmittedRounds {
    rounds: Box<[usize]>,
    required_challenge_round: usize,
}

impl SubmittedRounds {
    fn new(rounds: impl Into<Box<[usize]>>, required_challenge_round: usize) -> Arc<Self> {
        Arc::new(Self { rounds: rounds.into(), required_challenge_round })
    }

    // a response and a commitment can share a round but require different challenges
    fn union(left: &Arc<Self>, right: &Arc<Self>) -> Arc<Self> {
        let required = left.required_challenge_round.max(right.required_challenge_round);
        if left.rounds == right.rounds {
            return Arc::clone(if left.required_challenge_round == required { left } else { right });
        }
        let (smaller, larger) = if left.rounds.len() < right.rounds.len() {
            (left, right)
        } else {
            (right, left)
        };
        if smaller.rounds.len() < larger.rounds.len() && larger.required_challenge_round == required {
            let mut index = 0;
            for round in larger.rounds.iter() {
                if smaller.rounds.get(index) == Some(round) {
                    index += 1;
                    if index == smaller.rounds.len() {
                        return Arc::clone(larger);
                    }
                }
            }
        }

        let (left, right) = (&left.rounds, &right.rounds);
        let mut merged = Vec::with_capacity(left.len() + right.len());
        let (mut left_index, mut right_index) = (0, 0);
        while left_index < left.len() && right_index < right.len() {
            match left[left_index].cmp(&right[right_index]) {
                std::cmp::Ordering::Less => {
                    merged.push(left[left_index]);
                    left_index += 1;
                }
                std::cmp::Ordering::Greater => {
                    merged.push(right[right_index]);
                    right_index += 1;
                }
                std::cmp::Ordering::Equal => {
                    merged.push(left[left_index]);
                    left_index += 1;
                    right_index += 1;
                }
            }
        }
        merged.extend_from_slice(&left[left_index..]);
        merged.extend_from_slice(&right[right_index..]);
        Self::new(merged, required)
    }
}

// bit i denotes a submitted input from round i, independent of challenge provenance
#[derive(Debug, Clone, PartialEq, Eq)]
enum RoundSummary {
    Compact { mask: u64, required: u8, latest: Option<u8> },
    Extended { submitted: Option<Arc<SubmittedRounds>>, latest: Option<usize> },
}

impl RoundSummary {
    const EMPTY: Self = Self::Compact { mask: 0, required: 0, latest: None };

    fn registered(category: ObjectCategory, round: usize) -> Self {
        let required = match category {
            ObjectCategory::Constant | ObjectCategory::Generator => return Self::EMPTY,
            ObjectCategory::Challenge => {
                return match u8::try_from(round) {
                    Ok(value) => Self::Compact { mask: 0, required: 0, latest: Some(value) },
                    Err(_) => Self::Extended { submitted: None, latest: Some(round) }
                };
            }
            // a received response follows the preceding challenge without claiming to use it
            ObjectCategory::Response => round.saturating_sub(1),
            _ => round
        };
        if round < u64::BITS as usize {
            Self::Compact { mask: 1u64 << round, required: required as u8, latest: None }
        } else {
            Self::Extended { submitted: Some(SubmittedRounds::new([round], required)), latest: None }
        }
    }

    fn latest(&self) -> Option<usize> {
        match self {
            Self::Compact { latest, .. } => latest.map(usize::from),
            Self::Extended { latest, .. } => *latest
        }
    }

    fn required(&self) -> usize {
        match self {
            Self::Compact { required, .. } => usize::from(*required),
            Self::Extended { submitted, .. } => submitted.as_ref().map_or(0, |set| set.required_challenge_round)
        }
    }

    #[cfg(test)]
    fn submitted_ids(&self) -> Option<Vec<usize>> {
        self.submitted().map(|set| set.rounds.to_vec())
    }

    // expand the mask only when combining it with a sparse summary
    fn submitted(&self) -> Option<Arc<SubmittedRounds>> {
        match self {
            Self::Compact { mask: 0, .. } => None,
            Self::Compact { mask, required, .. } => {
                let mut bits = *mask;
                let mut rounds = Vec::with_capacity(bits.count_ones() as usize);
                while bits != 0 {
                    rounds.push(bits.trailing_zeros() as usize);
                    bits &= bits - 1;
                }
                Some(SubmittedRounds::new(rounds, usize::from(*required)))
            }
            Self::Extended { submitted, .. } => submitted.clone()
        }
    }

    #[inline(always)]
    fn merge(&self, other: &Self) -> Self {
        match (self, other) {
            (Self::Compact { mask: a, required: ra, latest: ca },
             Self::Compact { mask: b, required: rb, latest: cb }) => Self::Compact {
                mask: a | b, required: *ra.max(rb), latest: *ca.max(cb)
            },
            _ => self.merge_extended(other)
        }
    }

    fn merge_extended(&self, other: &Self) -> Self {
        let submitted = match (self.submitted(), other.submitted()) {
            (Some(a), Some(b)) if !Arc::ptr_eq(&a, &b) => Some(SubmittedRounds::union(&a, &b)),
            (a, b) => a.or(b)
        };
        Self::Extended { submitted, latest: self.latest().max(other.latest()) }
    }

    #[inline]
    fn different_inputs(&self, other: &Self) -> bool {
        match (self, other) {
            (Self::Compact { mask: a, .. }, Self::Compact { mask: b, .. }) => *a != 0 && *b != 0 && a != b,
            (Self::Compact { mask: 0, .. }, _) | (_, Self::Compact { mask: 0, .. })
                | (Self::Extended { submitted: None, .. }, _) | (_, Self::Extended { submitted: None, .. }) => false,
            (Self::Extended { submitted: Some(a), .. }, Self::Extended { submitted: Some(b), .. }) => {
                !Arc::ptr_eq(a, b) && a.rounds != b.rounds
            }
            (Self::Compact { mask, .. }, Self::Extended { submitted: Some(set), .. })
                | (Self::Extended { submitted: Some(set), .. }, Self::Compact { mask, .. }) => {
                // equal cardinalities and membership suffice because the sparse set is unique
                set.rounds.len() != mask.count_ones() as usize || set.rounds.iter().any(|&round| {
                    round >= u64::BITS as usize || mask & (1u64 << round) == 0
                })
            }
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct ValueOrigin {
    operation: OriginOperation,
    rounds: RoundSummary,
}

// completed chunks are full, so global origin ids stay stable as the current chunk grows
const JOURNAL_CHUNK_SIZE: usize = 4096;

#[derive(Debug, Default)]
#[cfg_attr(test, derive(Clone, PartialEq, Eq))]
struct OriginJournal {
    chunks: Vec<Vec<ValueOrigin>>,
    current: Vec<ValueOrigin>,
    // only registered elements need labels, indexed by their registration order
    labels: Vec<Arc<str>>,
    cross_round_policy: CrossRoundPolicy,
    // keep compact references to the original operations, formatting labels only on request
    warnings: Vec<WarningRecord>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct WarningRecord {
    operation_id: Option<usize>,
    left: usize,
    right: usize,
}

impl OriginJournal {
    fn label(&self, origin: &ValueOrigin) -> Option<&str> {
        let element_index = match origin.operation {
            OriginOperation::Registered { element_index, .. } => element_index,
            OriginOperation::CommittedValue { commitment, .. } => match self.get(commitment)?.operation {
                OriginOperation::Registered { element_index, .. } => element_index,
                _ => return None
            },
            _ => return None
        };
        self.labels.get(element_index).map(AsRef::as_ref)
    }

    #[inline(always)]
    fn check_interaction(
        &self,
        left: &ValueOrigin,
        right: &ValueOrigin,
        left_id: usize,
        right_id: usize
    ) -> Result<(), TranscriptError> {
        self.check_interaction_with_challenge(
            left, right, left_id, right_id, left.rounds.latest().max(right.rounds.latest())
        )
    }

    #[inline(always)]
    fn check_interaction_with_challenge(
        &self,
        left: &ValueOrigin,
        right: &ValueOrigin,
        left_id: usize,
        right_id: usize,
        latest_challenge: Option<usize>
    ) -> Result<(), TranscriptError> {
        if self.cross_round_policy == CrossRoundPolicy::Warning
            || !Self::suspicious_interaction(left, right, latest_challenge)
        {
            return Ok(());
        }
        Err(self.interaction_error(left, right, left_id, right_id))
    }

    #[cold]
    fn interaction_error(
        &self,
        left: &ValueOrigin,
        right: &ValueOrigin,
        left_id: usize,
        right_id: usize
    ) -> TranscriptError {
        TranscriptError::SuspiciousCrossRoundInteraction(
            self.describe(left, left_id), self.describe(right, right_id)
        )
    }

    #[inline(always)]
    fn suspicious_interaction(
        left: &ValueOrigin,
        right: &ValueOrigin,
        latest_challenge: Option<usize>
    ) -> bool {
        let required_round = left.rounds.required().max(right.rounds.required());
        // generated challenges hash the cumulative transcript through their own round
        // this is a syntactic heuristic, not a verifier equation or a security proof
        latest_challenge.is_none_or(|round| round < required_round) && left.rounds.different_inputs(&right.rounds)
    }

    // a computed registration preserves the exact value and order of its collection source
    // arbitrary unary transforms and commitment bindings establish a different projection boundary
    fn element_origin(&self, list: usize, index: usize) -> Result<&ValueOrigin, TranscriptError> {
        let fallback = self.get(list).ok_or(TranscriptError::InspectionUnavailable)?;
        let mut current = list;
        loop {
            let origin = self.get(current).ok_or(TranscriptError::InspectionUnavailable)?;
            match &origin.operation {
                OriginOperation::Collection(sources) => {
                    let source = sources.get(index).ok_or_else(|| TranscriptError::TypeError(
                        format!("List index {} is out of bounds", index)
                    ))?;
                    return self.get(*source).ok_or(TranscriptError::InspectionUnavailable);
                }
                OriginOperation::Registered { source: Some(source), .. } => current = *source,
                _ => return Ok(fallback)
            }
        }
    }

    fn describe(&self, origin: &ValueOrigin, id: usize) -> String {
        self.label(origin).map(str::to_owned)
            .unwrap_or_else(|| format!("operation #{id}"))
    }

    fn warning(&self, warning: &WarningRecord) -> CrossRoundWarning {
        CrossRoundWarning {
            operation_id: warning.operation_id,
            left: self.describe(&self[warning.left], warning.left),
            right: self.describe(&self[warning.right], warning.right),
        }
    }

    fn record_warnings(&mut self, operation_id: usize, origin: &ValueOrigin) {
        let mut record = |left, right| {
            if Self::suspicious_interaction(&self[left], &self[right], origin.rounds.latest()) {
                self.warnings.push(WarningRecord { operation_id: Some(operation_id), left, right });
            }
        };
        match origin.operation {
            OriginOperation::Add(left, right) | OriginOperation::Sub(left, right)
                | OriginOperation::Mul(left, right) | OriginOperation::Modulo(left, right)
                | OriginOperation::NativeBinary(left, right) => record(left, right),
            OriginOperation::MulSum(first, second, third) | OriginOperation::SubMul(first, second, third) => {
                record(first, second);
                record(first, third);
                record(second, third);
            }
            _ => {}
        }
    }

    #[inline]
    fn len(&self) -> usize {
        self.chunks.len() * JOURNAL_CHUNK_SIZE + self.current.len()
    }

    #[inline(always)]
    fn get(&self, id: usize) -> Option<&ValueOrigin> {
        let chunk = id / JOURNAL_CHUNK_SIZE;
        let offset = id % JOURNAL_CHUNK_SIZE;
        if chunk == self.chunks.len() {
            self.current.get(offset)
        } else {
            self.chunks.get(chunk)?.get(offset)
        }
    }

    #[inline(always)]
    fn push(&mut self, origin: ValueOrigin) -> usize {
        if self.current.len() == JOURNAL_CHUNK_SIZE {
            self.add_chunk();
        }
        let id = self.len();
        if self.cross_round_policy == CrossRoundPolicy::Warning {
            self.record_warnings(id, &origin);
        }
        self.current.push(origin);
        id
    }

    #[cold]
    fn add_chunk(&mut self) {
        let next = Vec::with_capacity(JOURNAL_CHUNK_SIZE);
        self.chunks.reserve(1);
        self.chunks.push(std::mem::replace(&mut self.current, next));
    }

    fn is_empty(&self) -> bool {
        self.len() == 0
    }

    #[cfg(test)]
    fn iter(&self) -> impl Iterator<Item = &ValueOrigin> {
        self.chunks.iter().flatten().chain(self.current.iter())
    }
}

impl std::ops::Index<usize> for OriginJournal {
    type Output = ValueOrigin;

    fn index(&self, id: usize) -> &Self::Output {
        self.get(id).expect("origin id outside the journal")
    }
}

#[cfg(test)]
impl FromIterator<ValueOrigin> for OriginJournal {
    fn from_iter<T: IntoIterator<Item = ValueOrigin>>(origins: T) -> Self {
        let mut journal = Self::default();
        for origin in origins {
            journal.push(origin);
        }
        journal
    }
}

impl ValueOrigin {
    fn from_operation(
        operation: OriginOperation,
        origins: &OriginJournal
    ) -> Result<Self, TranscriptError> {
        let rounds = Self::operation_rounds(&operation, origins)?;
        Ok(Self { operation, rounds })
    }

    #[inline(always)]
    fn operation_rounds(
        operation: &OriginOperation,
        origins: &OriginJournal
    ) -> Result<RoundSummary, TranscriptError> {
        let get = |id| origins.get(id).ok_or(TranscriptError::InspectionUnavailable);
        let rounds = match *operation {
            OriginOperation::Add(left, right) | OriginOperation::Sub(left, right)
                | OriginOperation::Mul(left, right) | OriginOperation::Modulo(left, right)
                | OriginOperation::NativeBinary(left, right) =>
            {
                let left_origin = get(left)?;
                let right_origin = get(right)?;
                origins.check_interaction(left_origin, right_origin, left, right)?;
                left_origin.rounds.merge(&right_origin.rounds)
            }
            OriginOperation::ModPowUntrackedParameters(base) | OriginOperation::NativeUnary(base) => {
                // only the explicit operand is observed, additional raw parameters stay outside the journal
                let base = get(base)?;
                base.rounds.clone()
            }
            _ => return Self::other_rounds(operation, origins)
        };
        Ok(rounds)
    }

    // keep compound operations and collections outside the inlined arithmetic path
    fn other_rounds(
        operation: &OriginOperation,
        origins: &OriginJournal
    ) -> Result<RoundSummary, TranscriptError> {
        let get = |id| origins.get(id).ok_or(TranscriptError::InspectionUnavailable);
        let rounds = match *operation {
            OriginOperation::MulSum(first, second, third) | OriginOperation::SubMul(first, second, third) => {
                let first_origin = get(first)?;
                let second_origin = get(second)?;
                let third_origin = get(third)?;
                let latest_challenge = first_origin.rounds.latest()
                    .max(second_origin.rounds.latest()).max(third_origin.rounds.latest());
                // every input belongs to this operation, including a challenge supplied last
                // checking each pair keeps neutral inputs from hiding a conflicting pair
                for (left, right, left_id, right_id) in [
                    (first_origin, second_origin, first, second),
                    (first_origin, third_origin, first, third),
                    (second_origin, third_origin, second, third)
                ] {
                    origins.check_interaction_with_challenge(left, right, left_id, right_id, latest_challenge)?;
                }
                first_origin.rounds.merge(&second_origin.rounds).merge(&third_origin.rounds)
            }
            OriginOperation::Collection(ref sources) => {
                let mut rounds = RoundSummary::EMPTY;
                for &source in sources.iter() {
                    rounds = rounds.merge(&get(source)?.rounds);
                }
                rounds
            }
            OriginOperation::ListElement { list, index } => {
                let source = origins.element_origin(list, index)?;
                source.rounds.clone()
            }
            OriginOperation::LocalInput | OriginOperation::Constant => RoundSummary::EMPTY,
            #[cfg(test)]
            OriginOperation::TestInput => RoundSummary::EMPTY,
            // registration metadata must be assigned by the inspector
            _ => return Err(TranscriptError::InspectionUnavailable)
        };
        Ok(rounds)
    }
}

#[derive(Debug, Clone)]
struct TranscriptElement {
    #[allow(dead_code)] subject: String,
    category: ObjectCategory,
    #[allow(dead_code)] index: usize,
    #[allow(dead_code)] round: usize,
    origin_id: Option<usize>,
}

/// transcript state and inspection metadata
///
/// local responses use tracked computations, received responses enter through add_received_response
///
/// ```compile_fail
/// use fs_vuln_detection::{TranscriptInspector, Value};
///
/// let mut transcript = TranscriptInspector::new(b"compile-time-check");
/// transcript.add_response("response", Value::int(1)).unwrap();
/// ```
pub struct TranscriptInspector<B = ScalarTranscript> {
    transcript_id: Uuid,
    mode: InspectionMode,
    require_generator: bool,
    elements: HashMap<Arc<str>, TranscriptElement>,
    challenges: HashMap<String, HashSet<usize>>,
    index: usize,
    round: usize,
    constant_num: usize,
    backend: B,
    inspection: Arc<Mutex<OriginJournal>>,
}


impl TranscriptInspector {
    /// create a transcript with full inspection enabled
    pub fn new(protocol_label: &[u8]) -> Self {
        Self::with_mode(protocol_label, InspectionMode::Full)
    }

    /// create a transcript with an explicit inspection mode
    pub fn with_mode(protocol_label: &[u8], mode: InspectionMode) -> Self {
        Self::with_backend_and_mode(ScalarTranscript::new(protocol_label), mode)
    }

    /// return the original scalar transcript's bytes without inspection metadata
    pub fn transcript_bytes(&self) -> &[u8] {
        self.backend.bytes()
    }
}

impl TranscriptInspector<()> {
    /// initialize a native transcript and retain its already included public context
    ///
    /// configure inspection and generator requirements before calling this method
    /// the inspector must have no registered elements, challenges or tracked history
    /// the callback must construct the real native backend and bind this exact context
    /// this is a trusted backend contract, not a check of the native encoding
    /// validation precedes the callback, which runs once without any extra observation
    /// the callback must not re-enter this inspector or its tracked arithmetic
    /// errors and panics consume this initializer and do not roll back native side effects
    pub fn initialize<T, B, E>(
        mut self,
        label: &str,
        context: T,
        initialize: impl FnOnce(&T) -> Result<B, E>
    ) -> Result<(TranscriptInspector<B>, TaggedValue<T>), NativeTranscriptError<E>> {
        self.validate_element(label, ObjectCategory::Message)?;
        if self.index != 0 || self.round != 0 {
            return Err(TranscriptError::TypeError(
                "Native initialization requires an empty inspector".to_string()
            ).into());
        }
        let inspection = self.inspections_enabled().then(|| Arc::clone(&self.inspection));
        let mut origins = inspection.as_ref().map(|inspection| {
            inspection.lock().map_err(|_| TranscriptError::InspectionStatePoisoned)
        }).transpose()?;
        if origins.as_ref().is_some_and(|origins| !origins.is_empty()) {
            return Err(TranscriptError::TypeError(
                "Native initialization requires an empty inspector".to_string()
            ).into());
        }
        let backend = initialize(&context).map_err(NativeTranscriptError::Native)?;
        let context = self.register_with_origin(
            label, "verifier", ObjectCategory::Message, context, None, origins.as_deref_mut()
        )?;
        drop(origins);
        Ok((self.map_backend(|()| backend), context))
    }
}

impl<B> TranscriptInspector<B> {
    /// add owned or borrowed tagged operands using this inspector as an optional access hint
    /// preserve the corresponding operator's checks, origin edges and native clone and drop order
    /// a different inspector falls back to the operands' own context without changing their provenance
    #[allow(private_bounds)]
    #[inline(always)]
    pub fn add_values<L, R, T>(
        &self,
        left: L,
        right: R
    ) -> Result<TaggedValue<T>, TranscriptError>
    where L: InspectorAdd<R, Output = T> {
        InspectorAdd::apply(left, self, right)
    }

    /// subtract owned or borrowed tagged operands with the same checks and ownership as the operator
    /// borrow this inspector only when it owns the operands' journal, otherwise use their own context
    #[allow(private_bounds)]
    #[inline(always)]
    pub fn sub_values<L, R, T>(
        &self,
        left: L,
        right: R
    ) -> Result<TaggedValue<T>, TranscriptError>
    where L: InspectorSub<R, Output = T> {
        InspectorSub::apply(left, self, right)
    }

    /// multiply owned or borrowed tagged operands with the same checks and ownership as the operator
    /// borrow this inspector only when it owns the operands' journal, otherwise use their own context
    #[allow(private_bounds)]
    #[inline(always)]
    pub fn mul_values<L, R, T>(
        &self,
        left: L,
        right: R
    ) -> Result<TaggedValue<T>, TranscriptError>
    where L: InspectorMul<R, Output = T> {
        InspectorMul::apply(left, self, right)
    }

    /// inspect an initialized native transcript without adding another domain separator
    pub fn with_backend(backend: B) -> Self {
        Self::with_backend_and_mode(backend, InspectionMode::Full)
    }

    /// select inspection without changing the backend's protocol operations
    pub fn with_backend_and_mode(backend: B, mode: InspectionMode) -> Self {
        Self {
            transcript_id: if mode == InspectionMode::Full {
                Uuid::new_v4()
            } else {
                Uuid::nil()
            },
            mode,
            require_generator: true,
            elements: HashMap::new(),
            challenges: HashMap::new(),
            index: 0,
            round: 0,
            constant_num: 0,
            backend,
            inspection: Arc::new(Mutex::new(OriginJournal::default())),
        }
    }

    /// configure whether full inspection requires a generator in the first challenge
    ///
    /// the default is true and this flag does not change transcript operations
    /// other checks remain enabled when the generator requirement is disabled
    /// configure the requirement before registering any values or challenges
    /// panics if registration has already started
    #[must_use]
    pub fn require_generator(mut self, required: bool) -> Self {
        assert_eq!(self.index, 0, "configure generator requirements before registration");
        self.require_generator = required;
        self
    }

    /// configure cross-round diagnostics before registration or tracked arithmetic begins
    /// error is the default and warning changes only this heuristic in full inspection
    /// disabled inspection does not record warnings or arithmetic origins
    /// panics if this inspector has already registered values or recorded origins
    #[must_use]
    pub fn with_cross_round_policy(self, policy: CrossRoundPolicy) -> Self {
        assert_eq!(self.index, 0, "configure cross-round policy before registration");
        let mut journal = self.inspection.lock().expect("inspection state is poisoned");
        assert_eq!(journal.len(), 0, "configure cross-round policy before tracked arithmetic");
        journal.cross_round_policy = policy;
        drop(journal);
        self
    }

    /// return retained cross-round warnings without changing the operation history
    pub fn warnings(&self) -> Result<Vec<CrossRoundWarning>, TranscriptError> {
        let journal = self.inspection.lock().map_err(|_| TranscriptError::InspectionStatePoisoned)?;
        Ok(journal.warnings.iter().map(|warning| journal.warning(warning)).collect())
    }

    /// inspect the backend without providing an unchecked mutable access path
    pub fn backend(&self) -> &B {
        &self.backend
    }

    /// finish inspection and recover the native transcript
    pub fn into_backend(self) -> B {
        self.backend
    }

    /// change the backend adapter while retaining the same inspection context
    ///
    /// the caller must continue the same underlying protocol transcript
    /// no observations, samples or domain separation are performed by this method
    /// mapping to () can park inspection metadata between borrowed backend scopes
    /// tagged values remain connected to the same journal while that context lives
    /// a panicking mapping closure consumes the inspector and does not roll back the backend
    #[must_use]
    pub fn map_backend<C>(self, map: impl FnOnce(B) -> C) -> TranscriptInspector<C> {
        TranscriptInspector {
            transcript_id: self.transcript_id,
            mode: self.mode,
            require_generator: self.require_generator,
            elements: self.elements,
            challenges: self.challenges,
            index: self.index,
            round: self.round,
            constant_num: self.constant_num,
            backend: map(self.backend),
            inspection: self.inspection,
        }
    }

    /// return the configured inspection mode
    pub fn mode(&self) -> InspectionMode {
        self.mode
    }

    fn inspections_enabled(&self) -> bool {
        self.mode == InspectionMode::Full
    }

    #[cfg(test)]
    fn get_transcript_id(&self) -> Uuid {
        self.transcript_id 
    }

    #[cfg(test)]
    fn tag(&self, value: Value) -> TaggedValue {
        if !self.inspections_enabled() {
            return TaggedValue::new(value, self.transcript_id);
        }
        let mut origins = self.inspection.lock().unwrap();
        let origin = ValueOrigin::from_operation(OriginOperation::TestInput, &origins).unwrap();
        let origin_id = origins.push(origin);
        TaggedValue {
            value,
            transcript_id: self.transcript_id,
            origin_id: Some(origin_id),
            inspection: Arc::downgrade(&self.inspection)
        }
    }

    // add object to transcript (who did it, its category (pubkey, challenge, ...), its number in transcript and round number)
    fn add<T>(
        &mut self,
        name: &str,
        subject: &str,
        category: ObjectCategory,
        value: T
    ) -> Result<TaggedValue<B::Value>, TranscriptError>
    where
        B: TranscriptInput<T>
    {
        self.validate_element(name, category)?;
        let value = B::into_value(value);
        let inspection = self.inspections_enabled().then(|| Arc::clone(&self.inspection));
        let mut origins = inspection.as_ref().map(|inspection| {
            inspection.lock().map_err(|_| TranscriptError::InspectionStatePoisoned)
        }).transpose()?;
        if category != ObjectCategory::Constant {
            self.backend.observe(name, &value);
        }
        self.register_with_origin(name, subject, category, value, None, origins.as_deref_mut())
    }

    fn validate_element(&self, name: &str, category: ObjectCategory) -> Result<(), TranscriptError> {
        if name.is_empty() {
            return Err(TranscriptError::EmptyElementLabel);
        }
        if self.elements.contains_key(name) {
            return Err(TranscriptError::DuplicateElementLabel(name.to_string()));
        }
        if self.inspections_enabled()
            && category == ObjectCategory::Pubkey
            && !self.challenges.is_empty()
        {
            return Err(TranscriptError::ElementAddedAfterChallenge(
                name.to_string(), category.to_string()));
        }
        Ok(())
    }

    // a native read already includes the message and must not be followed by observe
    fn read<T>(
        &mut self,
        label: &str,
        category: ObjectCategory
    ) -> Result<TaggedValue<T>, NativeTranscriptError<B::Error>>
    where
        B: TranscriptReader<T>
    {
        self.validate_element(label, category)?;
        let inspection = self.inspections_enabled().then(|| Arc::clone(&self.inspection));
        let mut origins = inspection.as_ref().map(|inspection| {
            inspection.lock().map_err(|_| TranscriptError::InspectionStatePoisoned)
        }).transpose()?;
        let value = self.backend.read(label).map_err(NativeTranscriptError::Native)?;
        Ok(self.register_with_origin(
            label, "prover", category, value, None, origins.as_deref_mut()
        )?)
    }

    /// read and include a native prover message once, preserving native errors
    /// unsuccessful reads add no element and do not roll back the native parser
    pub fn read_message<T>(
        &mut self,
        label: &str
    ) -> Result<TaggedValue<T>, NativeTranscriptError<B::Error>>
    where
        B: TranscriptReader<T>
    {
        self.read(label, ObjectCategory::Message)
    }

    /// read and include a native commitment once without another observation
    pub fn read_commitment<T>(
        &mut self,
        label: &str
    ) -> Result<TaggedValue<T>, NativeTranscriptError<B::Error>>
    where
        B: TranscriptReader<T>
    {
        self.read(label, ObjectCategory::Commitment)
    }

    /// read a native response without inventing the prover's computation history
    /// the same response provenance rules as add_received_response apply
    pub fn read_response<T>(
        &mut self,
        label: &str
    ) -> Result<TaggedValue<T>, NativeTranscriptError<B::Error>>
    where
        B: TranscriptReader<T>
    {
        self.read(label, ObjectCategory::Response)
    }

    // only inspection metadata is committed here, the backend owns all cryptographic updates
    fn register_with_origin<T>(
        &mut self,
        name: &str,
        subject: &str,
        category: ObjectCategory,
        value: T,
        source: Option<usize>,
        origins: Option<&mut OriginJournal>
    ) -> Result<TaggedValue<T>, TranscriptError> {
        self.validate_element(name, category)?;
        let mut tagged = TaggedValue::new(value, self.transcript_id);
        let label: Arc<str> = Arc::from(name);
        if let Some(origins) = origins {
            let mut origin = match source {
                Some(source) => origins.get(source)
                    .ok_or(TranscriptError::InspectionUnavailable)?.clone(),
                None => ValueOrigin {
                    operation: OriginOperation::Registered { element_index: self.index, source: None },
                    rounds: RoundSummary::registered(category, self.round),
                }
            };
            origin.operation = OriginOperation::Registered { element_index: self.index, source };
            debug_assert_eq!(origins.labels.len(), self.index);
            origins.labels.push(Arc::clone(&label));
            tagged.origin_id = Some(origins.push(origin));
            tagged.inspection = Arc::downgrade(&self.inspection);
        }
        self.elements.insert(label, TranscriptElement {
            subject: subject.to_string(),
            category, index: self.index, round: self.round,
            origin_id: tagged.origin_id,
        });
        if category == ObjectCategory::Constant { self.constant_num += 1; }
        self.index += 1;
        Ok(tagged)
    }

    /// add a fixed protocol generator, neutral to rounds but included in transcript bytes
    /// the caller must validate protocol parameters rather than relabel fresh prover inputs
    pub fn add_generator<V>(
        &mut self,
        label: &str,
        value: V
    ) -> Result<TaggedValue<B::Value>, TranscriptError>
    where
        B: TranscriptInput<V>
    {
        self.add_generator_for(label, "verifier", value)
    }

    /// add a fixed protocol generator associated with an explicitly named participant
    pub fn add_generator_for<V>(
        &mut self,
        label: &str,
        subject: &str,
        value: V
    ) -> Result<TaggedValue<B::Value>, TranscriptError>
    where
        B: TranscriptInput<V>
    {
        self.add(label, subject, ObjectCategory::Generator, value)
    }

    /// add a public key owned by the default prover
    pub fn add_public_key<V>(
        &mut self,
        label: &str,
        value: V
    ) -> Result<TaggedValue<B::Value>, TranscriptError>
    where
        B: TranscriptInput<V>
    {
        self.add_public_key_for(label, "prover", value)
    }

    /// add a public key owned by an explicitly named participant
    pub fn add_public_key_for<V>(
        &mut self,
        label: &str,
        subject: &str,
        value: V
    ) -> Result<TaggedValue<B::Value>, TranscriptError>
    where
        B: TranscriptInput<V>
    {
        self.add(label, subject, ObjectCategory::Pubkey, value)
    }

    /// add a commitment owned by the default prover
    pub fn add_commitment<V>(&mut self, label: &str, value: V) -> Result<TaggedValue<B::Value>, TranscriptError>
    where
        B: TranscriptInput<V>
    {
        self.add_commitment_for(label, "prover", value)
    }

    /// add a commitment owned by an explicitly named participant
    pub fn add_commitment_for<V>(
        &mut self,
        label: &str,
        subject: &str,
        value: V
    ) -> Result<TaggedValue<B::Value>, TranscriptError>
    where
        B: TranscriptInput<V>
    {
        self.add(label, subject, ObjectCategory::Commitment, value)
    }

    /// add a message owned by the default prover
    pub fn add_message<V>(&mut self, label: &str, value: V) -> Result<TaggedValue<B::Value>, TranscriptError>
    where
        B: TranscriptInput<V>
    {
        self.add_message_for(label, "prover", value)
    }

    /// add a message owned by an explicitly named participant
    pub fn add_message_for<V>(
        &mut self,
        label: &str,
        subject: &str,
        value: V
    ) -> Result<TaggedValue<B::Value>, TranscriptError>
    where
        B: TranscriptInput<V>
    {
        self.add(label, subject, ObjectCategory::Message, value)
    }

    /// add a constant owned by the default prover
    pub fn add_constant<V>(&mut self, label: &str, value: V) -> Result<TaggedValue<B::Value>, TranscriptError>
    where
        B: TranscriptInput<V>
    {
        self.add_constant_for(label, "prover", value)
    }

    /// add a constant owned by an explicitly named participant
    pub fn add_constant_for<V>(
        &mut self,
        label: &str,
        subject: &str,
        value: V
    ) -> Result<TaggedValue<B::Value>, TranscriptError>
    where
        B: TranscriptInput<V>
    {
        self.add(label, subject, ObjectCategory::Constant, value)
    }

    fn validate_challenge_batch(
        &self,
        challenge_names: &[&str],
        used_names: &[&str]
    ) -> Result<HashSet<usize>, TranscriptError> {
        if challenge_names.is_empty() {
            return Err(TranscriptError::TypeError(
                "At least one challenge name is required".to_string(),
            ));
        }
        let distinct_challenge_names: HashSet<&str> =
            challenge_names.iter().copied().collect();
        if distinct_challenge_names.len() != challenge_names.len() {
            return Err(TranscriptError::TypeError(
                "Challenge batch contains duplicate names".to_string(),
            ));
        }
        for challenge_name in challenge_names {
            if challenge_name.is_empty() {
                return Err(TranscriptError::EmptyElementLabel);
            }
            if self.elements.contains_key(*challenge_name) {
                return Err(TranscriptError::DuplicateElementLabel(
                    challenge_name.to_string()
                ));
            }
        }

        if !self.inspections_enabled() {
            return Ok(HashSet::new());
        }
        let used_set: HashSet<&str> = used_names.iter().copied().collect();
        if used_set.len() != used_names.len() {
            return Err(TranscriptError::DuplicateElementsInChallenge);
        }
        let expected_count = self.elements.values().filter(|e| matches!(
            e.category,
            ObjectCategory::Commitment
                | ObjectCategory::Pubkey
                | ObjectCategory::Message
                | ObjectCategory::Response,
        )).count();
        let referenced_msgs_count = used_set.iter().filter(|name| {
            self.elements.get(**name).is_some_and(|e| matches!(
                e.category,
                ObjectCategory::Commitment
                    | ObjectCategory::Pubkey
                    | ObjectCategory::Message
                    | ObjectCategory::Response,
            ))
        }).count();
        if referenced_msgs_count < expected_count {
            return Err(TranscriptError::NotEveryProverMessagesIncluded);
        }
        let mut pt_found = false;
        let mut gen_found = false;
        for name in &used_set {
            match self.elements.get(*name) {
                Some(info) => {
                    if info.category == ObjectCategory::Message { pt_found = true; }
                    else if info.category == ObjectCategory::Generator { gen_found = true; }
                }
                None => return Err(TranscriptError::UnknownElementInChallenge( // error if an argument was not declared in transcript
                    challenge_names[0].to_string(), (*name).to_string())),
            }
        }
        if self.challenges.is_empty() {
            if !pt_found { return Err(TranscriptError::PlaintextNotInFirstChallenge); } // error if plaintext was not hashed in the first challenge
            if self.require_generator && !gen_found {
                return Err(TranscriptError::GeneratorNotInFirstChallenge);
            }
        }

        Ok(used_set
            .into_iter()
            .map(|name| self.elements[name].index)
            .collect())
    }

    fn generate_challenges<T>(
        &mut self,
        challenge_names: &[&str],
        used_names: &[&str],
        generate: impl FnOnce(&mut B) -> Vec<T>
    ) -> Result<Vec<TaggedValue<T>>, TranscriptError> {
        let used_set = self.validate_challenge_batch(challenge_names, used_names)?;
        let inspection = self.inspections_enabled().then(|| Arc::clone(&self.inspection));
        if let Some(inspection) = &inspection {
            // reject an unavailable journal before changing the native transcript
            drop(inspection.lock().map_err(|_| TranscriptError::InspectionStatePoisoned)?);
        }
        // the backend owns sampling and any associated cryptographic state changes
        // callbacks run without the journal lock, as the original hash implementation did
        let values = generate(&mut self.backend);
        debug_assert_eq!(values.len(), challenge_names.len());
        let mut origins = inspection.as_ref().map(|inspection| {
            inspection.lock().map_err(|_| TranscriptError::InspectionStatePoisoned)
        }).transpose()?;
        let mut tagged_challenges = Vec::with_capacity(challenge_names.len());
        for (challenge_name, value) in challenge_names.iter().zip(values) {
            let tagged = self.register_with_origin(
                challenge_name, "verifier",
                ObjectCategory::Challenge, value, None, origins.as_deref_mut()
            )?;
            if self.inspections_enabled() {
                self.challenges.insert(challenge_name.to_string(), used_set.clone());
            }
            tagged_challenges.push(tagged);
        }
        self.round += 1;
        Ok(tagged_challenges)
    }

    /// sample native challenges once each and finish one logical round
    ///
    /// configured first-challenge and declared-input checks still apply
    /// output values are tagged without observing them again or converting them to integers
    pub fn sample_challenges<T>(
        &mut self,
        challenge_names: &[&str],
        used_names: &[&str],
        parameters: &B::Parameters
    ) -> Result<Vec<TaggedValue<T>>, TranscriptError>
    where
        B: ChallengeSource<T>
    {
        self.generate_challenges(challenge_names, used_names, |backend| {
            challenge_names.iter().map(|name| backend.sample(name, parameters)).collect()
        })
    }

    /// obtain one challenge from the native backend and preserve its value and type
    pub fn sample_challenge<T>(
        &mut self,
        challenge_name: &str,
        used_names: &[&str],
        parameters: &B::Parameters
    ) -> Result<TaggedValue<T>, TranscriptError>
    where
        B: ChallengeSource<T>
    {
        self.sample_challenges(&[challenge_name], used_names, parameters)?
            .into_iter()
            .next()
            .ok_or_else(|| TranscriptError::TypeError(
                "Challenge generation returned no value".to_string(),
            ))
    }

    /// tag a fixed arithmetic parameter without registering an element or observing the backend
    ///
    /// the caller asserts that the value is a fixed protocol parameter, not a fresh prover input
    /// use add_constant when a constant needs an explicit label for lookup or declared inputs
    /// full inspection retains a distinct creation record for each value, including equal values
    /// disabled inspection creates no journal record or element metadata
    pub fn track_constant<T>(&self, value: T) -> Result<TaggedValue<T>, TranscriptError> {
        self.track_input(value, OriginOperation::Constant)
    }

    /// start arithmetic tracking at an opaque native computation boundary
    ///
    /// prior provenance is unknown, not proven neutral or independent of challenges
    /// this value is not declared constant, included in the transcript or committed
    /// checks cannot recover dependencies from computations before this boundary
    /// the caller must preserve existing tagged values rather than discard and retag them
    pub fn track_local_value<T>(&self, value: T) -> Result<TaggedValue<T>, TranscriptError> {
        self.track_input(value, OriginOperation::LocalInput)
    }

    /// pack tagged elements for one native batch observation without performing arithmetic
    ///
    /// full inspection validates every owner and retains the ordered element origins
    /// this structural operation neither absorbs the values nor evaluates the round predicate
    /// keep individual values for arithmetic or use get to recover an exact element origin
    /// map over the complete vector retains aggregate provenance, as for other native callbacks
    /// disabled inspection keeps current native values without recording or validating origins
    pub fn collect_values<T>(
        &self,
        values: Vec<TaggedValue<T>>
    ) -> Result<TaggedValue<Vec<T>>, TranscriptError> {
        if !self.inspections_enabled() {
            return Ok(TaggedValue::new(values.into_iter().map(|value| value.value).collect(), Uuid::nil()));
        }
        let mut sources = Vec::with_capacity(values.len());
        for value in &values {
            if value.transcript_id != self.transcript_id
                || !std::ptr::eq(value.inspection.as_ptr(), Arc::as_ptr(&self.inspection))
            {
                return Err(TranscriptError::DifferentTranscripts);
            }
            sources.push(value.origin_id.ok_or(TranscriptError::InspectionUnavailable)?);
        }
        let mut origins = self.inspection.lock()
            .map_err(|_| TranscriptError::InspectionStatePoisoned)?;
        let origin = ValueOrigin::from_operation(OriginOperation::Collection(sources.into()), &origins)?;
        let value = values.into_iter().map(|value| value.value).collect();
        let origin_id = origins.push(origin);
        Ok(TaggedValue {
            value,
            transcript_id: self.transcript_id,
            origin_id: Some(origin_id),
            inspection: Arc::downgrade(&self.inspection)
        })
    }

    #[inline(always)]
    fn track_input<T>(
        &self,
        value: T,
        operation: OriginOperation
    ) -> Result<TaggedValue<T>, TranscriptError> {
        if !self.inspections_enabled() {
            // disabled inspectors always use the nil transcript identity
            return Ok(TaggedValue::new(value, Uuid::nil()));
        }
        self.record_input(value, operation)
    }

    #[inline(never)]
    fn record_input<T>(
        &self,
        value: T,
        operation: OriginOperation
    ) -> Result<TaggedValue<T>, TranscriptError> {
        let mut origins = self.inspection.lock()
            .map_err(|_| TranscriptError::InspectionStatePoisoned)?;
        let origin = ValueOrigin::from_operation(operation, &origins)?;
        let origin_id = origins.push(origin);
        Ok(TaggedValue {
            value,
            transcript_id: self.transcript_id,
            origin_id: Some(origin_id),
            inspection: Arc::downgrade(&self.inspection)
        })
    }

    /// associate native payload with an already observed commitment
    ///
    /// this is a trusted integration assertion, not a commitment verification
    /// the caller must have committed this value or authenticate it in the native verifier
    /// binding performs no observation or sampling and creates no transcript element
    /// use bind_committed_response for a value whose computation is already tracked
    pub fn bind_committed_value<T>(
        &self,
        commitment_label: &str,
        value: T
    ) -> Result<TaggedValue<T>, TranscriptError> {
        self.bind_value_to_commitment(commitment_label, value, None)
    }

    /// bind a computed value to a new commitment while retaining its journal edge
    ///
    /// the caller must establish that the commitment covers this exact value
    /// the computation must precede the recorded commitment, including before its challenges
    /// later arithmetic uses the commitment's submission round, as for authenticated openings
    /// previous arithmetic remains in the journal and no challenge dependency is invented
    pub fn bind_committed_response<T>(
        &self,
        commitment_label: &str,
        mut response: TaggedValue<T>
    ) -> Result<TaggedValue<T>, TranscriptError> {
        let source = if self.inspections_enabled() {
            if response.transcript_id != self.transcript_id
                || !std::ptr::eq(response.inspection.as_ptr(), Arc::as_ptr(&self.inspection))
            {
                return Err(TranscriptError::DifferentTranscripts);
            }
            Some((response.origin_id.ok_or(TranscriptError::InspectionUnavailable)?, &mut response.inspection))
        } else {
            None
        };
        self.bind_value_to_commitment(commitment_label, response.value, source)
    }

    fn bind_value_to_commitment<T>(
        &self,
        commitment_label: &str,
        value: T,
        source: Option<(usize, &mut Weak<Mutex<OriginJournal>>)>
    ) -> Result<TaggedValue<T>, TranscriptError> {
        let commitment = self.elements.get(commitment_label)
            .ok_or_else(|| TranscriptError::UnknownElement(commitment_label.to_string()))?;
        if commitment.category != ObjectCategory::Commitment {
            return Err(TranscriptError::TypeError(format!(
                "Transcript element '{commitment_label}' is not a commitment"
            )));
        }
        if !self.inspections_enabled() {
            return Ok(TaggedValue::new(value, self.transcript_id));
        }
        let commitment_id = commitment.origin_id.ok_or(TranscriptError::InspectionUnavailable)?;
        let mut origins = self.inspection.lock()
            .map_err(|_| TranscriptError::InspectionStatePoisoned)?;
        let source_id = source.as_ref().map(|(id, _)| *id);
        if source_id.is_some_and(|id| id >= origins.len()) {
            return Err(TranscriptError::InspectionUnavailable);
        }
        if source_id.is_some_and(|id| id >= commitment_id) {
            return Err(TranscriptError::TypeError(
                "A computed value must precede the commitment that binds it".to_string()
            ));
        }
        let commitment_origin = origins.get(commitment_id)
            .ok_or(TranscriptError::InspectionUnavailable)?;
        let origin = ValueOrigin {
            operation: OriginOperation::CommittedValue { commitment: commitment_id, source: source_id },
            rounds: commitment_origin.rounds.clone(),
        };
        let origin_id = origins.push(origin);
        // reuse the consumed response link only after all checks and the journal append succeed
        let inspection = match source {
            Some((_, link)) => std::mem::take(link),
            None => Arc::downgrade(&self.inspection)
        };
        Ok(TaggedValue {
            value,
            transcript_id: self.transcript_id,
            origin_id: Some(origin_id),
            inspection
        })
    }

    /// preserve the computation when sending a message without changing its category
    /// the native backend observes the value once after registration preflight
    pub fn add_computed_message<T>(
        &mut self,
        name: &str,
        message: TaggedValue<T>
    ) -> Result<TaggedValue<T>, TranscriptError>
    where
        B: TranscriptInput<T, Value = T>
    {
        self.add_computed(name, message, ObjectCategory::Message)
    }

    /// preserve the computed origin when registering a prover response
    /// arithmetic has already applied the heuristic to every recorded interaction
    /// registration preserves the source provenance and does not invent new dependencies
    pub fn add_response<T>(
        &mut self,
        name: &str,
        response: TaggedValue<T>
    ) -> Result<TaggedValue<T>, TranscriptError>
    where
        B: TranscriptInput<T, Value = T>
    {
        self.add_computed(name, response, ObjectCategory::Response)
    }

    fn add_computed<T>(
        &mut self,
        name: &str,
        value: TaggedValue<T>,
        category: ObjectCategory
    ) -> Result<TaggedValue<T>, TranscriptError>
    where
        B: TranscriptInput<T, Value = T>
    {
        if self.inspections_enabled() && value.transcript_id != self.transcript_id {
            return Err(TranscriptError::DifferentTranscripts);
        }
        if self.elements.contains_key(name) {
            return Err(TranscriptError::TypeError(format!(
                "Transcript element '{}' already exists",
                name,
            )));
        }
        self.validate_element(name, category)?;
        if !self.inspections_enabled() {
            self.backend.observe(name, &value.value);
            return self.register_with_origin(
                name, "prover", category, value.value, None, None
            );
        }
        let source = value.origin_id.ok_or(TranscriptError::InspectionUnavailable)?;
        if !std::ptr::eq(value.inspection.as_ptr(), Arc::as_ptr(&self.inspection)) {
            return Err(TranscriptError::DifferentTranscripts);
        }
        let inspection = Arc::clone(&self.inspection);
        let mut origins = inspection.lock()
            .map_err(|_| TranscriptError::InspectionStatePoisoned)?;
        if source >= origins.len() {
            return Err(TranscriptError::InspectionUnavailable);
        }
        self.backend.observe(name, &value.value);
        self.register_with_origin(
            name, "prover", category, value.value,
            Some(source), Some(&mut origins)
        )
    }

    /// register an externally received response without assuming how the prover computed it
    /// its receipt round is retained, while its binding boundary is the preceding challenge round
    /// this role does not add challenge provenance or authorize fresh commitments and messages
    /// the protocol verifier must still validate the response using its verification equations
    pub fn add_received_response<V>(
        &mut self,
        label: &str,
        value: V
    ) -> Result<TaggedValue<B::Value>, TranscriptError>
    where
        B: TranscriptInput<V>
    {
        self.add(label, "prover", ObjectCategory::Response, value)
    }

    /// optionally inspect registered operands without performing an arithmetic operation
    /// arithmetic applies the same round-provenance heuristic automatically
    /// warning policy retains an explicit finding with no arithmetic operation id
    pub fn check_cross_round_interaction(
        &self, object1: &str, object2: &str
    ) -> Result<(), TranscriptError> {
        if !self.inspections_enabled() {
            return Ok(());
        }
        let info1 = self.elements.get(object1).ok_or_else(||
            TranscriptError::UnknownElement(object1.into()))?;
        let info2 = self.elements.get(object2).ok_or_else(||
            TranscriptError::UnknownElement(object2.into()))?;
        let mut origins = self.inspection.lock()
            .map_err(|_| TranscriptError::InspectionStatePoisoned)?;
        let origin1 = info1.origin_id.ok_or(TranscriptError::InspectionUnavailable)?;
        let origin2 = info2.origin_id.ok_or(TranscriptError::InspectionUnavailable)?;
        let left = origins.get(origin1).ok_or(TranscriptError::InspectionUnavailable)?;
        let right = origins.get(origin2).ok_or(TranscriptError::InspectionUnavailable)?;
        if origins.cross_round_policy == CrossRoundPolicy::Warning
            && OriginJournal::suspicious_interaction(left, right, left.rounds.latest().max(right.rounds.latest()))
        {
            origins.warnings.push(WarningRecord { operation_id: None, left: origin1, right: origin2 });
            Ok(())
        } else {
            origins.check_interaction(left, right, origin1, origin2)
        }
    }

}

impl TranscriptInspector {
    /// create several scalar challenges in one logical round using exact integer encoding
    /// the supplied order applies only to this batch
    pub fn record_challenges<H: FSHash>(
        &mut self,
        challenge_names: &[&str],
        used_names: &[&str],
        order: &BigInt
    ) -> Result<Vec<TaggedValue>, TranscriptError> {
        if challenge_names.is_empty() {
            return Err(TranscriptError::TypeError(
                "At least one challenge name is required".to_string()
            ));
        }
        if order <= &BigInt::one() {
            return Err(TranscriptError::TypeError("Order must be greater than one".to_string()));
        }
        self.generate_challenges(challenge_names, used_names, |backend| {
            backend.challenges::<H>(challenge_names.len(), order)
        })
    }

    /// create one scalar challenge and finish the current logical round
    pub fn record_challenge<H: FSHash>(
        &mut self,
        challenge_name: &str,
        used_names: &[&str],
        order: &BigInt
    ) -> Result<TaggedValue, TranscriptError> {
        self.record_challenges::<H>(&[challenge_name], used_names, order)?
            .into_iter()
            .next()
            .ok_or_else(|| TranscriptError::TypeError(
                "Challenge generation returned no value".to_string()
            ))
    }
}

// allow using arbitrary hash-function compatible to Digest
pub trait FSHash {
    fn hash(input: &[u8]) -> Vec<u8>;
}

impl<D: Digest> FSHash for D {
    fn hash(input: &[u8]) -> Vec<u8> {
        let mut h = <D as Digest>::new();
        h.update(input);
        h.finalize().to_vec()
    }
}


#[cfg(test)]
#[path = "tests/support/journal_storage.rs"]
mod journal_storage_tests;
#[cfg(test)]
#[path = "tests/support/origin_identity.rs"]
mod origin_identity_tests;
#[cfg(test)]
#[path = "tests/support/fri_inspector_access.rs"]
mod fri_inspector_access;

#[cfg(test)]
#[path = "tests/support/inspector_access.rs"]
mod inspector_access;

#[cfg(test)]
#[path = "tests/support/pcs_arithmetic.rs"]
mod pcs_arithmetic_tests;
#[cfg(test)]
#[path = "tests/support/owned_operations.rs"]
mod owned_operations_tests;
#[cfg(test)]
#[path = "tests/support/origin_labels.rs"]
mod origin_labels_tests;

#[cfg(test)]
#[path = "tests/support/native_input.rs"]
mod native_input_tests;

#[cfg(test)]
#[path = "tests/support/collection.rs"]
mod collection_tests;


#[cfg(test)]
mod tests {
    use super::*;

    fn test_transcript(label: &[u8]) -> TranscriptInspector {
        TranscriptInspector::new(label)
    }

    fn expected_challenge<H: FSHash>(
        transcript: &TranscriptInspector,
        order: &BigInt
    ) -> BigInt {
        BigInt::from_bytes_be(
            num_bigint::Sign::Plus,
            &H::hash(transcript.transcript_bytes())
        )
        .mod_floor(order)
    }

    #[test]
    fn new_enables_full_inspection() {
        let transcript = test_transcript(b"full-by-default");

        assert_eq!(transcript.mode(), InspectionMode::Full);
    }

    #[test]
    fn committed_response_keeps_source_at_a_new_submission_boundary() {
        let mut transcript = test_transcript(b"commitment-binding");
        transcript.add_generator("g", Value::int(2)).unwrap();
        let message = transcript.add_message("m", Value::int(3)).unwrap();
        let alpha = transcript.record_challenge::<sha3::Sha3_256>(
            "alpha", &["g", "m"], &BigInt::from(17)
        ).unwrap();
        let response = (message * alpha).unwrap();
        let source = response.origin_id.unwrap();
        let commitment = transcript.add_commitment("c", Value::int(9)).unwrap();
        let commitment_id = commitment.origin_id.unwrap();
        let index = transcript.index;
        let round = transcript.round;
        let bytes = transcript.transcript_bytes().to_vec();
        let elements = transcript.elements.len();

        let bound = transcript.bind_committed_response("c", response).unwrap();
        let origins = transcript.inspection.lock().unwrap();
        let origin = &origins[bound.origin_id.unwrap()];
        assert_eq!(origin.operation, OriginOperation::CommittedValue {
            commitment: commitment_id, source: Some(source)
        });
        assert_eq!(origin.rounds.submitted_ids().as_deref(), Some([1].as_slice()));
        assert_eq!(origin.rounds.latest(), None);
        assert_eq!(origins[source].rounds.submitted_ids().as_deref(), Some([0].as_slice()));
        assert_eq!(origins[source].rounds.latest(), Some(0));
        assert_eq!(transcript.index, index);
        assert_eq!(transcript.round, round);
        assert_eq!(transcript.elements.len(), elements);
        assert_eq!(transcript.transcript_bytes(), bytes);
    }

    #[test]
    fn local_input_keeps_unknown_provenance_without_registration() {
        for mode in [InspectionMode::Full, InspectionMode::Disabled] {
            let transcript = TranscriptInspector::with_mode(b"local-input", mode);
            let bytes = transcript.transcript_bytes().to_vec();
            let value = transcript.track_local_value(Value::int(9)).unwrap();
            assert_eq!(value.as_bigint(), Some(&BigInt::from(9)));
            assert_eq!(transcript.index, 0);
            assert_eq!(transcript.round, 0);
            assert!(transcript.elements.is_empty());
            assert!(transcript.challenges.is_empty());
            assert_eq!(transcript.constant_num, 0);
            assert_eq!(transcript.transcript_bytes(), bytes);
            let origins = transcript.inspection.lock().unwrap();
            if mode == InspectionMode::Full {
                let origin = &origins[value.origin_id.unwrap()];
                assert_eq!(origin.operation, OriginOperation::LocalInput);
                assert!(origin.rounds.submitted().is_none());
                assert!(origin.rounds.latest().is_none());
            } else {
                assert!(origins.is_empty());
                assert!(value.origin_id.is_none());
            }
        }
    }

    #[test]
    fn inspection_mode_does_not_change_valid_challenges() {
        use sha3::Sha3_256;

        let order = secp256k1_order();
        let mut full = TranscriptInspector::with_mode(
            b"same-protocol",
            InspectionMode::Full
        );
        let mut disabled = TranscriptInspector::with_mode(
            b"same-protocol",
            InspectionMode::Disabled
        );

        for transcript in [&mut full, &mut disabled] {
            transcript.add_generator("g", Value::int(2)).unwrap();
            transcript.add_message("m", Value::int(3)).unwrap();
        }

        let full_challenge = full
            .record_challenge::<Sha3_256>("e", &["g", "m"], &order)
            .unwrap();
        let disabled_challenge = disabled
            .record_challenge::<Sha3_256>("e", &["g", "m"], &order)
            .unwrap();

        assert_eq!(full_challenge.as_bigint(), disabled_challenge.as_bigint());
        assert_eq!(full.transcript_bytes(), disabled.transcript_bytes());
    }

    #[test]
    fn disabled_mode_skips_security_checks() {
        use sha3::Sha3_256;

        let mut transcript = TranscriptInspector::with_mode(
            b"disabled-checks",
            InspectionMode::Disabled
        );

        transcript
            .record_challenge::<Sha3_256>(
                "e",
                &["unknown"],
                &BigInt::from(97)
            )
            .unwrap();
        transcript.add_public_key("late-key", Value::int(3)).unwrap();
        assert!(transcript
            .check_cross_round_interaction("unknown", "unknown")
            .is_ok());
    }

    #[test]
    fn disabled_mode_does_not_retain_inspection_graphs() {
        use sha3::Sha3_256;

        let mut transcript = TranscriptInspector::with_mode(
            b"disabled-metadata",
            InspectionMode::Disabled
        );
        transcript.add_generator("g", Value::int(2)).unwrap();
        transcript.add_message("m", Value::int(3)).unwrap();
        let challenge = transcript
            .record_challenge::<Sha3_256>("e", &["g", "m"], &BigInt::from(97))
            .unwrap();
        transcript
            .add_response("r", challenge)
            .unwrap();

        assert!(transcript.challenges.is_empty());
        assert!(transcript.inspection.lock().unwrap().is_empty());
        assert_eq!(transcript.elements.len(), 4);
    }

    #[test]
    fn disabled_mode_accepts_foreign_response() {
        let mut source = test_transcript(b"source");
        let response = source.add_constant("response", Value::int(5)).unwrap();
        let mut transcript = TranscriptInspector::with_mode(
            b"disabled-response",
            InspectionMode::Disabled
        );

        assert!(transcript
            .add_response("response", response)
            .is_ok());
    }

    #[test]
    fn disabled_transcripts_allow_cross_transcript_arithmetic() {
        let mut first = TranscriptInspector::with_mode(
            b"first",
            InspectionMode::Disabled
        );
        let mut second = TranscriptInspector::with_mode(
            b"second",
            InspectionMode::Disabled
        );
        let left = first.add_constant("left", Value::int(2)).unwrap();
        let right = second.add_constant("right", Value::int(3)).unwrap();

        assert_eq!((left + right).unwrap().as_bigint(), Some(&BigInt::from(5)));
    }

    #[test]
    fn disabled_mode_keeps_structural_validation() {
        use sha3::Sha3_256;

        let mut transcript = TranscriptInspector::with_mode(
            b"structural-validation",
            InspectionMode::Disabled
        );
        transcript.add_message("m", Value::int(3)).unwrap();

        assert!(matches!(
            transcript.add_message("m", Value::int(4)),
            Err(TranscriptError::DuplicateElementLabel(_))
        ));
        assert!(matches!(
            transcript.record_challenge::<Sha3_256>(
                "e",
                &["m"],
                &BigInt::one()
            ),
            Err(TranscriptError::TypeError(_))
        ));
    }

    #[test]
    fn test_scalar_mul_real_curve() {
        let g = ProjectivePoint::GENERATOR;
        let s = bigint_to_scalar(&BigInt::from(2));
        let two_g = g * s;
        let g_plus_g = g + g;
        assert_eq!(two_g, g_plus_g);
    }

    #[test]
    fn test_tagged_arithmetic_points() {
        let insp = test_transcript(b"tagged-arithmetic");
        let g = insp.tag(Value::Point(ProjectivePoint::GENERATOR));
        let s = insp.tag(Value::Integer(BigInt::from(3)));
        let prod = (&s * &g).unwrap();
        let prod2 = (&g * &s).unwrap();
        assert_eq!(prod.value, prod2.value);
    }

    #[test]
    fn tagged_list_access_is_checked() {
        let transcript = test_transcript(b"tagged-list-access");
        let list = transcript.tag(Value::List(vec![Value::int(3)]));
        let integer = transcript.tag(Value::int(3));

        assert_eq!(list.get(0).unwrap().as_bigint(), Some(&BigInt::from(3)));
        assert!(list.get(1).is_err());
        assert!(integer.get(0).is_err());
    }

    #[test]
    fn test_cross_transcript_error() {
        let a = test_transcript(b"transcript-a");
        let b = test_transcript(b"transcript-b");
        let v1 = a.tag(Value::Integer(BigInt::from(1)));
        let v2 = b.tag(Value::Integer(BigInt::from(2)));
        assert_ne!(a.get_transcript_id(), b.get_transcript_id());
        assert!((&v1 + &v2).is_err());
    }

    #[test]
    fn test_specialized_add_methods() {
        let mut transcript = test_transcript(b"specialized-add-methods");

        transcript.add_generator("g", Value::int(2)).unwrap();
        transcript.add_public_key("pk", Value::int(3)).unwrap();
        transcript.add_commitment("commitment", Value::int(5)).unwrap();
        transcript.add_message_for("message", "prover2", Value::int(7)).unwrap();
        transcript.add_constant("constant", Value::int(11)).unwrap();

        assert_eq!(transcript.elements["g"].category, ObjectCategory::Generator);
        assert_eq!(transcript.elements["pk"].category, ObjectCategory::Pubkey);
        assert_eq!(transcript.elements["commitment"].category, ObjectCategory::Commitment);
        assert_eq!(transcript.elements["message"].category, ObjectCategory::Message);
        assert_eq!(transcript.elements["constant"].category, ObjectCategory::Constant);
        assert_eq!(transcript.elements["g"].subject, "verifier");
        assert_eq!(transcript.elements["pk"].subject, "prover");
        assert_eq!(transcript.elements["message"].subject, "prover2");
    }

    #[test]
    fn repeated_element_label_is_rejected_without_mutation() {
        let mut transcript = test_transcript(b"repeated-label");
        transcript.add_commitment("element", Value::int(2)).unwrap();
        let transcript_before = transcript.transcript_bytes().to_vec();
        let elements_before = transcript.elements.len();

        let result = transcript.add_message("element", Value::int(3));

        assert!(matches!(
            result,
            Err(TranscriptError::DuplicateElementLabel(label)) if label == "element"
        ));
        assert_eq!(transcript.transcript_bytes(), transcript_before);
        assert_eq!(transcript.elements.len(), elements_before);
    }

    #[test]
    fn empty_element_label_is_rejected_without_mutation() {
        let mut transcript = test_transcript(b"empty-label");
        let transcript_before = transcript.transcript_bytes().to_vec();

        let result = transcript.add_message("", Value::int(3));

        assert!(matches!(result, Err(TranscriptError::EmptyElementLabel)));
        assert_eq!(transcript.transcript_bytes(), transcript_before);
        assert!(transcript.elements.is_empty());
    }

    #[test]
    fn test_cross_round_challenge() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"cross-round-safe");
        transcript.add("g", "verifier", ObjectCategory::Generator, Value::int(2)).unwrap();
        let message = transcript.add_message("m", Value::int(3)).unwrap();
        let challenge = transcript.record_challenge::<Sha3_256>("e", &["g", "m"], &BigInt::from(97)).unwrap();
        let later = transcript.add_message("later", Value::int(5)).unwrap();
        let next = transcript.record_challenge::<Sha3_256>("next", &["g", "m", "later"], &BigInt::from(97)).unwrap();
        let response = ((challenge + next).unwrap() + message).unwrap();
        let response = transcript.add_response("z", response).unwrap();

        assert!(transcript.check_cross_round_interaction("z", "later").is_ok());
        assert!((response + later).is_ok());
    }

    #[test]
    fn test_cross_round_without_challenge() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"cross-round-unsafe");
        transcript.add("g", "verifier", ObjectCategory::Generator, Value::int(2)).unwrap();
        transcript.add("m", "verifier", ObjectCategory::Message, Value::int(3)).unwrap();
        transcript.record_challenge::<Sha3_256>("e", &["g", "m"], &BigInt::from(97)).unwrap();
        transcript.add("z", "prover", ObjectCategory::Response, Value::int(5)).unwrap();

        assert!(matches!(
            transcript.check_cross_round_interaction("z", "m"),
            Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))
        ));
    }

    #[test]
    fn test_raw_challenge_copy() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"cross-round-invalid-challenge");
        transcript.add("g", "verifier", ObjectCategory::Generator, Value::int(2)).unwrap();
        let message = transcript.add_message("m", Value::int(3)).unwrap();
        let challenge = transcript.record_challenge::<Sha3_256>("e", &["g", "m"], &BigInt::from(97)).unwrap();
        let copy = transcript.add_constant("copy", challenge.into_value()).unwrap();
        let unprotected = (copy * message).unwrap();
        let later = transcript.add_message("later", Value::int(5)).unwrap();

        assert!(matches!(
            unprotected + later,
            Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))
        ));
    }

    #[test]
    fn owned_tagged_values_support_natural_rust_operators() {
        let transcript = test_transcript(b"owned-operators");
        let e = transcript.tag(Value::int(7));
        let message = transcript.tag(Value::int(3));
        let public_key = transcript.tag(Value::int(29));

        let e_msg = (e * message).unwrap();
        let response = (public_key - e_msg).unwrap();

        assert_eq!(response.as_bigint(), Some(&BigInt::from(8)));
    }

    #[test]
    fn test_response_preserves_dependencies() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"response-api");
        transcript.add("g", "verifier", ObjectCategory::Generator, Value::int(2)).unwrap();
        let message = transcript.add_message("m", Value::int(3)).unwrap();
        let challenge = transcript.record_challenge::<Sha3_256>("e", &["g", "m"], &BigInt::from(97)).unwrap();
        let response = (challenge * message).unwrap();
        let response = transcript.add_response("z", response).unwrap();

        let origins = transcript.inspection.lock().unwrap();
        let origin = &origins[response.origin_id.unwrap()];
        assert_eq!(origin.rounds.submitted_ids().as_deref(), Some([0].as_slice()));
        assert_eq!(origin.rounds.latest(), Some(0));
    }

    #[derive(Default, Debug, PartialEq, Eq)]
    struct ComputedMessageBackend {
        bytes: Vec<u8>,
        observed: usize,
        sampled: usize,
    }

    impl TranscriptInput<i64> for ComputedMessageBackend {
        type Value = i64;

        fn into_value(value: i64) -> i64 { value }

        fn observe(&mut self, _: &str, value: &i64) {
            self.observed += 1;
            self.bytes.extend_from_slice(&value.to_le_bytes());
        }
    }

    impl ChallengeSource<i64> for ComputedMessageBackend {
        type Parameters = ();

        fn sample(&mut self, _: &str, _: &()) -> i64 {
            self.sampled += 1;
            let value = self.bytes.iter().map(|byte| i64::from(*byte)).sum::<i64>() + 7;
            self.bytes.extend_from_slice(&value.to_le_bytes());
            value
        }
    }

    fn computed_message_transcript(mode: InspectionMode) -> TranscriptInspector<ComputedMessageBackend> {
        TranscriptInspector::with_backend_and_mode(ComputedMessageBackend::default(), mode)
            .require_generator(false)
    }

    #[test]
    fn computed_message_preserves_source_and_category() {
        let mut transcript = computed_message_transcript(InspectionMode::Full);
        let message = transcript.add_message("m", 3i64).unwrap();
        let alpha = transcript.sample_challenge::<i64>("alpha", &["m"], &()).unwrap();
        let computed = (message * alpha).unwrap();
        let source_id = computed.origin_id.unwrap();
        let source = transcript.inspection.lock().unwrap()[source_id].clone();
        let index = transcript.index;
        let round = transcript.round;
        let before = transcript.inspection.lock().unwrap().len();
        let registered = transcript.add_computed_message("evaluation", computed).unwrap();

        assert_eq!(*registered.value(), 30);
        assert_eq!(transcript.backend.observed, 2);
        assert_eq!(transcript.backend.sampled, 1);
        assert_eq!(transcript.round, round);
        assert_eq!(transcript.index, index + 1);
        let element = &transcript.elements["evaluation"];
        assert_eq!(element.category, ObjectCategory::Message);
        assert_eq!(element.subject, "prover");
        assert_eq!(element.round, round);
        assert_eq!(element.origin_id, registered.origin_id);
        let journal = transcript.inspection.lock().unwrap();
        assert_eq!(journal.len(), before + 1);
        let origin = &journal[registered.origin_id.unwrap()];
        assert_eq!(origin.operation, OriginOperation::Registered {
            element_index: index, source: Some(source_id)
        });
        assert_eq!(origin.rounds.submitted(), source.rounds.submitted());
        assert_eq!(origin.rounds.latest(), source.rounds.latest());
        assert_eq!(origin.rounds.required(), source.rounds.required());
        assert_eq!(journal[source_id], source);
        assert_eq!(&*journal.labels[index], "evaluation");
    }

    #[test]
    fn computed_message_keeps_native_bytes_and_challenge() {
        let mut native = ComputedMessageBackend::default();
        native.observe("m", &3);
        let alpha = native.sample("alpha", &());
        native.observe("evaluation", &(3 * alpha));
        let expected = native.sample("beta", &());
        for mode in [InspectionMode::Full, InspectionMode::Disabled] {
            let mut transcript = computed_message_transcript(mode);
            let message = transcript.add_message("m", 3i64).unwrap();
            let alpha = transcript.sample_challenge::<i64>("alpha", &["m"], &()).unwrap();
            let computed = (message * alpha).unwrap();
            let registered = transcript.add_computed_message("evaluation", computed).unwrap();
            let beta = transcript.sample_challenge::<i64>("beta", &["m", "evaluation"], &()).unwrap();
            assert_eq!(*beta.value(), expected);
            assert_eq!(transcript.backend, native);
            assert_eq!(transcript.elements["evaluation"].category, ObjectCategory::Message);
            if mode == InspectionMode::Disabled {
                assert!(registered.origin_id.is_none());
                assert!(transcript.inspection.lock().unwrap().is_empty());
            }
        }
    }

    #[test]
    fn computed_message_preflight_does_not_observe_or_register() {
        for case in ["foreign", "missing", "foreign_owner", "out_of_range", "duplicate", "empty"] {
            let mut transcript = computed_message_transcript(InspectionMode::Full);
            transcript.add_message("taken", 3i64).unwrap();
            let other = computed_message_transcript(InspectionMode::Full);
            let mut value = if matches!(case, "foreign" | "foreign_owner") {
                other.track_local_value(5i64).unwrap()
            } else {
                transcript.track_local_value(5i64).unwrap()
            };
            let name = match case {
                "duplicate" => "taken",
                "empty" => "",
                _ => "evaluation",
            };
            match case {
                "missing" => value.origin_id = None,
                "foreign_owner" => value.transcript_id = transcript.transcript_id,
                "out_of_range" => value.origin_id = Some(usize::MAX),
                _ => {}
            }
            let journal = transcript.inspection.lock().unwrap().clone();
            let bytes = transcript.backend.bytes.clone();
            let state = (transcript.backend.observed, transcript.backend.sampled,
                transcript.index, transcript.round, transcript.elements.len());
            let error = transcript.add_computed_message(name, value).unwrap_err();
            assert!(match case {
                "foreign" | "foreign_owner" => matches!(error, TranscriptError::DifferentTranscripts),
                "missing" | "out_of_range" => matches!(error, TranscriptError::InspectionUnavailable),
                "duplicate" => matches!(error, TranscriptError::TypeError(_)),
                "empty" => matches!(error, TranscriptError::EmptyElementLabel),
                _ => unreachable!(),
            }, "{case}: {error:?}");
            assert_eq!(transcript.backend.bytes, bytes);
            assert_eq!((transcript.backend.observed, transcript.backend.sampled,
                transcript.index, transcript.round, transcript.elements.len()), state);
            assert_eq!(*transcript.inspection.lock().unwrap(), journal);
        }
    }

    #[test]
    fn computed_message_disabled_still_validates_labels() {
        let mut transcript = computed_message_transcript(InspectionMode::Disabled);
        let value = transcript.track_local_value(5i64).unwrap();
        transcript.add_computed_message("evaluation", value.clone()).unwrap();
        let before = transcript.backend.bytes.clone();
        assert!(matches!(transcript.add_computed_message("evaluation", value.clone()), Err(TranscriptError::TypeError(_))));
        assert!(matches!(transcript.add_computed_message("", value), Err(TranscriptError::EmptyElementLabel)));
        assert_eq!(transcript.backend.observed, 1);
        assert_eq!(transcript.backend.bytes, before);
        assert_eq!(transcript.elements.len(), 1);
        assert!(transcript.inspection.lock().unwrap().is_empty());
    }

    #[test]
    fn computed_message_checks_poison_before_observe() {
        use std::panic::{AssertUnwindSafe, catch_unwind};

        let mut transcript = computed_message_transcript(InspectionMode::Full);
        let value = transcript.track_local_value(5i64).unwrap();
        let inspection = Arc::clone(&transcript.inspection);
        let before = inspection.lock().unwrap().clone();
        assert!(catch_unwind(AssertUnwindSafe(|| {
            let _guard = inspection.lock().unwrap();
            panic!("poison fixture");
        })).is_err());
        assert!(matches!(transcript.add_computed_message("evaluation", value),
            Err(TranscriptError::InspectionStatePoisoned)));
        assert_eq!(transcript.backend.observed, 0);
        assert!(transcript.backend.bytes.is_empty());
        assert!(transcript.elements.is_empty());
        assert_eq!(transcript.index, 0);
        assert_eq!(*inspection.lock().unwrap_err().into_inner(), before);
    }

    #[test]
    fn add_response_does_not_mutate_transcript_when_origin_is_invalid() {
        let mut transcript = test_transcript(b"response-api-invalid");
        let before = transcript.transcript_bytes().to_vec();

        let mut response = transcript.tag(Value::int(5));
        let origins = transcript.inspection.lock().unwrap().clone();
        response.origin_id = Some(usize::MAX);
        assert!(matches!(transcript.add_response("z", response), Err(TranscriptError::InspectionUnavailable)));
        assert_eq!(*transcript.inspection.lock().unwrap(), origins);
        assert_eq!(transcript.transcript_bytes(), before);
        assert!(!transcript.elements.contains_key("z"));
    }

    #[test]
    fn add_response_rejects_name_of_an_existing_non_response() {
        let mut transcript = test_transcript(b"response-name-collision");
        transcript.add("z", "verifier", ObjectCategory::Generator, Value::int(2)).unwrap();
        let before = transcript.transcript_bytes().to_vec();

        let response = transcript.tag(Value::int(5));
        assert!(matches!(
            transcript.add_response("z", response),
            Err(TranscriptError::TypeError(_))
        ));
        assert_eq!(transcript.transcript_bytes(), before);
    }

    #[test]
    fn add_response_rejects_repeated_response_name() {
        let mut transcript = test_transcript(b"repeated-response-name");
        let response = transcript.tag(Value::int(5));
        let registered = transcript.add_response("z", response).unwrap();
        let before = transcript.transcript_bytes().to_vec();

        let response = transcript.tag(Value::int(7));
        assert!(matches!(
            transcript.add_response("z", response),
            Err(TranscriptError::TypeError(_))
        ));
        assert_eq!(transcript.transcript_bytes(), before);
        assert_eq!(transcript.elements["z"].origin_id, registered.origin_id);
        assert_eq!(registered.as_bigint(), Some(&BigInt::from(5)));
    }

    #[test]
    fn several_challenges_can_belong_to_one_round() {
        use sha3::Sha3_256;

        let order = secp256k1_order();
        let mut transcript = test_transcript(b"same-round-challenges");
        transcript.add("g", "verifier", ObjectCategory::Generator, Value::int(2)).unwrap();
        transcript.add("m", "verifier", ObjectCategory::Message, Value::int(3)).unwrap();

        let challenges = transcript
            .record_challenges::<Sha3_256>(&["y", "z"], &["g", "m"], &order)
            .unwrap();

        assert_eq!(challenges.len(), 2);
        assert_eq!(transcript.elements["y"].round, 0);
        assert_eq!(transcript.elements["z"].round, 0);
        assert_eq!(transcript.round, 1);
        for challenge in &challenges {
            let value = challenge.as_bigint().unwrap();
            assert!(value >= &BigInt::zero());
            assert!(value < &order);
        }
        assert_ne!(challenges[0].as_bigint(), challenges[1].as_bigint());

        let scalar = transcript.add_constant("scalar", Value::int(5)).unwrap();
        for (index, challenge) in challenges.into_iter().enumerate() {
            let label = format!("response_{index}");
            let response = (challenge * &scalar).unwrap();
            transcript.add_response(&label, response).unwrap();
            assert!(transcript.check_cross_round_interaction(&label, "g").is_ok());
        }
    }

    #[test]
    fn challenge_inputs_are_stored_as_element_indices() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"indexed-challenge-inputs");
        transcript.add_generator("g", Value::int(2)).unwrap();
        transcript.add_message("m", Value::int(3)).unwrap();
        let expected = HashSet::from([
            transcript.elements["g"].index,
            transcript.elements["m"].index
        ]);

        transcript
            .record_challenge::<Sha3_256>("e", &["g", "m"], &BigInt::from(97))
            .unwrap();

        assert_eq!(transcript.challenges["e"], expected);
    }

    #[test]
    fn test_multi_round_interaction() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"non-adjacent-rounds");
        transcript.add("g", "verifier", ObjectCategory::Generator, Value::int(2)).unwrap();
        let message = transcript.add_message("m", Value::int(3)).unwrap();
        let mut challenges = transcript
            .record_challenges::<Sha3_256>(&["y", "z"], &["g", "m"], &BigInt::from(97))
            .unwrap().into_iter();
        let y = challenges.next().unwrap();
        let z = challenges.next().unwrap();
        let r1 = (y * &message).unwrap();
        transcript.add_response("r1", r1).unwrap();
        let x = transcript
            .record_challenge::<Sha3_256>("x", &["g", "m", "r1"], &BigInt::from(97))
            .unwrap();
        assert!((&x * &message).is_ok());
        let scalar = transcript.add_constant("scalar", Value::int(7)).unwrap();
        let r2 = (x * scalar).unwrap();
        let r2 = transcript.add_response("r2", r2).unwrap();

        assert!(transcript.check_cross_round_interaction("r2", "r1").is_ok());
        assert!(transcript.check_cross_round_interaction("r2", "g").is_ok());

        let mixed = (r2 + (z * message).unwrap()).unwrap();
        transcript.add_response("mixed", mixed).unwrap();
        assert!(transcript.check_cross_round_interaction("mixed", "g").is_ok());
        assert!(transcript.check_cross_round_interaction("mixed", "r1").is_ok());
        transcript.add_message("later", Value::int(13)).unwrap();
        assert!(matches!(
            transcript.check_cross_round_interaction("mixed", "later"),
            Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))
        ));
    }

    #[test]
    fn cross_round_check_supports_an_arbitrary_number_of_rounds() {
        use sha3::Sha3_256;

        // cross both the submitted mask and compact challenge boundaries
        const ROUND_COUNT: usize = 257;
        let mut transcript = test_transcript(b"arbitrary-round-count");
        transcript.add("g", "verifier", ObjectCategory::Generator, Value::int(2)).unwrap();
        let message = transcript.add_message("m", Value::int(3)).unwrap();
        let mut prover_elements = vec!["g".to_string(), "m".to_string()];
        let mut chain = message.clone();

        for round in 0..ROUND_COUNT {
            let message_name = format!("m_{round}");
            let current = transcript.add_message(&message_name, Value::int(3)).unwrap();
            prover_elements.push(message_name);
            if round > 0 {
                assert!(matches!(
                    &chain + &current,
                    Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))
                ));
            }
            let challenge_name = format!("e_{round}");
            let response_name = format!("r_{round}");
            let used_names: Vec<&str> = prover_elements.iter().map(String::as_str).collect();
            let challenge = transcript
                .record_challenge::<Sha3_256>(
                    &challenge_name,
                    &used_names,
                    &BigInt::from(97)
                )
                .unwrap();
            let covered = (challenge * chain).unwrap();
            chain = (covered + current).unwrap();
            let response = transcript
                .add_response(
                    &response_name,
                    chain.clone()
                )
                .unwrap();
            assert_eq!(response.value(), chain.value());

            let previous_round_object = if round == 0 {
                "g"
            } else {
                prover_elements.last().unwrap().as_str()
            };
            assert!(transcript
                .check_cross_round_interaction(&response_name, previous_round_object)
                .is_ok());
            prover_elements.push(response_name);
        }

        let final_response = format!("r_{}", ROUND_COUNT - 1);
        assert_eq!(transcript.round, ROUND_COUNT);
        assert!(transcript.check_cross_round_interaction(&final_response, "m").is_ok());
        transcript.add_response("mixed", chain).unwrap();
        assert!(transcript
            .check_cross_round_interaction("mixed", "g")
            .is_ok());
        let origins = transcript.inspection.lock().unwrap();
        let mixed = &origins[transcript.elements["mixed"].origin_id.unwrap()];
        assert_eq!(mixed.rounds.submitted_ids().as_deref(), Some((0..ROUND_COUNT).collect::<Vec<_>>().as_slice()));
        assert_eq!(mixed.rounds.latest(), Some(ROUND_COUNT - 1));
    }

    #[test]
    fn repeated_response_registration_preserves_dependencies() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"repeated-registration");
        transcript.add("g", "verifier", ObjectCategory::Generator, Value::int(2)).unwrap();
        let message = transcript.add_message("m", Value::int(3)).unwrap();
        let challenge = transcript.record_challenge::<Sha3_256>("e", &["g", "m"], &BigInt::from(97)).unwrap();
        let response = (challenge * message).unwrap();
        transcript.add_response("z", response.clone()).unwrap();
        transcript.add_response("z_copy", response).unwrap();

        let before = transcript.inspection.lock().unwrap().clone();
        for _ in 0..2 {
            assert!(transcript.check_cross_round_interaction("z", "g").is_ok());
            assert!(transcript.check_cross_round_interaction("z_copy", "g").is_ok());
        }
        assert_eq!(*transcript.inspection.lock().unwrap(), before);
    }

    #[test]
    fn same_round_objects_do_not_require_challenge_registration() {
        let mut transcript = test_transcript(b"same-round-objects");
        transcript.add_message("left", Value::int(2)).unwrap();
        transcript.add_message("right", Value::int(3)).unwrap();

        assert!(transcript.check_cross_round_interaction("left", "right").is_ok());
    }

    #[test]
    fn invalid_challenge_batch_does_not_mutate_transcript() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"invalid-challenge-batch");
        transcript.add("g", "verifier", ObjectCategory::Generator, Value::int(2)).unwrap();
        transcript.add("m", "verifier", ObjectCategory::Message, Value::int(3)).unwrap();
        let before = transcript.transcript_bytes().to_vec();

        assert!(transcript
            .record_challenges::<Sha3_256>(&["e", "e"], &["g", "m"], &BigInt::from(97))
            .is_err());
        assert_eq!(transcript.transcript_bytes(), before);
        assert!(!transcript.elements.contains_key("e"));
        assert_eq!(transcript.round, 0);
    }

    #[test]
    fn challenge_validation_reports_input_errors() {
        use sha3::Sha3_256;

        let order = BigInt::from(97);
        let mut transcript = test_transcript(b"challenge-input-errors");
        transcript.add_generator("g", Value::int(2)).unwrap();
        transcript.add_message("m", Value::int(3)).unwrap();
        transcript.add_public_key("key", Value::int(5)).unwrap();
        let before = transcript.transcript_bytes().to_vec();

        assert!(matches!(
            transcript.record_challenge::<Sha3_256>("incomplete", &["g", "m"], &order),
            Err(TranscriptError::NotEveryProverMessagesIncluded)
        ));
        assert!(matches!(
            transcript.record_challenge::<Sha3_256>(
                "unknown",
                &["g", "m", "key", "missing"],
                &order
            ),
            Err(TranscriptError::UnknownElementInChallenge(_, _))
        ));
        assert!(matches!(
            transcript.record_challenge::<Sha3_256>(
                "duplicate",
                &["g", "m", "key", "m"],
                &order
            ),
            Err(TranscriptError::DuplicateElementsInChallenge)
        ));
        assert_eq!(transcript.transcript_bytes(), before);

        let mut without_message = test_transcript(b"without-message");
        without_message.add_generator("g", Value::int(2)).unwrap();
        assert!(matches!(
            without_message.record_challenge::<Sha3_256>("e", &["g"], &order),
            Err(TranscriptError::PlaintextNotInFirstChallenge)
        ));

        let mut without_generator = test_transcript(b"without-generator");
        without_generator.add_message("m", Value::int(3)).unwrap();
        assert!(matches!(
            without_generator.record_challenge::<Sha3_256>("e", &["m"], &order),
            Err(TranscriptError::GeneratorNotInFirstChallenge)
        ));
    }

    #[test]
    fn empty_challenge_batch_and_invalid_order_are_rejected() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"challenge-batch-boundaries");
        transcript.add("g", "verifier", ObjectCategory::Generator, Value::int(2)).unwrap();
        transcript.add("m", "verifier", ObjectCategory::Message, Value::int(3)).unwrap();

        assert!(matches!(
            transcript.record_challenges::<Sha3_256>(&[], &["g", "m"], &BigInt::from(97)),
            Err(TranscriptError::TypeError(_))
        ));
        assert!(matches!(
            transcript.record_challenges::<Sha3_256>(&["e"], &["g", "m"], &BigInt::one()),
            Err(TranscriptError::TypeError(_))
        ));
        assert!(matches!(
            transcript.record_challenges::<Sha3_256>(&["e"], &["g", "m"], &BigInt::zero()),
            Err(TranscriptError::TypeError(_))
        ));
        assert!(matches!(
            transcript.record_challenges::<Sha3_256>(&["e"], &["g", "m"], &BigInt::from(-1)),
            Err(TranscriptError::TypeError(_))
        ));
        assert_eq!(transcript.round, 0);
    }

    #[test]
    fn challenges_can_use_different_orders_in_one_transcript() {
        use sha3::Sha3_256;

        let first_order = BigInt::from(13);
        let second_order = BigInt::from(17);
        let mut transcript = test_transcript(b"different-challenge-orders");
        transcript.add_generator("g", Value::int(2)).unwrap();
        transcript.add_message("m", Value::int(3)).unwrap();

        let expected_first = expected_challenge::<Sha3_256>(
            &transcript,
            &first_order
        );
        let first = transcript
            .record_challenge::<Sha3_256>("e1", &["g", "m"], &first_order)
            .unwrap();

        let expected_second = expected_challenge::<Sha3_256>(
            &transcript,
            &second_order
        );
        let second = transcript
            .record_challenge::<Sha3_256>("e2", &["g", "m"], &second_order)
            .unwrap();

        assert_eq!(first.as_bigint(), Some(&expected_first));
        assert_eq!(second.as_bigint(), Some(&expected_second));
    }

    #[test]
    fn identical_transcripts_generate_identical_challenges() {
        use sha3::Sha3_256;

        let order = secp256k1_order();
        let mut first = test_transcript(b"deterministic-challenge");
        let mut second = test_transcript(b"deterministic-challenge");

        for transcript in [&mut first, &mut second] {
            transcript.add_generator("g", Value::int(2)).unwrap();
            transcript.add_message("m", Value::int(3)).unwrap();
        }

        let first_challenge = first
            .record_challenge::<Sha3_256>("e", &["g", "m"], &order)
            .unwrap();
        let second_challenge = second
            .record_challenge::<Sha3_256>("e", &["g", "m"], &order)
            .unwrap();

        assert_eq!(first_challenge.as_bigint(), second_challenge.as_bigint());
        assert_eq!(first.transcript_bytes(), second.transcript_bytes());
    }

    #[test]
    fn empty_protocol_label_is_allowed() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"");
        transcript.add_generator("g", Value::int(2)).unwrap();
        transcript.add_message("m", Value::int(3)).unwrap();

        assert!(transcript
            .record_challenge::<Sha3_256>(
                "e",
                &["g", "m"],
                &BigInt::from(97)
            )
            .is_ok());
    }

    #[test]
    fn challenge_labels_do_not_change_challenge_values() {
        use sha3::Sha3_256;

        let order = secp256k1_order();
        let mut first = test_transcript(b"challenge-labels");
        let mut second = test_transcript(b"challenge-labels");

        for transcript in [&mut first, &mut second] {
            transcript.add_generator("g", Value::int(2)).unwrap();
            transcript.add_message("m", Value::int(3)).unwrap();
        }

        let first_challenge = first
            .record_challenge::<Sha3_256>("e1", &["g", "m"], &order)
            .unwrap();
        let second_challenge = second
            .record_challenge::<Sha3_256>("e2", &["g", "m"], &order)
            .unwrap();

        assert_eq!(first_challenge.as_bigint(), second_challenge.as_bigint());
        assert_eq!(first.transcript_bytes(), second.transcript_bytes());
    }

    #[test]
    fn element_labels_do_not_change_challenge_values() {
        use sha3::Sha3_256;

        let order = secp256k1_order();
        let mut first = test_transcript(b"same-protocol");
        let mut second = test_transcript(b"same-protocol");

        first.add_generator("g", Value::int(2)).unwrap();
        first.add_message("m", Value::int(3)).unwrap();
        second.add_generator("generator", Value::int(2)).unwrap();
        second.add_message("message", Value::int(3)).unwrap();

        let first_challenge = first
            .record_challenge::<Sha3_256>("e", &["g", "m"], &order)
            .unwrap();
        let second_challenge = second
            .record_challenge::<Sha3_256>(
                "challenge",
                &["generator", "message"],
                &order
            )
            .unwrap();

        assert_eq!(first_challenge.as_bigint(), second_challenge.as_bigint());
        assert_eq!(first.transcript_bytes(), second.transcript_bytes());
    }

    #[test]
    fn private_constants_do_not_change_challenge_values() {
        use sha3::Sha3_256;

        let order = secp256k1_order();
        let mut prover = test_transcript(b"same-protocol");
        let mut verifier = test_transcript(b"same-protocol");

        prover.add_constant("secret", Value::int(11)).unwrap();
        for transcript in [&mut prover, &mut verifier] {
            transcript.add_generator("g", Value::int(2)).unwrap();
            transcript.add_message("m", Value::int(3)).unwrap();
        }

        let prover_challenge = prover
            .record_challenge::<Sha3_256>("e", &["g", "m"], &order)
            .unwrap();
        let verifier_challenge = verifier
            .record_challenge::<Sha3_256>("e", &["g", "m"], &order)
            .unwrap();

        assert_eq!(prover_challenge.as_bigint(), verifier_challenge.as_bigint());
        assert_eq!(prover.transcript_bytes(), verifier.transcript_bytes());
    }

    #[test]
    fn protocol_labels_separate_challenge_values() {
        use sha3::Sha3_256;

        let order = secp256k1_order();
        let mut first = test_transcript(b"protocol/v1/group");
        let mut second = test_transcript(b"protocol/v2/group");

        for transcript in [&mut first, &mut second] {
            transcript.add_generator("g", Value::int(2)).unwrap();
            transcript.add_message("m", Value::int(3)).unwrap();
        }

        let first_challenge = first
            .record_challenge::<Sha3_256>("e", &["g", "m"], &order)
            .unwrap();
        let second_challenge = second
            .record_challenge::<Sha3_256>("e", &["g", "m"], &order)
            .unwrap();

        assert_ne!(first_challenge.as_bigint(), second_challenge.as_bigint());
        assert_ne!(first.transcript_bytes(), second.transcript_bytes());
    }

    #[test]
    fn later_multiplication_does_not_change_an_earlier_origin() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"future-challenge");
        transcript.add("g", "verifier", ObjectCategory::Generator, Value::int(2)).unwrap();
        let message = transcript.add_message("m", Value::int(3)).unwrap();
        let challenge = transcript.record_challenge::<Sha3_256>("e", &["g", "m"], &BigInt::from(97)).unwrap();
        transcript.add_response("unprotected", message.clone()).unwrap();
        let response = (challenge * message).unwrap();
        transcript.add_response("protected", response).unwrap();
        transcript.add_message("later", Value::int(11)).unwrap();

        assert!(matches!(
            transcript.check_cross_round_interaction("unprotected", "later"),
            Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))
        ));
        assert!(transcript.check_cross_round_interaction("protected", "m").is_ok());
    }

    #[test]
    fn cross_round_check_rejects_unknown_target() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"unknown-target");
        transcript.add("g", "verifier", ObjectCategory::Generator, Value::int(2)).unwrap();
        transcript.add("m", "verifier", ObjectCategory::Message, Value::int(3)).unwrap();
        transcript.record_challenge::<Sha3_256>("e", &["g", "m"], &BigInt::from(97)).unwrap();

        assert!(matches!(
            transcript.check_cross_round_interaction("missing", "e"),
            Err(TranscriptError::UnknownElement(label)) if label == "missing"
        ));
    }

    #[test]
    fn test_origin_identity() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"origin-identity");
        transcript.add_generator("g", Value::int(2)).unwrap();
        let first = transcript.add_message("first", Value::int(5)).unwrap();
        let count = transcript.inspection.lock().unwrap().len();
        let copy = first.clone();
        assert_eq!(copy.origin_id, first.origin_id);
        assert!(Weak::ptr_eq(&copy.inspection, &first.inspection));
        assert_eq!(transcript.inspection.lock().unwrap().len(), count);

        transcript.record_challenge::<Sha3_256>("e", &["g", "first"], &BigInt::from(97)).unwrap();
        let second = transcript.add_message("second", Value::int(5)).unwrap();
        assert_eq!(first.value(), second.value());
        assert_ne!(first.origin_id, second.origin_id);
        assert_eq!(transcript.elements["first"].round, 0);
        assert_eq!(transcript.elements["second"].round, 1);
        let origins = transcript.inspection.lock().unwrap();
        assert_eq!(origins[first.origin_id.unwrap()].operation, OriginOperation::Registered {
            element_index: transcript.elements["first"].index,
            source: None
        });
        assert_eq!(origins[second.origin_id.unwrap()].operation, OriginOperation::Registered {
            element_index: transcript.elements["second"].index,
            source: None
        });
    }

    #[test]
    fn test_arithmetic_origins() {
        let mut transcript = test_transcript(b"arithmetic-origins");
        let left = transcript.add_message("left", Value::int(5)).unwrap();
        let right = transcript.add_message("right", Value::int(3)).unwrap();
        let before = transcript.transcript_bytes().to_vec();
        let index = transcript.index;
        let round = transcript.round;
        let product = (&left * &right).unwrap();
        let difference = (&left - &product).unwrap();
        let sum = (&difference + &right).unwrap();

        let origins = transcript.inspection.lock().unwrap();
        assert_eq!(origins.len(), 5);
        assert_eq!(origins[product.origin_id.unwrap()].operation, OriginOperation::Mul(
            left.origin_id.unwrap(), right.origin_id.unwrap()
        ));
        assert_eq!(origins[difference.origin_id.unwrap()].operation, OriginOperation::Sub(
            left.origin_id.unwrap(), product.origin_id.unwrap()
        ));
        assert_eq!(origins[sum.origin_id.unwrap()].operation, OriginOperation::Add(
            difference.origin_id.unwrap(), right.origin_id.unwrap()
        ));
        assert_eq!(sum.as_bigint(), Some(&BigInt::from(-7)));
        assert_eq!(transcript.transcript_bytes(), before);
        assert_eq!(transcript.index, index);
        assert_eq!(transcript.round, round);
        assert_eq!(transcript.elements.len(), 2);
    }

    #[test]
    fn test_owned_operation_origins() {
        let mut transcript = test_transcript(b"owned-origins");
        let left = transcript.add_constant("left", Value::int(5)).unwrap();
        let right = transcript.add_constant("right", Value::int(3)).unwrap();
        let results = [
            (&left * &right).unwrap(),
            (left.clone() * &right).unwrap(),
            (&left * right.clone()).unwrap(),
            (left.clone() * right.clone()).unwrap()
        ];
        let origins = transcript.inspection.lock().unwrap();
        let mut ids = HashSet::new();
        for result in results {
            assert_eq!(result.as_bigint(), Some(&BigInt::from(15)));
            assert!(ids.insert(result.origin_id));
            assert_eq!(origins[result.origin_id.unwrap()].operation, OriginOperation::Mul(
                left.origin_id.unwrap(), right.origin_id.unwrap()
            ));
        }
    }

    #[test]
    fn test_response_origin() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"response-origin");
        transcript.add_generator("g", Value::int(2)).unwrap();
        let message = transcript.add_message("m", Value::int(3)).unwrap();
        let challenge = transcript.record_challenge::<Sha3_256>(
            "e", &["g", "m"], &BigInt::from(97)
        ).unwrap();
        let result = (challenge * message).unwrap();
        let original = result.clone();
        let first = transcript.add_response("first", result).unwrap();
        let first_copy = first.clone();
        transcript.record_challenge::<Sha3_256>(
            "e2", &["g", "m", "first"], &BigInt::from(97)
        ).unwrap();
        let second = transcript.add_response("second", first_copy).unwrap();

        assert_ne!(first.origin_id, original.origin_id);
        assert_ne!(second.origin_id, first.origin_id);
        assert_eq!(transcript.elements["first"].round, 1);
        assert_eq!(transcript.elements["second"].round, 2);
        let origins = transcript.inspection.lock().unwrap();
        assert!(matches!(origins[original.origin_id.unwrap()].operation, OriginOperation::Mul(_, _)));
        assert_eq!(origins[first.origin_id.unwrap()].operation, OriginOperation::Registered {
            element_index: transcript.elements["first"].index,
            source: original.origin_id
        });
        assert_eq!(origins[second.origin_id.unwrap()].operation, OriginOperation::Registered {
            element_index: transcript.elements["second"].index,
            source: first.origin_id
        });
    }

    #[test]
    fn test_auxiliary_origins() {
        let mut transcript = test_transcript(b"auxiliary-origins");
        let list = transcript.add_constant("list", vec![Value::int(5)]).unwrap();
        let modulus = transcript.add_constant("modulus", Value::int(3)).unwrap();
        let item = list.get(0).unwrap();
        let reduced = item.modulo(&modulus).unwrap();
        let power = item.modpow(&BigInt::from(2), &BigInt::from(7)).unwrap();
        let combined = (&power + &reduced).unwrap();

        assert_eq!(reduced.as_bigint(), Some(&BigInt::from(2)));
        assert_eq!(power.as_bigint(), Some(&BigInt::from(4)));
        let origins = transcript.inspection.lock().unwrap();
        assert_eq!(origins[item.origin_id.unwrap()].operation, OriginOperation::ListElement {
            list: list.origin_id.unwrap(), index: 0
        });
        assert_eq!(origins[reduced.origin_id.unwrap()].operation, OriginOperation::Modulo(
            item.origin_id.unwrap(), modulus.origin_id.unwrap()
        ));
        assert_eq!(origins[power.origin_id.unwrap()].operation, OriginOperation::ModPowUntrackedParameters(
            item.origin_id.unwrap()
        ));
        assert_eq!(origins[combined.origin_id.unwrap()].operation, OriginOperation::Add(
            power.origin_id.unwrap(), reduced.origin_id.unwrap()
        ));
    }

    #[test]
    fn test_origin_errors() {
        let mut transcript = test_transcript(b"origin-errors");
        let scalar = transcript.add_constant("scalar", Value::int(3)).unwrap();
        let zero = transcript.add_constant("zero", Value::int(0)).unwrap();
        let point = transcript.add_constant("point", ProjectivePoint::GENERATOR).unwrap();
        let list = transcript.add_constant("list", vec![Value::int(5)]).unwrap();
        let mut foreign = test_transcript(b"foreign-origin");
        let other = foreign.add_constant("scalar", Value::int(3)).unwrap();
        let before = transcript.inspection.lock().unwrap().clone();
        let bytes = transcript.transcript_bytes().to_vec();

        assert!(matches!(&scalar + &point, Err(TranscriptError::TypeError(_))));
        assert!(matches!(&scalar * &other, Err(TranscriptError::DifferentTranscripts)));
        assert!(list.get(1).is_err());
        assert!(scalar.get(0).is_err());
        assert!(scalar.modulo(&zero).is_err());
        assert!(scalar.modpow(&BigInt::from(2), &BigInt::zero()).is_err());
        assert!(zero.modpow(&BigInt::from(-1), &BigInt::from(7)).is_err());
        assert!(transcript.add_response("", scalar.clone()).is_err());
        let mut invalid = scalar.clone();
        invalid.origin_id = None;
        assert!(transcript.add_response("response", invalid).is_err());
        assert!(transcript.add_response("scalar", scalar.clone()).is_err());
        assert!(transcript.add_response("response", other).is_err());
        assert_eq!(*transcript.inspection.lock().unwrap(), before);
        assert_eq!(transcript.transcript_bytes(), bytes);
        assert_eq!(transcript.index, 4);
    }

    #[test]
    fn test_cross_round_arithmetic_atomicity() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"arithmetic-atomicity");
        transcript.add_generator("g", Value::int(2)).unwrap();
        let earlier = transcript.add_message("earlier", Value::int(3)).unwrap();
        let challenge = transcript.record_challenge::<Sha3_256>(
            "e", &["g", "earlier"], &BigInt::from(97)
        ).unwrap();
        let later = transcript.add_message("later", Value::int(5)).unwrap();
        let origins = transcript.inspection.lock().unwrap().clone();
        let bytes = transcript.transcript_bytes().to_vec();
        let index = transcript.index;
        let round = transcript.round;
        let elements = transcript.elements.len();

        for result in [
            &earlier + &later,
            &later - &earlier,
            &earlier * &later,
            earlier.modulo(&later),
            later.modulo(&earlier)
        ] {
            assert!(matches!(result, Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))));
            assert_eq!(*transcript.inspection.lock().unwrap(), origins);
            assert_eq!(transcript.transcript_bytes(), bytes);
            assert_eq!(transcript.index, index);
            assert_eq!(transcript.round, round);
            assert_eq!(transcript.elements.len(), elements);
        }

        let product = (challenge * earlier).unwrap();
        assert_eq!(product.origin_id, Some(origins.len()));
        assert_eq!(transcript.inspection.lock().unwrap().len(), origins.len() + 1);
        assert!(matches!(&product + &later, Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))));
        let next = transcript.record_challenge::<Sha3_256>(
            "next", &["g", "earlier", "later"], &BigInt::from(97)
        ).unwrap();
        assert!(((next * product).unwrap() + later).is_ok());
    }

    #[test]
    fn test_origin_rounds() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"origin-rounds");
        let generator = transcript.add_generator("g", Value::int(2)).unwrap();
        let message = transcript.add_message("m", Value::int(3)).unwrap();
        let constant = transcript.add_constant("factor", Value::int(2)).unwrap();
        let challenge = transcript.record_challenge::<Sha3_256>(
            "e", &["g", "m"], &BigInt::from(97)
        ).unwrap();
        let sum = (&message + &message).unwrap();
        let sum = (sum + &message).unwrap();
        let product = (&challenge * &sum).unwrap();
        transcript.record_challenge::<Sha3_256>(
            "next", &["g", "m"], &BigInt::from(97)
        ).unwrap();
        let alias = transcript.add_response("alias", product.clone()).unwrap();
        let challenge_alias = transcript.add_response("challenge_alias", challenge.clone()).unwrap();

        let origins = transcript.inspection.lock().unwrap();
        let origin = |value: &TaggedValue| &origins[value.origin_id.unwrap()];
        for value in [&constant, &generator] {
            assert!(origin(value).rounds.submitted().is_none());
            assert!(origin(value).rounds.latest().is_none());
        }
        for value in [&message, &sum] {
            assert_eq!(origin(value).rounds.submitted_ids().as_deref(), Some([0].as_slice()));
            assert!(origin(value).rounds.latest().is_none());
        }
        for value in [&challenge, &challenge_alias] {
            assert!(origin(value).rounds.submitted().is_none());
            assert_eq!(origin(value).rounds.latest(), Some(0));
        }
        for value in [&product, &alias] {
            assert_eq!(origin(value).rounds.submitted_ids().as_deref(), Some([0].as_slice()));
            assert_eq!(origin(value).rounds.latest(), Some(0));
        }
        assert_eq!(transcript.elements["alias"].round, 2);
        assert_eq!(transcript.elements["challenge_alias"].round, 2);
    }

    #[test]
    fn test_received_response_origin() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"received-response-origin");
        transcript.add_generator("g", Value::int(2)).unwrap();
        let message = transcript.add_message("m", Value::int(3)).unwrap();
        let challenges = transcript.record_challenges::<Sha3_256>(
            &["x", "y"], &["g", "m"], &BigInt::from(97)
        ).unwrap();
        let response = transcript.add_received_response("response", Value::int(11)).unwrap();
        let alias = transcript.add_response("alias", response.clone()).unwrap();
        for challenge in &challenges {
            let covered = (challenge * &message).unwrap();
            assert!((&response - covered).is_ok());
        }
        let origins = transcript.inspection.lock().unwrap();
        for value in [&response, &alias] {
            let origin = &origins[value.origin_id.unwrap()];
            assert_eq!(origin.rounds.submitted_ids().as_deref(), Some([1].as_slice()));
            assert_eq!(origin.rounds.required(), 0);
            assert_eq!(origin.rounds.latest(), None);
        }
    }

    #[test]
    fn test_compound_origin() {
        use sha3::Sha3_256;

        for mode in [InspectionMode::Full, InspectionMode::Disabled] {
            let mut transcript = TranscriptInspector::with_mode(b"compound-origin", mode);
            transcript.add_generator("g", Value::int(2)).unwrap();
            let a = transcript.add_message("a", Value::int(3)).unwrap();
            transcript.record_challenge::<Sha3_256>("e0", &["g", "a"], &BigInt::from(97)).unwrap();
            let b = transcript.add_message("b", Value::int(5)).unwrap();
            transcript.record_challenge::<Sha3_256>("e1", &["g", "a", "b"], &BigInt::from(97)).unwrap();
            let c = transcript.add_message("c", Value::int(11)).unwrap();
            let challenge = transcript.record_challenge::<Sha3_256>(
                "e2", &["g", "a", "b", "c"], &BigInt::from(97)
            ).unwrap();
            let factor = (&challenge * &c).unwrap();
            let before = transcript.inspection.lock().unwrap().clone();
            let bytes = transcript.transcript_bytes().to_vec();
            let metadata = (transcript.index, transcript.round, transcript.elements.len());
            let challenges = transcript.challenges.clone();

            let sum = factor.mul_sum(&a, &b).unwrap();
            let origins = transcript.inspection.lock().unwrap();
            assert!(origins.iter().take(before.len()).eq(before.iter()));
            match mode {
                InspectionMode::Full => {
                    assert_eq!(origins.len(), before.len() + 1);
                    assert_eq!(sum.origin_id, Some(before.len()));
                    assert_eq!(origins[before.len()].operation, OriginOperation::MulSum(
                        factor.origin_id.unwrap(), a.origin_id.unwrap(), b.origin_id.unwrap()
                    ));
                    let origin = &origins[before.len()];
                    assert_eq!(origin.rounds.submitted_ids().as_deref(), Some([0, 1, 2].as_slice()));
                    assert_eq!(origin.rounds.latest(), Some(2));
                    assert_eq!(origin.rounds.required(), 2);
                }
                InspectionMode::Disabled => {
                    assert!(origins.is_empty());
                    assert!(sum.origin_id.is_none());
                }
            }
            assert_eq!(transcript.transcript_bytes(), bytes);
            assert_eq!((transcript.index, transcript.round, transcript.elements.len()), metadata);
            assert_eq!(transcript.challenges, challenges);
        }
    }

    #[test]
    fn test_compound_atomicity() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"compound-atomicity");
        transcript.add_generator("g", Value::int(2)).unwrap();
        let a = transcript.add_message("a", Value::int(3)).unwrap();
        let challenge = transcript.record_challenge::<Sha3_256>(
            "e0", &["g", "a"], &BigInt::from(97)
        ).unwrap();
        let b = transcript.add_message("b", Value::int(5)).unwrap();
        let integer = transcript.add_constant("integer", Value::int(7)).unwrap();
        let point = transcript.add_constant("point", ProjectivePoint::GENERATOR).unwrap();
        let before = transcript.inspection.lock().unwrap().clone();
        let bytes = transcript.transcript_bytes().to_vec();
        let metadata = (transcript.index, transcript.round, transcript.elements.len());
        let challenges = transcript.challenges.clone();

        assert!(matches!(challenge.mul_sum(&a, &b),
            Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))));
        // failures in either numerical step must not leave an intermediate journal entry
        for result in [
            integer.mul_sum(&integer, &point),
            point.mul_sum(&point, &point)
        ] {
            assert!(matches!(result, Err(TranscriptError::TypeError(_))));
        }
        assert_eq!(*transcript.inspection.lock().unwrap(), before);
        assert_eq!(transcript.transcript_bytes(), bytes);
        assert_eq!((transcript.index, transcript.round, transcript.elements.len()), metadata);
        assert_eq!(transcript.challenges, challenges);

        let result = integer.mul_sum(&integer, &integer).unwrap();
        assert_eq!(result.origin_id, Some(before.len()));
        assert_eq!(transcript.inspection.lock().unwrap().len(), before.len() + 1);
    }

    #[test]
    fn test_origin_append() {
        let mut transcript = test_transcript(b"origin-append");
        let message = transcript.add_message("m", Value::int(7)).unwrap();
        let input = message.origin_id.unwrap();
        while transcript.inspection.lock().unwrap().len() < JOURNAL_CHUNK_SIZE {
            transcript.track_constant(0u32).unwrap();
        }
        let result = message.map_with_inspector(&transcript, |value| {
            // force the source into a completed chunk before the operation is recorded
            let nested = transcript.track_constant(1u32).unwrap();
            assert_eq!(nested.origin_id, Some(JOURNAL_CHUNK_SIZE));
            value.clone()
        }).unwrap();
        let journal = transcript.inspection.lock().unwrap();
        assert_eq!(journal.len(), JOURNAL_CHUNK_SIZE + 2);
        assert_eq!(result.origin_id, Some(JOURNAL_CHUNK_SIZE + 1));
        assert_eq!(result.value(), message.value());
        let origin = &journal[result.origin_id.unwrap()];
        assert_eq!(origin.operation, OriginOperation::NativeUnary(input));
        assert_eq!(origin.rounds, journal[input].rounds);
    }

    #[test]
    fn test_origin_validation_order() {
        let transcript = test_transcript(b"origin-validation-order");
        let value = transcript.track_constant(7u32).unwrap();
        let input = value.origin_id.unwrap();
        let before = transcript.inspection.lock().unwrap().clone();
        for operation in [
            OriginOperation::Add(input, usize::MAX),
            OriginOperation::NativeUnary(usize::MAX),
            OriginOperation::MulSum(input, input, usize::MAX),
            OriginOperation::Collection(Arc::from([input, usize::MAX])),
            OriginOperation::Registered { element_index: 0, source: Some(input) },
            OriginOperation::CommittedValue { commitment: input, source: None }
        ] {
            let result = value.record_origin_with_inspector::<_, ()>(&transcript, operation, || {
                panic!("validation must precede the callback")
            });
            assert_eq!(result.unwrap_err(), TranscriptError::InspectionUnavailable);
        }
        // a failed evaluation must not reserve a slot or append a prepared summary
        let failed = value.record_origin_with_inspector::<_, ()>(
            &transcript, OriginOperation::Add(input, input), || Err(TranscriptError::TypeError("failed calculation".to_string()))
        );
        assert_eq!(failed.unwrap_err(), TranscriptError::TypeError("failed calculation".to_string()));
        assert_eq!(*transcript.inspection.lock().unwrap(), before);
    }

    #[test]
    fn test_round_sets() {
        let rounds = |bits: usize| (0..4).filter(|round| bits & (1 << round) != 0).collect::<HashSet<_>>();
        let compact = |mask: usize, challenges: usize| RoundSummary::Compact {
            mask: mask as u64,
            required: rounds(mask).into_iter().max().unwrap_or(0) as u8,
            latest: rounds(challenges).into_iter().max().map(|value| value as u8),
        };
        // exercise synthetic summaries, including equal maxima but different submitted sets
        for left_bits in 0..16 {
            for right_bits in 0..16 {
                for challenge_bits in 0..16 {
                    let submitted_left = rounds(left_bits);
                    let submitted_right = rounds(right_bits);
                    let challenges = rounds(challenge_bits);
                    let submitted: HashSet<_> = submitted_left.union(&submitted_right).copied().collect();
                    let accepted = submitted_left.is_empty() || submitted_right.is_empty()
                        || submitted_left == submitted_right
                        || challenges.iter().any(|challenge| submitted.iter().all(|round| round <= challenge));
                    let origins = OriginJournal::from_iter([
                        ValueOrigin {
                            operation: OriginOperation::TestInput,
                            rounds: compact(left_bits, challenge_bits & 0b0101),
                        },
                        ValueOrigin {
                            operation: OriginOperation::TestInput,
                            rounds: compact(right_bits, challenge_bits & 0b1010),
                        }
                    ]);
                    for operation in [OriginOperation::Add(0, 1), OriginOperation::Sub(0, 1),
                        OriginOperation::Mul(0, 1), OriginOperation::Modulo(0, 1)] {
                        match ValueOrigin::from_operation(operation, &origins) {
                            Ok(origin) => {
                                assert!(accepted);
                                assert_eq!(origin.rounds, compact(left_bits | right_bits, challenge_bits));
                                assert_eq!(origin.rounds.latest(), challenges.iter().copied().max());
                            }
                            Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _)) => assert!(!accepted),
                            Err(error) => panic!("unexpected error: {error}")
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn test_submitted_rounds_union() {
        let values = [0, 2, 63, usize::MAX];
        let rounds = |bits: usize| {
            let values: Vec<_> = values.iter().enumerate()
                .filter_map(|(index, round)| (bits & (1 << index) != 0).then_some(*round)).collect();
            values.last().copied().map(|max| SubmittedRounds::new(values, max))
        };
        for left_bits in 0..16 {
            for right_bits in 0..16 {
                let left = rounds(left_bits);
                let right = rounds(right_bits);
                let expected = rounds(left_bits | right_bits);
                for (first, second) in [(&left, &right), (&right, &left)] {
                    let left = RoundSummary::Extended { submitted: first.clone(), latest: None };
                    let right = RoundSummary::Extended { submitted: second.clone(), latest: None };
                    let merged = left.merge(&right).submitted();
                    assert_eq!(merged, expected);
                    if let Some(merged) = merged {
                        let reusable = [first, second].into_iter().flatten()
                            .filter(|source| source.as_ref() == merged.as_ref()).collect::<Vec<_>>();
                        if !reusable.is_empty() {
                            assert!(reusable.iter().any(|source| Arc::ptr_eq(source, &merged)));
                        }
                        assert!(merged.rounds.windows(2).all(|pair| pair[0] < pair[1]));
                    }
                }
                assert_eq!(left, rounds(left_bits));
                assert_eq!(right, rounds(right_bits));
            }
        }
    }

    #[test]
    fn test_round_boundaries() {
        let origin = |rounds: &[usize], required| ValueOrigin {
            operation: OriginOperation::TestInput,
            rounds: RoundSummary::Extended { submitted: Some(SubmittedRounds::new(rounds, required)), latest: None },
        };
        let response = origin(&[2], 1);
        let commitment = origin(&[2], 2);
        let earlier = origin(&[0, 2], 1);
        let other = origin(&[0], 0);
        assert!(!OriginJournal::suspicious_interaction(&response, &commitment, None));
        for weaker in [&response, &earlier] {
            for (left, right) in [(weaker, &commitment), (&commitment, weaker)] {
                let merged = ValueOrigin {
                    operation: OriginOperation::TestInput,
                    rounds: left.rounds.merge(&right.rounds),
                };
                assert_eq!(merged.rounds.submitted_ids(), weaker.rounds.submitted_ids());
                assert_eq!(merged.rounds.required(), 2);
                assert!(OriginJournal::suspicious_interaction(&merged, &other, Some(1)));
                assert!(!OriginJournal::suspicious_interaction(&merged, &other, Some(2)));
                assert_eq!(weaker.rounds.required(), 1);
                if weaker.rounds.submitted_ids() == commitment.rounds.submitted_ids() {
                    assert!(Arc::ptr_eq(
                        &merged.rounds.submitted().unwrap(), &commitment.rounds.submitted().unwrap()
                    ));
                }
            }
        }
    }

    #[test]
    fn test_sparse_round_interaction() {
        let left = ValueOrigin {
            operation: OriginOperation::TestInput,
            rounds: RoundSummary::Extended {
                submitted: Some(SubmittedRounds::new([0, usize::MAX], usize::MAX)), latest: Some(usize::MAX - 1)
            },
        };
        let mut right = ValueOrigin {
            operation: OriginOperation::TestInput,
            rounds: RoundSummary::Extended {
                submitted: Some(SubmittedRounds::new([2, usize::MAX], usize::MAX)), latest: None
            },
        };
        assert!(matches!(OriginJournal::default().check_interaction(&left, &right, 0, 1),
            Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))));
        right.rounds = right.rounds.merge(&RoundSummary::registered(ObjectCategory::Challenge, usize::MAX));
        assert!(OriginJournal::default().check_interaction(&left, &right, 0, 1).is_ok());
        assert!(OriginJournal::default().check_interaction(&right, &left, 1, 0).is_ok());
    }

    #[test]
    fn test_shared_origin_storage() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"shared-origin-storage");
        let generator = transcript.add_generator("g", Value::int(2)).unwrap();
        let list = transcript.add_message("m", vec![Value::int(5)]).unwrap();
        let modulus = transcript.add_constant("modulus", Value::int(3)).unwrap();
        let challenge = transcript.record_challenge::<Sha3_256>("e", &["g", "m"], &BigInt::from(97)).unwrap();
        let item = list.get(0).unwrap();
        let product = (&challenge * &item).unwrap();
        let reduced = product.modulo(&modulus).unwrap();
        let power = product.modpow(&BigInt::from(2), &BigInt::from(7)).unwrap();
        let alias = transcript.add_response("response", product.clone()).unwrap();
        let neutral = (&generator + &modulus).unwrap();
        let origins = transcript.inspection.lock().unwrap();
        let input_rounds = &origins[list.origin_id.unwrap()].rounds;
        for value in [&item, &product, &reduced, &power, &alias] {
            let origin = &origins[value.origin_id.unwrap()];
            assert!(matches!(origin.rounds, RoundSummary::Compact { mask: 1, .. }));
            assert_eq!(input_rounds.submitted(), origin.rounds.submitted());
        }
        for value in [&generator, &modulus, &challenge, &neutral] {
            assert!(origins[value.origin_id.unwrap()].rounds.submitted().is_none());
        }
        assert_eq!(origins[alias.origin_id.unwrap()].rounds.latest(), Some(0));
        assert_eq!(origins[list.origin_id.unwrap()].rounds.latest(), None);
    }

    #[test]
    fn test_round_summary_transitions() {
        let message = |round| RoundSummary::registered(ObjectCategory::Message, round);
        let challenge = |round| RoundSummary::registered(ObjectCategory::Challenge, round);
        let small = message(0).merge(&message(63));
        assert!(matches!(small, RoundSummary::Compact { mask, .. } if mask == (1u64 << 63) | 1));
        for high in [64, 255, 256, usize::MAX] {
            let large = message(high);
            assert!(message(63).different_inputs(&large));
            assert!(large.different_inputs(&message(63)));
            for combined in [small.merge(&large), large.merge(&small)] {
                let set = combined.submitted().unwrap();
                assert_eq!(&*set.rounds, &[0, 63, high]);
                assert_eq!(combined.required(), high);
                assert_eq!(combined.latest(), None);
                let bound = combined.merge(&challenge(high));
                assert_eq!(bound.latest(), Some(high));
                assert!(Arc::ptr_eq(&set, &bound.submitted().unwrap()));
                assert!(large.different_inputs(&small) && small.different_inputs(&large));
                assert!(!bound.different_inputs(&combined));
            }
        }
        for round in [0, 63, 64, 255, 256, usize::MAX] {
            let response = RoundSummary::registered(ObjectCategory::Response, round);
            assert_eq!(response.required(), round.saturating_sub(1));
            assert_eq!(response.merge(&message(round)).required(), round);
            assert_eq!(message(round).merge(&response).required(), round);
            assert_eq!(challenge(round).latest(), Some(round));
            assert_eq!(challenge(round).submitted(), None);
            assert!(!response.different_inputs(&message(round)));
        }
        let extended = small.merge(&challenge(usize::MAX));
        assert!(!extended.different_inputs(&small));
        assert!(!small.different_inputs(&extended));
        assert!(extended.different_inputs(&message(0)));
        assert_eq!(extended.latest(), Some(usize::MAX));
    }

    #[test]
    fn test_origin_layout() {
        type PreviousOrigin = (OriginOperation, Option<Arc<[usize]>>, Option<usize>, usize);
        type TwoSetOrigin = (OriginOperation, HashSet<usize>, HashSet<usize>, Option<String>);
        assert!(std::mem::size_of::<ValueOrigin>() < std::mem::size_of::<TwoSetOrigin>());
        assert!(std::mem::size_of::<ValueOrigin>() < std::mem::size_of::<PreviousOrigin>());
        println!("value_origin_bytes={}", std::mem::size_of::<ValueOrigin>());
    }

    #[test]
    fn test_failed_response_preserves_computation() {
        let mut transcript = test_transcript(b"failed-response-origin");
        let scalar = transcript.add_constant("scalar", Value::int(3)).unwrap();
        let result = (&scalar * &scalar).unwrap();
        let before = transcript.inspection.lock().unwrap().clone();
        assert!(transcript.add_response("", result.clone()).is_err());
        assert_eq!(*transcript.inspection.lock().unwrap(), before);
        let registered = transcript.add_response("valid", result.clone()).unwrap();
        let origins = transcript.inspection.lock().unwrap();
        assert_eq!(origins.len(), before.len() + 1);
        assert_eq!(origins[registered.origin_id.unwrap()].operation, OriginOperation::Registered {
            element_index: transcript.elements["valid"].index,
            source: result.origin_id
        });
    }

    #[test]
    fn test_disabled_origins() {
        use sha3::Sha3_256;

        let mut transcript = TranscriptInspector::with_mode(b"disabled-origins", InspectionMode::Disabled);
        let list = transcript.add_constant("list", vec![Value::int(5)]).unwrap();
        let scalar = transcript.add_constant("scalar", Value::int(3)).unwrap();
        let item = list.get(0).unwrap();
        let product = (&item * &scalar).unwrap();
        let sum = (product + &scalar).unwrap();
        let difference = (sum - &item).unwrap();
        let reduced = difference.modulo(&scalar).unwrap();
        let power = reduced.modpow(&BigInt::from(2), &BigInt::from(7)).unwrap();
        let response = transcript.add_response("response", power).unwrap();
        let challenge = transcript.record_challenge::<Sha3_256>("e", &[], &BigInt::from(97)).unwrap();

        for value in [&list, &scalar, &item, &reduced, &response, &challenge] {
            assert_eq!(value.origin_id, None);
            assert!(value.inspection.upgrade().is_none());
        }
        assert!(transcript.inspection.lock().unwrap().is_empty());
    }

    #[test]
    fn test_cross_round_check_reads_origins() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"checked-origin");
        transcript.add_generator("g", Value::int(2)).unwrap();
        let message = transcript.add_message("m", Value::int(3)).unwrap();
        let challenge = transcript.record_challenge::<Sha3_256>(
            "e", &["g", "m"], &BigInt::from(97)
        ).unwrap();
        let result = (challenge * message).unwrap();
        transcript.add_response("r", result).unwrap();
        let before = transcript.inspection.lock().unwrap().clone();
        let bytes = transcript.transcript_bytes().to_vec();
        assert!(transcript.check_cross_round_interaction("r", "m").is_ok());
        assert!(transcript.check_cross_round_interaction("m", "r").is_ok());
        assert_eq!(*transcript.inspection.lock().unwrap(), before);
        assert_eq!(transcript.transcript_bytes(), bytes);
    }

    #[test]
    fn test_cross_round_poisoned_inspection() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"poisoned-cross-round");
        transcript.add_generator("g", Value::int(2)).unwrap();
        let message = transcript.add_message("m", Value::int(3)).unwrap();
        let challenge = transcript.record_challenge::<Sha3_256>(
            "e", &["g", "m"], &BigInt::from(97)
        ).unwrap();
        transcript.add_response("r", (challenge * message).unwrap()).unwrap();
        let before = transcript.inspection.lock().unwrap().clone();
        let bytes = transcript.transcript_bytes().to_vec();
        let inspection = Arc::clone(&transcript.inspection);
        assert!(std::panic::catch_unwind(|| {
            let _guard = inspection.lock().unwrap();
            panic!("test poisoned cross-round state");
        }).is_err());

        assert!(matches!(
            transcript.check_cross_round_interaction("r", "m"),
            Err(TranscriptError::InspectionStatePoisoned)
        ));
        assert_eq!(*transcript.inspection.lock().unwrap_err().into_inner(), before);
        assert_eq!(transcript.transcript_bytes(), bytes);
    }

    #[test]
    fn test_challenge_origins() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"challenge-origins");
        transcript.add_generator("g", Value::int(2)).unwrap();
        transcript.add_message("m", Value::int(3)).unwrap();
        let before = transcript.inspection.lock().unwrap().clone();
        assert!(transcript.record_challenges::<Sha3_256>(
            &["e", "e"], &["g", "m"], &BigInt::from(97)
        ).is_err());
        assert_eq!(*transcript.inspection.lock().unwrap(), before);
        let values = transcript.record_challenges::<Sha3_256>(
            &["e1", "e2"], &["g", "m"], &BigInt::from(97)
        ).unwrap();
        assert_ne!(values[0].origin_id, values[1].origin_id);
        let origins = transcript.inspection.lock().unwrap();
        assert_eq!(origins.len(), before.len() + 2);
        for (value, label) in values.iter().zip(["e1", "e2"]) {
            assert_eq!(transcript.elements[label].round, 0);
            assert!(origins[value.origin_id.unwrap()].rounds.submitted().is_none());
            assert_eq!(origins[value.origin_id.unwrap()].rounds.latest(), Some(0));
            assert_eq!(origins[value.origin_id.unwrap()].operation, OriginOperation::Registered {
                element_index: transcript.elements[label].index,
                source: None
            });
        }
        assert_eq!(transcript.round, 1);
    }

    #[test]
    fn test_poisoned_inspection() {
        use sha3::Sha3_256;

        let mut transcript = test_transcript(b"poisoned-inspection");
        transcript.add_generator("g", Value::int(2)).unwrap();
        let message = transcript.add_message("m", Value::int(3)).unwrap();
        let before = transcript.inspection.lock().unwrap().clone();
        let bytes = transcript.transcript_bytes().to_vec();
        let inspection = Arc::clone(&transcript.inspection);
        let panic = std::panic::catch_unwind(|| {
            let _guard = inspection.lock().unwrap();
            panic!("test poisoned inspection state");
        });
        assert!(panic.is_err());
        assert!(matches!(&message * &message, Err(TranscriptError::InspectionStatePoisoned)));
        assert!(matches!(
            transcript.track_constant(Value::int(7)),
            Err(TranscriptError::InspectionStatePoisoned)
        ));
        assert!(matches!(
            transcript.add_message("new", Value::int(5)),
            Err(TranscriptError::InspectionStatePoisoned)
        ));
        assert!(matches!(
            transcript.add_response("r", message.clone()),
            Err(TranscriptError::InspectionStatePoisoned)
        ));
        assert!(matches!(
            transcript.record_challenges::<Sha3_256>(&["e1", "e2"], &["g", "m"], &BigInt::from(97)),
            Err(TranscriptError::InspectionStatePoisoned)
        ));
        assert_eq!(transcript.transcript_bytes(), bytes);
        assert_eq!(transcript.round, 0);
        assert_eq!(transcript.index, 2);
        assert_eq!(*transcript.inspection.lock().unwrap_err().into_inner(), before);
    }
}
