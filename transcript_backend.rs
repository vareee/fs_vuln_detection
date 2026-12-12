use num_bigint::{BigInt, Sign};
use num_integer::Integer;

use crate::transcript::{FSHash, Value, serialize_point};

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

/// read and include one message using the protocol's native decoder
///
/// a successful read must perform the actual native transcript operation exactly once
/// the inspector records its result without calling observe or converting the value
/// errors retain the native parser's state, including any partially consumed input
/// implementations must not re-enter the same inspector
/// this also excludes arithmetic on tagged values from that inspector while reading
pub trait TranscriptReader<T> {
    type Error;

    fn read(&mut self, label: &str) -> Result<T, Self::Error>;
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

/// a byte transcript with exact integer encoding and scalar challenge generation
#[derive(Debug)]
pub struct ScalarTranscript {
    bytes: Vec<u8>
}

impl ScalarTranscript {
    pub fn new(protocol_label: &[u8]) -> Self {
        let length = u32::try_from(protocol_label.len()).expect("protocol label exceeds u32 length");
        let mut bytes = Vec::new();
        bytes.extend_from_slice(&length.to_be_bytes());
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
        Value::Integer(number) => serialize_integer_into(buf, number),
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
            let length = u32::try_from(items.len()).expect("list exceeds u32 length");
            buf.push(0x03);
            buf.extend_from_slice(&length.to_be_bytes());
            for item in items {
                serialize_value_into(buf, item);
            }
        }
    }
}

fn serialize_integer_into(buf: &mut Vec<u8>, number: &BigInt) {
    if number.sign() != Sign::Minus && number.bits() <= 256 {
        // retain the fixed unsigned encoding, without reducing by a field modulus
        let (_, magnitude) = number.to_bytes_be();
        let mut encoded = [0u8; 32];
        encoded[32 - magnitude.len()..].copy_from_slice(&magnitude);
        buf.push(0x01);
        buf.extend_from_slice(&encoded);
    } else {
        // the extended tag covers negatives and integers outside the unsigned 256-bit range
        let encoded = number.to_signed_bytes_be();
        let length = u64::try_from(encoded.len()).expect("integer encoding exceeds u64 length");
        buf.push(0x04);
        buf.extend_from_slice(&length.to_be_bytes());
        buf.extend_from_slice(&encoded);
    }
}
