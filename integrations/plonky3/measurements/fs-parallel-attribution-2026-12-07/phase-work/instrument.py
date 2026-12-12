from pathlib import Path
import difflib,hashlib,json
ROOT=Path('/home/vare/projets/plonky3-fs-inspection')
OUT=Path(__file__).resolve().parent
changed={}

def replace(text,old,new,count=1):
 assert text.count(old)==count,(old,text.count(old),count)
 return text.replace(old,new)

def scope(name,var):
 return f'let {var} = tracing::info_span!(target: "fs_phase", "{name}").entered();'

p='fri/src/two_adic_pcs.rs'
s=(ROOT/p).read_text()
s=replace(s,'''    ) -> Result<(OpenedValues<Challenge>, Self::Proof), Self::ProverError> {
        #[cfg(feature = "fs-inspection")]
        if let Some(origins) = origins {''', '''    ) -> Result<(OpenedValues<Challenge>, Self::Proof), Self::ProverError> {
        '''+scope('fs_pcs_open','_fs_pcs_open')+'''
        #[cfg(feature = "fs-inspection")]
        if let Some(origins) = origins {''')
s=replace(s,'''        // Contained in each `Self::ProverData` is a list of matrices which have been committed to.''', '''        '''+scope('fs_pcs_evaluate','fs_pcs_evaluate')+'''
        // Contained in each `Self::ProverData` is a list of matrices which have been committed to.''')
s=replace(s,'''        // Describe the transcript before running it.
        //
        // Every number comes from the parameters and the matrices this prover holds.''', '''        drop(fs_pcs_evaluate);
        // Describe the transcript before running it.
        //
        // Every number comes from the parameters and the matrices this prover holds.''')
s=replace(s,'''        let packed_alpha_powers =
            Challenge::ExtensionPacking::packed_ext_powers_capped(alpha, global_max_width)''', '''        '''+scope('fs_pcs_reduce','fs_pcs_reduce')+'''
        let packed_alpha_powers =
            Challenge::ExtensionPacking::packed_ext_powers_capped(alpha, global_max_width)''')
s=replace(s,'''        let fri_input = reduced_openings.into_iter().rev().flatten().collect_vec();''', '''        let fri_input = reduced_openings.into_iter().rev().flatten().collect_vec();
        drop(fs_pcs_reduce);''')
s=replace(s,'''        let invalid = || TranscriptError::TypeError("PCS input provenance does not match the opening requests".into());''', '''        '''+scope('fs_pcs_evaluate','fs_pcs_evaluate')+'''
        let invalid = || TranscriptError::TypeError("PCS input provenance does not match the opening requests".into());''')
s=replace(s,'''        let mut transcript = PcsProverTranscript::<Challenger, Val, Challenge>::new_with_inspection(
            challenger, PcsShape::from_opened_values(&self.fri, &all_opened_values), Some(inspection)''', '''        drop(fs_pcs_evaluate);
        let mut transcript = PcsProverTranscript::<Challenger, Val, Challenge>::new_with_inspection(
            challenger, PcsShape::from_opened_values(&self.fri, &all_opened_values), Some(inspection)''')
s=replace(s,'''            let packed_alpha = alpha.map(|alpha| {''', '''            '''+scope('fs_pcs_reduce','fs_pcs_reduce')+'''
            let packed_alpha = alpha.map(|alpha| {''')
s=replace(s,'''            let folding: TwoAdicFriFoldingForMmcs<Val, InputMmcs> = TwoAdicFriFolding(PhantomData);
            transcript.delegate_with_inspection''', '''            drop(fs_pcs_reduce);
            let folding: TwoAdicFriFoldingForMmcs<Val, InputMmcs> = TwoAdicFriFolding(PhantomData);
            transcript.delegate_with_inspection''')
changed[p]=s
p='fri/src/prover.rs';s=(ROOT/p).read_text()
s=replace(s,'''{
    assert!(!inputs.is_empty());''', '''{
    '''+scope('fs_fri','_fs_fri')+'''
    assert!(!inputs.is_empty());''')
s=replace(s,'''        let (commit, prover_data) = params.mmcs.commit_matrix(leaves);''', '''        '''+scope('fs_fri_commit','fs_fri_commit')+'''
        let (commit, prover_data) = params.mmcs.commit_matrix(leaves);
        drop(fs_fri_commit);''',2)
s=replace(s,'''        folded = folding.fold_matrix(beta, log_arity, leaves.as_view());''', '''        '''+scope('fs_fri_fold','fs_fri_fold')+'''
        folded = folding.fold_matrix(beta, log_arity, leaves.as_view());
        drop(fs_fri_fold);''')
s=replace(s,'''        let label = format!("fri/commitment/{round}");''', '''        '''+scope('fs_fri_bind','fs_fri_bind')+'''
        let label = format!("fri/commitment/{round}");''')
s=replace(s,'''        folded = folding.fold_matrix_with_inspection(&beta, log_arity, committed, context)?;''', '''        drop(fs_fri_bind);
        '''+scope('fs_fri_fold','fs_fri_fold')+'''
        folded = folding.fold_matrix_with_inspection(&beta, log_arity, committed, context)?;
        drop(fs_fri_fold);''')
s=replace(s,'''        if let Some(v) = inputs_iter.next_if(|v| v.len() == folded.len()) {''', '''        if let Some(v) = inputs_iter.next_if(|v| v.len() == folded.len()) {
            '''+scope('fs_fri_rollin','_fs_fri_rollin'))
s=replace(s,'''        if let Some(values) = inputs_iter.next_if(|values| values.len() == folded.len()) {''', '''        if let Some(values) = inputs_iter.next_if(|values| values.len() == folded.len()) {
            '''+scope('fs_fri_rollin','_fs_fri_rollin'))
changed[p]=s
p='uni-stark/Cargo.toml';s=(ROOT/p).read_text()
s=replace(s,'[dev-dependencies]\n','[dev-dependencies]\ntracing = { workspace = true, features = ["std"] }\n')
s+='''
[[bench]]
name = "inspection_phase"
harness = false
required-features = ["fs-inspection"]
'''
changed[p]=s
for p,s in changed.items():
 dest=OUT/'files'/p;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(s)
patch=''.join(''.join(difflib.unified_diff((ROOT/p).read_text().splitlines(True),s.splitlines(True),fromfile='a/'+p,tofile='b/'+p)) for p,s in changed.items())
(OUT/'phase-runtime.patch').write_text(patch)
(OUT/'runtime-source-hashes.json').write_text(json.dumps({p:{'before':hashlib.sha256((ROOT/p).read_bytes()).hexdigest(),'after':hashlib.sha256(s.encode()).hexdigest()}for p,s in changed.items()},indent=2)+'\n')
print('instrumented files:',list(changed))
