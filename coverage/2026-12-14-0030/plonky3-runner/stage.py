#!/usr/bin/env python3
"""stage only the completed Plonky3 evidence under the shared coverage package"""
import gzip
from pathlib import Path
import shutil
import audit_helpers_0029 as audit
W=Path(__file__).resolve().parent
DEST=W.parent/'staged/coverage/2026-12-14-0030'
audit.require(audit.load(W/'validation-summary.json')['valid'],'incomplete validation')
DEST.mkdir(parents=True,exist_ok=True)
manifest=[]
for phase in ['regression','coverage']:
    for mode in ['serial','parallel']:
        src=W/phase/('plonky3-'+mode)
        dst=DEST/(('regression/' if phase=='regression' else '')+'plonky3-'+mode)
        audit.require(not dst.exists(),'refusing to overwrite staged evidence')
        dst.mkdir(parents=True)
        for path in sorted(src.rglob('*')):
            if not path.is_file():continue
            rel=path.relative_to(src)
            target=dst/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            if path.name in ['coverage.json','coverage.lcov']:
                data=path.read_bytes()
                target=target.with_name(target.name+'.gz')
                target.write_bytes(gzip.compress(data,mtime=0))
                audit.require(gzip.decompress(target.read_bytes())==data,'compressed export mismatch')
                manifest.append({'source':str(path),'package_path':str(target.relative_to(DEST)),
                                 'source_sha256':audit.sha(path),'packaged_sha256':audit.sha(target),'encoding':'gzip'})
            else:
                shutil.copyfile(path,target)
                audit.require(audit.sha(path)==audit.sha(target),'copy mismatch')
                manifest.append({'source':str(path),'package_path':str(target.relative_to(DEST)),
                                 'source_sha256':audit.sha(path),'packaged_sha256':audit.sha(target),'encoding':'identity'})
runner=DEST/'plonky3-runner'
audit.require(not runner.exists(),'refusing to overwrite staged runner')
runner.mkdir()
for name in ['run.py','run_coverage.py','validate.py','write_report.py','stage.py','list_exclusions.py','audit_helpers_0029.py',
             'plonky3-selection.json','declared-case-identities.json','excluded-case-identities.json','SELECTION_REVIEW.md',
             'mechanism-source-before.json','plonky3-source-before.json','RUNNER_README.md']:
    shutil.copyfile(W/name,runner/name)
for folder in ['attempts','excluded-inventory']:
    shutil.copytree(W/folder,runner/folder)
shutil.copyfile(W/'PLONKY3_VALIDATION.md',DEST/'PLONKY3_VALIDATION.md')
shutil.copyfile(W/'validation-summary.json',DEST/'plonky3-validation-summary.json')
audit.dump(DEST/'plonky3-stage-manifest.json',{'valid':True,'package_root':str(DEST),
    'source_workspace':str(W),'entries':manifest,
    'note':'raw logs/metadata unchanged; large JSON/LCOV exports gzip encoded and checked byte-for-byte; source/binary/profile runtime absolute paths retained as provenance'})
index={}
for phase in ['regression','coverage']:
    for mode in ['serial','parallel']:
        prefix=('regression/' if phase=='regression' else '')+'plonky3-'+mode
        record={name:prefix+'/'+name for name in ['environment.json','source_sha256.json','mechanism_source_sha256.json','test-targets.json','binary_manifest.json','proof_sha256.json','summary.json','run.log']}
        record['runtime_logs']=[prefix+'/run-'+name+'.log' for name in ['libraries','fri-library','pcs','full-cycles','native-compatibility']]
        if phase=='coverage':
            record.update(coverage_audit=prefix+'/coverage-audit.json',raw_profile_manifest=prefix+'/raw_profile_sha256.json',
                          json_export=prefix+'/coverage.json.gz',lcov_export=prefix+'/coverage.lcov.gz',export_encoding='gzip')
        index[phase+'/plonky3-'+mode]=record
audit.dump(DEST/'plonky3-package-index.json',{'scopes':index,'stage_manifest':'plonky3-stage-manifest.json',
    'note':'package-relative evidence locations; original absolute execution paths remain in raw metadata; profile binaries/raw files remain in the frozen local targets and are identified by their archived fingerprints'})
print('staged',len(manifest),'evidence files to',DEST)
