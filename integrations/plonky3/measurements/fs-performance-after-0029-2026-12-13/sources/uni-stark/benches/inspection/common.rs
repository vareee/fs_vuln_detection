use std::hint::black_box;

use fs_vuln_detection::InspectionMode;
use p3_air::{Air, DebugConstraintBuilder};
use p3_challenger::DuplexChallenger;
use p3_commit::ExtensionMmcs;
use p3_dft::Radix2DitParallel;
use p3_field::extension::BinomialExtensionField;
use p3_field::{Field, PackedValue, PrimeCharacteristicRing, TwoAdicField};
use p3_fri::{FriParameters, TwoAdicFriPcs};
use p3_matrix::dense::RowMajorMatrix;
use p3_merkle_tree::MerkleTreeMmcs;
use p3_symmetric::{CryptographicHasher, PaddingFreeSponge, TruncatedPermutation};
use p3_uni_stark::{
    QuotientAir, StarkConfig, VerifierConstraintFolder, prove_with_preprocessed,
    setup_preprocessed, verify_with_preprocessed
};
use rand::SeedableRng;
use rand::rngs::SmallRng;
use serde_json::{Value, json};

#[path = "fixtures.rs"]
mod fixtures;
use fixtures::{CopyAir, FibonacciAir, copy_trace, fibonacci_trace};

pub trait Probe {
    type State;
    const KIND: &'static str;
    fn start() -> Self::State;
    fn stop(state: Self::State) -> Value;
}

#[derive(Clone, Copy)]
pub enum Mode { Native, Full, Disabled }

impl Mode {
    pub const fn name(self) -> &'static str {
        match self {
            Self::Native => "native",
            Self::Full => "full",
            Self::Disabled => "disabled",
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Phase { Prove, Verify }

impl Phase {
    const fn name(self) -> &'static str {
        match self { Self::Prove => "prove", Self::Verify => "verify" }
    }
}

pub struct Options {
    pub field: String,
    pub scenario: String,
    pub mode: Mode,
    pub phase: Phase,
    pub log_height: usize,
    pub max_log_arity: usize,
    pub log_blowup: usize,
    pub log_final_poly_len: usize,
    pub num_queries: usize,
    pub iterations: usize,
    pub warmup: usize,
}

impl Options {
    pub fn parse(default_iterations: usize) -> Self {
        let mut options = Self {
            field: "baby-bear".into(), scenario: "fibonacci".into(), mode: Mode::Native,
            phase: Phase::Prove, log_height: 10, max_log_arity: 1,
            log_blowup: 2, log_final_poly_len: 0, num_queries: 16,
            iterations: default_iterations, warmup: 3,
        };
        let mut args = std::env::args().skip(1);
        while let Some(flag) = args.next() {
            if flag == "--bench" { continue; }
            if flag == "--help" {
                println!("--field baby-bear|goldilocks|koala-bear --scenario fibonacci|preprocessing --mode native|full|disabled --phase prove|verify --log-height N --max-log-arity N --log-blowup N --log-final-poly-len N --num-queries N --iterations N --warmup N");
                std::process::exit(0);
            }
            let value = args.next().unwrap_or_else(|| panic!("missing value for {flag}"));
            match flag.as_str() {
                "--field" => options.field = value,
                "--scenario" => options.scenario = value,
                "--mode" => options.mode = match value.as_str() {
                    "native" => Mode::Native, "full" => Mode::Full,
                    "disabled" => Mode::Disabled, _ => panic!("unknown mode {value}"),
                },
                "--phase" => options.phase = match value.as_str() {
                    "prove" => Phase::Prove, "verify" => Phase::Verify,
                    _ => panic!("unknown phase {value}"),
                },
                "--log-height" => options.log_height = value.parse().expect("invalid log height"),
                "--max-log-arity" => options.max_log_arity = value.parse().expect("invalid arity"),
                "--log-blowup" => options.log_blowup = value.parse().expect("invalid log blowup"),
                "--log-final-poly-len" => options.log_final_poly_len = value.parse().expect("invalid final polynomial length"),
                "--num-queries" => options.num_queries = value.parse().expect("invalid query count"),
                "--iterations" => options.iterations = value.parse().expect("invalid iterations"),
                "--warmup" => options.warmup = value.parse().expect("invalid warmup"),
                _ => panic!("unknown argument {flag}"),
            }
        }
        assert!((3..=20).contains(&options.log_height));
        assert!((1..=4).contains(&options.max_log_arity));
        assert!(options.log_blowup > 0, "log blowup must be positive");
        assert!(options.num_queries > 0, "query count must be positive");
        // both fixtures commit degree-height polynomials before adding the configured blowup
        assert!(options.log_final_poly_len < options.log_height,
            "final polynomial log length must be smaller than the trace log height");
        assert!(options.iterations > 0);
        assert!(matches!(options.scenario.as_str(), "fibonacci" | "preprocessing"));
        options
    }

