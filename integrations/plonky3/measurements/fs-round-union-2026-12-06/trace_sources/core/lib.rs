mod transcript;
mod transcript_backend;
pub mod weak_bulletproofs;
pub mod weak_shnorr;

pub use transcript::{
    secp256k1_order, FSHash, InspectionMode, TaggedValue, TranscriptError,
    TranscriptInspector, Value,
};

pub use weak_bulletproofs::{forge_bulletproof, setup};

pub use transcript_backend::{ChallengeSource, ScalarTranscript, TranscriptInput};

pub use weak_shnorr::{
    cross_round_interaction_example, cross_transcript_interaction_example,
    non_constant_interaction_example, safe_transcript_example,
    transcript_error_example,
};

// temporary diagnostic API, absent from the source repository
pub mod round_union_probe;
