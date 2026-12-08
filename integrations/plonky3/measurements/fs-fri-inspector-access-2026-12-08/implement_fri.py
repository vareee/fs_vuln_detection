from pathlib import Path
w=Path(__file__).resolve().parent;p=w/'after/plonky3/fri/src/two_adic_pcs.rs';s=p.read_text()
s=s.replace('use fs_vuln_detection::{InspectionMode, TaggedValue, TranscriptError};','use fs_vuln_detection::{InspectionMode, TaggedValue, TranscriptError, TranscriptInspector};',1)
old='''        let mut current_beta = beta.clone();
        for round in 0..log_arity {
            values = values.chunks_exact(2).zip(&factors)
                .map(|(pair, factor)| {
                    fold_pair_with_inspection(&pair[0], &pair[1], &current_beta, factor)
                })'''
new='''        let inspector = inspection.inspector()?;
        let mut current_beta = beta.clone();
        for round in 0..log_arity {
            values = values.chunks_exact(2).zip(&factors)
                .map(|(pair, factor)| {
                    fold_pair_with_inspector(&pair[0], &pair[1], &current_beta, factor, inspector)
                })'''
assert s.count(old)==1;s=s.replace(old,new)
marker='''#[cfg(feature = "fs-inspection")]
fn lagrange_interpolate_with_inspection'''
method='''// retain each operation and its ownership form while borrowing the full matrix's inspector
#[cfg(feature = "fs-inspection")]
fn fold_pair_with_inspector<F: TwoAdicField, EF: ExtensionField<F>>(
    lo: &TaggedValue<EF>,
    hi: &TaggedValue<EF>,
    beta: &TaggedValue<EF>,
    halve_inv_power: &TaggedValue<F>,
    inspector: &TranscriptInspector<()>
) -> Result<TaggedValue<EF>, TranscriptError> {
    let even = inspector.add_values(lo, hi)?.map_with_inspector(inspector, |value| value.halve())?;
    let odd = inspector.mul_values(inspector.mul_values(inspector.sub_values(lo, hi)?, beta)?, halve_inv_power);
    inspector.add_values(even, odd?)
}

'''
assert s.count(marker)==1;s=s.replace(marker,method+marker);p.write_text(s)
print('full matrix candidate: six operations, original row/disabled helpers retained')