    fn emit<P: Probe>(&self, iteration: usize, proof_bytes: usize, proof_digest: &str, packing_width: usize, metrics: Value) {
        let mut row = json!({
            "metric": P::KIND, "field": self.field, "scenario": self.scenario,
            "mode": self.mode.name(), "phase": self.phase.name(),
            "log_height": self.log_height, "height": 1usize << self.log_height,
            "max_log_arity": self.max_log_arity, "max_arity": 1usize << self.max_log_arity,
            "log_blowup": self.log_blowup, "log_final_poly_len": self.log_final_poly_len, "num_queries": self.num_queries,
            "pow_bits": 0, "seed": 1, "warmup": self.warmup,
            "iterations": self.iterations, "iteration": iteration,
            "proof_bytes": proof_bytes, "proof_keccak256": proof_digest, "packing_width": packing_width,
            "avx2": cfg!(target_feature = "avx2"),
            "avx512f": cfg!(target_feature = "avx512f"),
            "parallel": p3_maybe_rayon::PARALLEL_ENABLED,
            "compiled_parallel": cfg!(feature = "parallel"),
            "rayon_threads": p3_maybe_rayon::prelude::current_num_threads(),
            "debug_assertions": cfg!(debug_assertions)
        });
        let Value::Object(metrics) = metrics else { panic!("expected measurement fields"); };
        row.as_object_mut().unwrap().extend(metrics);
        println!("{row}");
    }
}

macro_rules! field_runner {
    ($module:ident, $val:ty, $perm:ty, $degree:literal, $width:literal, $rate:literal, $digest:literal) => {
        mod $module {
            use super::*;
            type Val = $val;
            type Perm = $perm;
            type Hash = PaddingFreeSponge<Perm, $width, $rate, $digest>;
            type Compress = TruncatedPermutation<Perm, 2, $digest, $width>;
            type ValMmcs = MerkleTreeMmcs<<Val as Field>::Packing, <Val as Field>::Packing, Hash, Compress, 2, $digest>;
            type Challenge = BinomialExtensionField<Val, $degree>;
            type ChallengeMmcs = ExtensionMmcs<Val, Challenge, ValMmcs>;
            type Challenger = DuplexChallenger<Val, Perm, $width, $rate>;
            type Pcs = TwoAdicFriPcs<Val, Radix2DitParallel<Val>, ValMmcs, ChallengeMmcs>;
            type Config = StarkConfig<Pcs, Challenge, Challenger>;

            fn make_config(options: &Options, mode: Mode) -> Config {
                let mut rng = SmallRng::seed_from_u64(1);
                let perm = Perm::new_from_rng_128(&mut rng);
                let val_mmcs = ValMmcs::new(Hash::new(perm.clone()), Compress::new(perm.clone()), 0);
                let mmcs = ChallengeMmcs::new(val_mmcs.clone());
                let fri = FriParameters {
                    log_blowup: options.log_blowup, log_final_poly_len: options.log_final_poly_len,
                    max_log_arity: options.max_log_arity, num_queries: options.num_queries, batch_proof_of_work_bits: 0,
                    commit_proof_of_work_bits: 0, query_proof_of_work_bits: 0, mmcs,
                };
                let pcs = Pcs::new(Radix2DitParallel::default(), val_mmcs, fri);
                let config = Config::new(pcs, Challenger::new(perm));
                match mode {
                    Mode::Native => config,
                    Mode::Full => config.with_transcript_inspection(InspectionMode::Full),
                    Mode::Disabled => config.with_transcript_inspection(InspectionMode::Disabled),
                }
            }

            pub fn run<P: Probe>(options: &Options) {
                let log_lde_height = options.log_height.checked_add(options.log_blowup)
                    .expect("FRI input log height overflows usize");
                assert!(log_lde_height <= Val::TWO_ADICITY,
                    "FRI input height exceeds the field's two-adicity");
                let height = 1 << options.log_height;
                match options.scenario.as_str() {
                    "fibonacci" => {
                        let trace = fibonacci_trace::<Val>(height);
                        let public = vec![Val::ZERO, Val::ONE, *trace.values.last().unwrap()];
                        run_air::<P, _>(options, &FibonacciAir, trace, &public);
                    }
                    "preprocessing" => run_air::<P, _>(options, &CopyAir { num_rows: height }, copy_trace(height), &[]),
                    _ => unreachable!(),
                }
            }

            fn run_air<P: Probe, A>(
                options: &Options,
                air: &A,
                trace: RowMajorMatrix<Val>,
                public: &[Val]
            ) where
                A: QuotientAir<Config> + for<'a> Air<VerifierConstraintFolder<'a, Config>>
                    + for<'a> Air<DebugConstraintBuilder<'a, Val>>
            {
                // native and selected configurations have independent DFT caches
                let native = make_config(options, Mode::Native);
                let native_setup = setup_preprocessed::<Config, _>(&native, air, options.log_height).unwrap();
                let reference = prove_with_preprocessed(
                    &native, air, trace.clone(), public, native_setup.as_ref().map(|(data, _)| data)
                ).unwrap();
                verify_with_preprocessed(&native, air, &reference, public, native_setup.as_ref().map(|(_, vk)| vk)).unwrap();
                let reference_bytes = postcard::to_allocvec(&reference).unwrap();
                let proof_size = reference_bytes.len();
                // fingerprinting is outside measurement windows and does not enter the protocol
                let digest: [u8; 32] = p3_keccak::Keccak256Hash.hash_iter(reference_bytes.iter().copied());
                let proof_digest: String = digest.iter().map(|byte| format!("{byte:02x}")).collect();
                let config = make_config(options, options.mode);
                let setup = setup_preprocessed::<Config, _>(&config, air, options.log_height).unwrap();
                match (&native_setup, &setup) {
                    (Some((native_data, native_vk)), Some((data, vk))) => {
                        assert_eq!(data.width, native_data.width);
                        assert_eq!(data.degree_bits, native_data.degree_bits);
                        assert_eq!(vk.width, native_vk.width);
                        assert_eq!(vk.degree_bits, native_vk.degree_bits);
                        let expected = postcard::to_allocvec(&native_vk.commitment).unwrap();
                        assert_eq!(postcard::to_allocvec(&data.commitment).unwrap(), expected);
                        assert_eq!(postcard::to_allocvec(&vk.commitment).unwrap(), expected);
                    }
                    (None, None) => {},
                    _ => panic!("inconsistent preprocessing presence"),
                }
                drop(native_setup);
                drop(native);
                let (data, vk) = match setup {
                    Some((data, vk)) => (Some(data), Some(vk)),
                    None => (None, None),
                };
                let packing_width = <<Val as Field>::Packing as PackedValue>::WIDTH;
                match options.phase {
                    Phase::Prove => {
                        drop(reference);
                        for index in 0..options.warmup + options.iterations {
                            // input cloning and result validation are outside the measured call
                            let input = trace.clone();
                            let state = (index >= options.warmup).then(P::start);
                            let result = black_box(prove_with_preprocessed(&config, air, input, public, data.as_ref()));
                            let metrics = state.map(P::stop);
                            let proof = result.unwrap();
                            assert_eq!(postcard::to_allocvec(&proof).unwrap(), reference_bytes);
                            verify_with_preprocessed(&config, air, &proof, public, vk.as_ref()).unwrap();
                            if let Some(metrics) = metrics {
                                options.emit::<P>(index - options.warmup, proof_size, &proof_digest, packing_width, metrics);
                            }
                            // output destruction is excluded; internal temporary cleanup belongs to prove
                            drop(proof);
                        }
                    }
                    Phase::Verify => {
                        // verifier measurements retain no prover data, trace or serialized proof copy
                        drop(data);
                        drop(trace);
                        drop(reference_bytes);
                        for index in 0..options.warmup + options.iterations {
                            let state = (index >= options.warmup).then(P::start);
                            let result = black_box(verify_with_preprocessed(&config, air, &reference, public, vk.as_ref()));
                            let metrics = state.map(P::stop);
                            result.unwrap();
                            if let Some(metrics) = metrics {
                                options.emit::<P>(index - options.warmup, proof_size, &proof_digest, packing_width, metrics);
                            }
                        }
                    }
                }
            }
        }
    };
}

field_runner!(baby_bear, p3_baby_bear::BabyBear, p3_baby_bear::Poseidon2BabyBear<16>, 4, 16, 8, 8);
field_runner!(goldilocks, p3_goldilocks::Goldilocks, p3_goldilocks::Poseidon2Goldilocks<8>, 2, 8, 4, 4);
field_runner!(koala_bear, p3_koala_bear::KoalaBear, p3_koala_bear::Poseidon2KoalaBear<16>, 4, 16, 8, 8);

fn warm_workers() {
    use std::sync::{Barrier, Mutex};
    use std::thread::ThreadId;
    use p3_maybe_rayon::prelude::{current_num_threads, join};

    fn visit(count: usize, ready: &Barrier, seen: &Mutex<Vec<ThreadId>>) {
        if count == 1 {
            // force startup and a small allocation on every worker before any measurement
            let buffer = vec![0_u8; 64];
            black_box(&buffer);
            drop(buffer);
            seen.lock().unwrap().push(std::thread::current().id());
            ready.wait();
        } else {
            let left = count / 2;
            join(|| visit(left, ready, seen), || visit(count - left, ready, seen));
        }
    }

    let count = current_num_threads();
    assert!(count > 0);
    let ready = Barrier::new(count);
    let seen = Mutex::new(Vec::with_capacity(count));
    join(|| visit(count, &ready, &seen), || ());
    let seen = seen.into_inner().unwrap();
    assert_eq!(seen.len(), count);
    for (index, id) in seen.iter().enumerate() {
        assert!(!seen[..index].contains(id), "worker warmup must visit distinct threads");
    }
}

pub fn run<P: Probe>(options: &Options) {
    warm_workers();
    match options.field.as_str() {
        "baby-bear" => baby_bear::run::<P>(options),
        "goldilocks" => goldilocks::run::<P>(options),
        "koala-bear" => koala_bear::run::<P>(options),
        value => panic!("unknown field {value}"),
    }
}
