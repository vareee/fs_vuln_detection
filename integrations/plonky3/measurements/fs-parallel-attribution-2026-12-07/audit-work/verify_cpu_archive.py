"""recompute archived CPU attribution without requiring benchmark executables or sampler libraries"""

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path

from cpu_classification import classify, inclusive_paths
from symbol_helpers import mapped_address, read_maps, require

DIMENSIONS = ('backend', 'field', 'scenario', 'mode', 'phase', 'log_height', 'max_log_arity',
              'log_blowup', 'log_final_poly_len', 'num_queries')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def near(actual, expected, context):
    require(abs(float(actual)-expected) <= max(1e-8, abs(expected)*1e-12), 'numeric mismatch: '+context)


def archive_file(root, recorded):
    path = Path(recorded)
    if not path.is_absolute():
        candidate = (root/path).resolve()
        require(candidate.is_relative_to(root), 'archive path escapes root')
        if candidate.is_file():
            return candidate
    candidates = [p for p in root.rglob(path.name) if p.is_file()]
    require(len(candidates) == 1, 'cannot uniquely locate archived file: '+str(path))
    return candidates[0]


def csv_rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data',type=Path)
    parser.add_argument('--manifest',type=Path,required=True)
    parser.add_argument('--analysis',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    root=args.data.resolve(); analysis=args.analysis.resolve(); output=args.output.resolve()
    require(not output.exists(),'output already exists')
    manifest_path=args.manifest.resolve()
    manifest=json.loads(manifest_path.read_text())
    validation=json.loads((analysis/'validation.json').read_text())
    require(validation['valid'] and not validation['depth_truncation_explicitly_allowed'],'analysis was not a strict accepted run')
    require(digest(manifest_path)==validation['manifest_sha256'],'manifest changed')
    require(digest(Path(__file__).with_name('cpu_classification.py'))==validation['scripts_sha256']['cpu_classification.py'],'classifier version differs')
    require(manifest.get('complete') is True or 'finished_utc' in manifest,'collection incomplete')
    runs={r['name']:r for r in manifest['runs']}
    require(len(runs)==len(manifest['runs']),'duplicate run names')
    saved={r['run']:r for r in validation['runs']}
    require(set(saved)==set(runs),'analysis/manifest run mismatch')
    with gzip.open(analysis/'symbols.json.gz','rt') as f:
        symbols=json.load(f)
    require(symbols['modules_sha256']==validation['modules_sha256'],'symbol module hashes disagree')
    require('elf_info' in symbols,'ELF mapping metadata missing; regenerate analysis with the updated resolver')
    raw={}; hashes={}
    for name, run in runs.items():
        p=archive_file(root,run.get('raw',name+'.jsonl'))
        records=[json.loads(line) for line in p.read_text().splitlines()]
        header=records[0]; samples=[r for r in records if r['kind']=='sample']
        threads=[r for r in records if r['kind']=='thread']; windows=[r for r in records if r['kind']=='window']
        require(header['kind']=='metadata' and header['valid'],'invalid raw sampler header')
        require(all(header.get(k,0)==0 for k in ('overflow','unexpected_signal','foreign_signal','unclosed_window')),'sampler rejected profile')
        require(header['sample_count']==len(samples)==saved[name]['samples'],'raw sample count mismatch')
        require(header['window_count']==len(windows)==saved[name]['windows'],'raw window count mismatch')
        require(header['thread_count']==len(threads)==saved[name]['threads'],'raw thread count mismatch')
        cursor=0
        for i,w in enumerate(windows):
            require(w['window']==i and w['begin']==cursor and w['begin']<=w['end']<=len(samples),'invalid window boundaries')
            require(all(s['window']==i for s in samples[w['begin']:w['end']]),'sample outside declared window')
            cursor=w['end']
            require(len(w['thread_cpu_ns'])==len(threads) and all(t>=0 for t in w['thread_cpu_ns']),'invalid thread CPU accounting')
        require(cursor==len(samples),'unassigned samples')
        require(all(s['stop_reason'] not in ('depth','stack') and 1<=len(s['frames'])<=header['frame_limit'] for s in samples),'invalid or truncated sample')
        require(header['owner_tid']==threads[0]['tid'],'owner mismatch')
        require({t['thread'] for t in threads}==set(range(len(threads))),'thread indices mismatch')
        require(len({t['tid'] for t in threads})==len(threads),'duplicate thread IDs')
        require(all(s['thread'] in range(len(threads)) for s in samples),'unknown sampled thread')
        for t in threads:
            own=[s for s in samples if s['thread']==t['thread']]
            require(t['samples']==len(own),'thread samples mismatch')
            require(t['timer_overruns']==sum(s['timer_overrun'] for s in own),'thread overruns mismatch')
        require(header['profiled_cpu_ns']==sum(w['cpu_ns'] for w in windows)==saved[name]['cpu_ns'],'CPU sum mismatch')
        require(header['profiled_wall_ns']==sum(w['wall_ns'] for w in windows)==saved[name]['wall_ns'],'wall sum mismatch')
        require(header['timer_overruns']==sum(t['timer_overruns'] for t in threads),'overrun sum mismatch')
        require(header['pending_discarded']==sum(t['pending_discarded'] for t in threads),'pending sum mismatch')
        before=archive_file(root,str(run.get('raw',name+'.jsonl'))+'.maps.before')
        after=archive_file(root,str(run.get('raw',name+'.jsonl'))+'.maps.after')
        mappings=read_maps(before)
        require(mappings==read_maps(after),'module maps changed during collection')
        expected_hashes={Path(n).name:h for n,h in saved[name]['raw_sha256'].items()}
        for file in [p,before,after]:
            require(digest(file)==expected_hashes[file.name],'raw evidence hash mismatch: '+file.name)
            hashes[str(file.relative_to(root))]=digest(file)
        raw[name]=dict(samples=samples,threads=threads,windows=windows,mappings=mappings)
    count=defaultdict(Counter); weighted=defaultdict(Counter); by_thread=defaultdict(lambda:defaultdict(Counter)); paths=defaultdict(Counter)
    cursors=Counter()
    with gzip.open(analysis/'resolved.jsonl.gz','rt') as f:
        for line in f:
            r=json.loads(line);name=r['run']; require(name in raw,'unknown resolved run')
            index=cursors[name]; require(r['sample']==index,'resolved sample ordering mismatch')
            require(index<len(raw[name]['samples']),'too many resolved samples')
            sample=raw[name]['samples'][index];cursors[name]+=1
            for key in ('thread','window','timer_overrun','stop_reason'):
                require(r[key]==sample[key],'resolved/raw sample metadata mismatch')
            frames=[]
            for i,pc_raw in enumerate(sample['frames']):
                pc=int(pc_raw,16)-(i!=0)
                candidates=[m for m in raw[name]['mappings'] if m[0]<=pc<m[1]]
                require(len(candidates)<=1,'overlapping module maps')
                if candidates:
                    start,_,offset,module=candidates[0]
                    address=mapped_address(pc,start,offset,symbols['elf_info'][module])
                    entries=symbols['symbols'][module][hex(address)]
                else:
                    module='[unmapped]';address=pc;entries=[{'function':'[unmapped]','location':'??:0'}]
                frames.extend(dict(entry,module=module,address=hex(address)) for entry in entries)
            require(frames==r['frames'],'saved symbol resolution does not match archived raw addresses/maps/symbol table')
            classification=classify(frames,runs[name].get('binary',manifest.get('binary')))
            require(all(r[k]==v for k,v in classification.items()),'saved classification differs')
            inc=inclusive_paths(frames);require(inc==r['inclusive'],'inclusive classification mismatch')
            bucket=classification['bucket'];count[name][bucket]+=1;weighted[name][bucket]+=1+sample['timer_overrun'];by_thread[name][sample['thread']][bucket]+=1
            paths[name].update(k for k,v in inc.items() if v)
    require(all(cursors[n]==len(v['samples']) for n,v in raw.items()),'missing resolved samples')
    actual_rows=csv_rows(analysis/'per_run_buckets.csv')
    require({(r['run'],r['bucket']) for r in actual_rows}=={(n,b) for n,c in count.items() for b in c},'per-run bucket set mismatch')
    require(len(actual_rows)==sum(len(c) for c in count.values()),'duplicate per-run rows')
    for r in actual_rows:
        n,b=r['run'],r['bucket'];total=sum(count[n].values());wt=sum(weighted[n].values())
        require(int(r['samples'])==count[n][b] and int(r['total_samples'])==total,'bucket count mismatch')
        require(int(r['overrun_weighted_hits'])==weighted[n][b] and int(r['overrun_weighted_total'])==wt,'weighted bucket mismatch')
        near(r['percent'],100*count[n][b]/total,'per-run share');near(r['overrun_weighted_percent'],100*weighted[n][b]/wt,'weighted share')
    thread_rows=csv_rows(analysis/'threads.csv')
    require(len(thread_rows)==sum(len(r['threads']) for r in raw.values()),'thread row count mismatch')
    thread_seen=set()
    for r in thread_rows:
        name=r['run'];tid=int(r['thread']);require((name,tid) not in thread_seen,'duplicate thread row');thread_seen.add((name,tid))
        data=raw[name];t=next(t for t in data['threads'] if t['thread']==tid)
        cpu=sum(w['thread_cpu_ns'][tid] for w in data['windows']);hits=sum(by_thread[name][tid].values())
        require(int(r['tid'])==t['tid'] and int(r['samples'])==hits and int(r['thread_cpu_ns'])==cpu,'thread row mismatch')
        require(json.loads(r['buckets_json'])==dict(by_thread[name][tid]),'thread buckets mismatch')
        if cpu: near(r['samples_per_cpu_second'],hits*1e9/cpu,'thread sample rate')
    normalized={};unsampled={}
    for name,data in raw.items():
        estimate=Counter();missing=0
        for t in data['threads']:
            tid=t['thread'];cpu=sum(w['thread_cpu_ns'][tid] for w in data['windows']);hits=sum(by_thread[name][tid].values())
            if hits:
                for bucket,n in by_thread[name][tid].items(): estimate[bucket]+=cpu*n/hits
            else: missing+=cpu
        estimate['unsampled_thread_cpu']+=missing
        total=sum(sum(w['thread_cpu_ns']) for w in data['windows'])
        near(sum(estimate.values()),total,'normalized CPU sum')
        normalized[name]=(estimate,total);unsampled[name]=missing
        require(missing==saved[name]['cpu_ns_without_samples'],'unsampled CPU mismatch')
    rows=csv_rows(analysis/'thread_normalized_cpu.csv')
    require({(r['run'],r['bucket']) for r in rows}=={(n,b) for n,(c,_) in normalized.items() for b in c},'normalized bucket set mismatch')
    require(len(rows)==sum(len(c) for c,_ in normalized.values()),'duplicate normalized rows')
    for r in rows:
        n,b=r['run'],r['bucket'];est,total=normalized[n];windows=len(raw[n]['windows'])
        near(r['estimated_cpu_ns'],est[b],'estimated CPU');near(r['percent'],100*est[b]/total,'estimated CPU share')
        near(r['estimated_cpu_ns_per_window'],est[b]/windows,'CPU per window')
        require(int(r['windows'])==windows and int(r['observed_thread_cpu_ns'])==total,'observed CPU mismatch')
    grouped=defaultdict(list)
    for n,r in runs.items(): grouped[tuple(r.get(k,manifest.get(k)) for k in DIMENSIONS)].append(n)
    expected={}
    for case,names in grouped.items():
        c=Counter();w=Counter()
        for n in names: c.update(count[n]);w.update(weighted[n])
        total=sum(c.values());wt=sum(w.values())
        for b,hits in c.items():
            shares=[100*count[n][b]/sum(count[n].values()) for n in names]
            expected[(tuple('' if v is None else str(v) for v in case),b)]=(len(names),hits,total,100*hits/total,min(shares),max(shares),100*w[b]/wt)
    rows=csv_rows(analysis/'buckets.csv')
    require(len(rows)==len(expected),'aggregate row count mismatch')
    seen=set()
    for r in rows:
        key=(tuple(r[k] for k in DIMENSIONS),r['bucket']);require(key in expected and key not in seen,'unexpected/duplicate aggregate row');seen.add(key)
        v=expected[key]
        for k,value in zip(('processes','samples','total_samples'),v[:3]): require(int(r[k])==value,'aggregate count mismatch')
        for k,value in zip(('percent','process_min_percent','process_max_percent','overrun_weighted_percent'),v[3:]): near(r[k],value,'aggregate '+k)
    incrows=csv_rows(analysis/'inclusive_paths.csv')
    require({(r['run'],r['path']) for r in incrows}=={(n,p) for n,c in paths.items() for p in c},'inclusive path set mismatch')
    require(len(incrows)==sum(len(c) for c in paths.values()),'duplicate inclusive rows')
    for r in incrows:
        n,p=r['run'],r['path'];require(int(r['samples'])==paths[n][p],'inclusive count mismatch');near(r['percent'],100*paths[n][p]/sum(count[n].values()),'inclusive share')
    result={'valid':True,'runs':len(runs),'cases':len(grouped),'samples':sum(cursors.values()),'no_executables_or_sampler_libraries_opened':True,
        'raw_samples_mapped_to_saved_symbols':True,'buckets_and_normalized_cpu_independently_recomputed':True,
        'manifest_sha256':digest(manifest_path),'analysis_validation_sha256':digest(analysis/'validation.json'),
        'resolved_sha256':digest(analysis/'resolved.jsonl.gz'),'symbols_sha256':digest(analysis/'symbols.json.gz'),'raw_files_sha256':hashes,
        'limitation':'verifies the archived address/map/symbol evidence; fresh DWARF resolution requires the original recorded executable/library bytes'}
    output.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps({k:result[k] for k in ('valid','runs','cases','samples','no_executables_or_sampler_libraries_opened')}))


if __name__=='__main__':
    main()
