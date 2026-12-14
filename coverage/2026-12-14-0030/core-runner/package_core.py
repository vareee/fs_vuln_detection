#!/usr/bin/env python3
"""assemble portable evidence, excluding build targets and executable objects"""
from pathlib import Path
import gzip
import io
import json
import shutil
import tarfile
from run_core import W, sha, dump

def main():
    root=W/'package'
    assert not root.exists(), 'package must be fresh'
    root.mkdir()
    for phase,dest in [('regression',root/'regression/core'),('coverage',root/'core')]:
        dest.mkdir(parents=True)
        for p in (W/phase).iterdir():
            assert p.is_file()
            if p.name in ('coverage.json','coverage.lcov'):
                (dest/(p.name+'.gz')).write_bytes(gzip.compress(p.read_bytes(),compresslevel=9,mtime=0))
            else:
                shutil.copyfile(p,dest/p.name)
    shutil.copyfile(W/'summary.json',root/'core-summary.json')
    (root/'core-README.md').write_text((W/'README.md').read_text().replace('`regression/test-targets.json`', '`regression/core/test-targets.json`').replace('`coverage/test-targets.json`', '`core/test-targets.json`'))
    shutil.copyfile(W/'source-before.json',root/'core-source-before.json')
    runners=root/'core-runner'
    runners.mkdir()
    for name in ('run_core.py','audit_core.py','package_core.py'):
        shutil.copyfile(W/name,runners/name)
    env=json.loads((W/'coverage/environment.json').read_text())
    target=Path(env['target'])
    llvm=json.loads((W/'coverage/llvm-inputs.json').read_text())
    profiles=json.loads((W/'coverage/raw_profile_sha256.json').read_text())
    inputs={name:target/name for name in profiles}
    merged=Path(llvm['merged_profile_path'])
    inputs[merged.relative_to(target).as_posix()]=merged
    for spec in llvm['merge_commands'].values():
        listing=Path(spec['input_list'])
        inputs[listing.relative_to(target).as_posix()]=listing
    archive=root/'core/llvm-profiles.tar.gz'
    with archive.open('wb') as stream:
        with gzip.GzipFile(fileobj=stream,mode='wb',mtime=0,compresslevel=9) as compressor:
            with tarfile.open(fileobj=compressor,mode='w') as tar:
                for name,p in sorted(inputs.items()):
                    content=p.read_bytes()
                    info=tarfile.TarInfo(name)
                    info.mode=0o644
                    info.mtime=0
                    info.size=len(content)
                    tar.addfile(info,io.BytesIO(content))
    with tarfile.open(archive,'r:gz') as tar:
        actual={entry.name:__import__('hashlib').sha256(tar.extractfile(entry).read()).hexdigest() for entry in tar.getmembers()}
    expected={name:sha(p) for name,p in inputs.items()}
    assert actual==expected
    dump(root/'core/profile-archive.json',{'archive':'llvm-profiles.tar.gz','sha256':sha(archive),'bytes':archive.stat().st_size,
        'entries':expected,'includes_executables':False,'note':'merge input listing retains recorded absolute paths as evidence; relocate paths before fresh offline export'})
    hashes={p.relative_to(root).as_posix():sha(p) for p in sorted(root.rglob('*')) if p.is_file()}
    dump(root/'core-artifact-sha256.json',hashes)
    (root/'core-SHA256SUMS').write_text(''.join(f'{digest}  {name}\n' for name,digest in hashes.items()))
    print(json.dumps({'package':str(root),'files':len(hashes)+2,'bytes':sum(p.stat().st_size for p in root.rglob('*') if p.is_file()),'archive_bytes':archive.stat().st_size},indent=2))

if __name__=='__main__':
    main()
