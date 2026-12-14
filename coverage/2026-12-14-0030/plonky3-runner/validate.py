#!/usr/bin/env python3
"""recheck the declared selection, source ties, artifacts and completed LLVM exports"""
import json
from pathlib import Path
import audit_helpers_0029 as audit

W=Path(__file__).resolve().parent
P3=W.parent/'sources/plonky3'
CORE=W.parent/'sources/nir'

def main():
    expected=audit.load(W/'declared-case-identities.json')
    selection=audit.load(W/'plonky3-selection.json')
    sources={'mechanism':audit.sources(CORE),'plonky3':audit.sources(P3)}
    result={'valid':False,'scopes':{},'sources':{k:len(v) for k,v in sources.items()},
            'limits':['declared selection, not all workspace tests','no automatic V0–V6 renewal',
                      'coverage includes native code and inline unit tests','no branch/MC/DC metrics'],
            'parser_helper_sha256':audit.sha(W/'audit_helpers_0029.py')}
    common_ids=None
    common_artifacts=None
    for phase in ['regression','coverage']:
        for mode in ['serial','parallel']:
            scope='plonky3-'+mode
            out=W/phase/scope
            state=audit.load(out/'environment.json')
            audit.require(state.get('finished_utc') and state.get('source_files_unchanged') and state.get('executables_unchanged_after_runtime'),'incomplete scope')
            audit.require(all(x['exit_code']==0 for x in state['steps']),'failed step')
            audit.require(state['runner_sha256']==audit.sha(W/('run.py' if phase=='regression' else 'run_coverage.py')),'runner changed')
            audit.require(state['selection_sha256']==audit.sha(W/'plonky3-selection.json'),'selection changed')
            audit.require(state['case_identities_sha256']==audit.sha(W/'declared-case-identities.json'),'case declaration changed')
            audit.require(audit.load(out/'source_sha256.json')==sources['plonky3'] and audit.load(out/'mechanism_source_sha256.json')==sources['mechanism'],'source mismatch')
            rows=audit.parse_log(out/'run.log')
            ids=audit.identities(rows)
            audit.require(sorted([list(x[:3]) for x in ids])==expected and all(x[3]=='ok' for x in ids),'case mismatch or failure')
            audit.require(len(rows)==len({audit.target_key(x) for x in rows}),'duplicate target')
            if common_ids is None: common_ids=ids
            audit.require(ids==common_ids,'phases/backends differ')
            for name in selection['required_tests']:
                audit.require(any(x[2]==name for x in ids),'required test absent: '+name)
            if phase=='regression':
                listing=[]
                for job in selection['jobs']:
                    listing.extend(audit.parse_log(out/('list-'+job['name']+'.log'),listing=True))
                audit.require(audit.identities(listing,status=False)==[x[:3] for x in ids],'listing differs')
            binaries=audit.load(out/'binary_manifest.json')['executables']
            for path,metadata in binaries.items():
                audit.require(audit.file_metadata(Path(path))=={k:metadata[k] for k in ['sha256','bytes']},'binary changed')
            artifacts=audit.proof_hashes(out)
            audit.require(artifacts==audit.load(out/'proof_sha256.json'),'artifact manifest mismatch')
            if common_artifacts is None: common_artifacts=artifacts
            audit.require(artifacts==common_artifacts,'artifact bytes differ by phase/backend')
            record={'runtime':audit.counts(rows),'identities':ids,'artifacts':len(artifacts),
                    'inventory_sha256':audit.sha(out/'test-targets.json'),'run_log_sha256':audit.sha(out/'run.log')}
            if phase=='coverage':
                cov=audit.load(out/'coverage-audit.json')
                target=Path(state['target'])
                profiles={str(p.relative_to(target)):audit.sha(p) for p in target.rglob('*.profraw')}
                audit.require(profiles==cov['raw_profiles']==audit.load(out/'raw_profile_sha256.json'),'raw profiles changed')
                audit.require(audit.sha(out/'raw_profile_sha256.json')==cov['raw_profile_manifest_sha256'],'raw profile manifest changed')
                for fmt in ['json','lcov']:
                    command=audit.verbose_export(out/('export-'+fmt+'.log'))
                    audit.require(command==cov['llvm_exports'][fmt],'actual LLVM export differs')
                    merge=audit.verbose_merge(out/('export-'+fmt+'.log'))
                    audit.require(all(cov['llvm_merges'][fmt][k]==v for k,v in merge.items()),'LLVM merge command changed')
                    inputs=Path(merge['input_list'])
                    audit.require(audit.sha(inputs)==cov['llvm_merges'][fmt]['input_list_sha256'],'merge list changed')
                    listed=[str(Path(x).resolve()) for x in inputs.read_text().splitlines() if x.strip()]
                    audit.require(len(listed)==len(set(listed)) and set(listed)=={str((target/k).resolve()) for k in profiles},'merge inputs incomplete')
                for path,metadata in cov['binary_fingerprints'].items():
                    audit.require(audit.file_metadata(Path(path))==metadata,'mapping object changed')
                merged=cov['merged_profile']
                audit.require(audit.file_metadata(Path(merged['path']))=={k:merged[k] for k in ['sha256','bytes']},'merged profile changed')
                audit.require(set(binaries)<=set(cov['binary_fingerprints']),'executed binary missing from objects')
                exported=json.loads(audit.read_export(out,'coverage.json'))['data'][0]['files']
                files={audit.normalized(x['filename'],P3):x['summary'] for x in exported}
                lcov=audit.parse_lcov(audit.read_export(out,'coverage.lcov'),P3)
                for name,stats in files.items():
                    if stats['lines']['count']:
                        audit.require(name in lcov and (lcov[name]['LF'],lcov[name]['LH'])==(stats['lines']['count'],stats['lines']['covered']),'JSON/LCOV line counts differ')
                for group in cov['aggregates'].values():
                    audit.require({name:files[name] for name in group['mapped_files']}==group['files'],'coverage group differs from export')
                    for metric in ['lines','functions','instantiations','regions']:
                        count=sum(files[name][metric]['count'] for name in group['mapped_files'])
                        covered=sum(files[name][metric]['covered'] for name in group['mapped_files'])
                        audit.require((count,covered)==(group[metric]['count'],group[metric]['covered']),'coverage aggregate mismatch')
                record['coverage_groups']=cov['aggregates']
                record['raw_profiles']=len(cov['raw_profiles'])
                record['llvm_source_set_note']='mapped files are explicitly listed; fri/src/lib.rs may be N/A'
            result['scopes'][phase+'/'+scope]=record
    result.update(valid=True,ordinary_llvm_test_identities_equal=True,serial_parallel_test_identities_equal=True,
                  proof_commitment_sha256_equal=True,proof_count=sum(x.endswith('.proof') for x in common_artifacts),
                  commitment_count=sum(x.endswith('.preprocessed_commitment') for x in common_artifacts),
                  proof_commitment_sha256=common_artifacts,validator_sha256=audit.sha(Path(__file__)))
    audit.dump(W/'validation-summary.json',result)
    print(json.dumps({k:v for k,v in result.items() if k not in ['scopes','proof_commitment_sha256']},ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
