use num_bigint::BigInt;
use num_integer::Integer;

use crate::transcript::{FSHash, Value, bigint_to_be32, serialize_point};

/// convert an input and include its value using the protocol's own encoding
///
/// observe must perform the actual transcript operation, not merely record a label
/// the inspector validates registration before calling it and never hashes a second copy
/// implementations own domain separation and must not re-enter the same inspector
pub trait TranscriptInput<T> {
    type Value;

    fn into_value(value: T) -> Self::Value;
    fn observe(&mut self, label: &str, value: &Self::Value);
}

/// obtain a challenge using the protocol's native sampling procedure
///
/// parameters describe the native request, such as a bit count or an empty tuple
/// sampling owns any transcript update required by that protocol
/// the inspector does not absorb the returned challenge again
/// implementations must not re-enter the same inspector
pub trait ChallengeSource<T> {
    type Parameters;

    fn sample(&mut self, label: &str, parameters: &Self::Parameters) -> T;
}

/// the original byte transcript and scalar challenge generation
#[derive(Debug)]
pub struct ScalarTranscript {
    bytes: Vec<u8>
}

impl ScalarTranscript {
    pub fn new(protocol_label: &[u8]) -> Self {
        let mut bytes = Vec::new();
        bytes.extend_from_slice(&(protocol_label.len() as u32).to_be_bytes());
        bytes.extend_from_slice(protocol_label);
        Self { bytes }
    }

    pub fn bytes(&self) -> &[u8] {
        &self.bytes
    }

    pub(crate) fn challenges<H: FSHash>(&mut self, count: usize, order: &BigInt) -> Vec<Value> {
        // keep the original batch unchanged if the supplied hash implementation panics
        let mut next = self.bytes.clone();
        let mut values = Vec::with_capacity(count);
        for _ in 0..count {
            let digest = H::hash(&next);
            let value = Value::Integer(
                BigInt::from_bytes_be(num_bigint::Sign::Plus, &digest).mod_floor(order)
            );
            serialize_value_into(&mut next, &value);
            values.push(value);
        }
        self.bytes = next;
        values
    }
}

impl<T: Into<Value>> TranscriptInput<T> for ScalarTranscript {
    type Value = Value;

    fn into_value(value: T) -> Value {
        value.into()
    }

    fn observe(&mut self, _label: &str, value: &Value) {
        serialize_value_into(&mut self.bytes, value);
    }
}

fn serialize_value_into(buf: &mut Vec<u8>, value: &Value) {
    match value {
        Value::Integer(number) => {
            buf.push(0x01);
            buf.extend_from_slice(&bigint_to_be32(number));
        }
        Value::Point(point) => {
            buf.push(0x02);
            match serialize_point(point) {
                Some((x, y)) => {
                    buf.extend_from_slice(&x);
                    buf.extend_from_slice(&y);
                }
                None => buf.extend_from_slice(&[0u8; 64])
            }
        }
        Value::List(items) => {
            buf.push(0x03);
            buf.extend_from_slice(&(items.len() as u32).to_be_bytes());
            for item in items {
                serialize_value_into(buf, item);
            }
        }
    }
}
