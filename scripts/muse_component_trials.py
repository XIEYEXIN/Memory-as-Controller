"""Run paired single-component screens before selecting three complete HR-Bench arms."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
from itertools import product
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import time

DEFAULT = ('native', 'linear', 'original', 'vlm')
PROPOSALS = ('native','lanes','batch')
POLICIES = ('linear','anchor','weighted','geometric')
REVIEWS = (('original','vlm'),('grounded','vlm'),('grounded','jev'))
def name(cfg):
    return '-'.join(cfg)

def write(path, obj):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,indent=2))
    tmp.replace(path)

def metrics(folder):
    protocol=json.loads((folder/'protocol.json').read_text())
    ids=set(map(str,protocol['cohort']))
    rows=[json.loads(f.read_text()) for glob in ('sample-*.json','unscored-*.json') for f in folder.glob(glob)]
    if {str(r['sample_id']) for r in rows} != ids or len(rows)!=len(ids):
        raise ValueError(f'Incomplete cohort in {folder}')
    pools=valid=multi=mixed=grades=missing=duplicates=rounds=tools=0
    for sid in ids:
        for e in map(json.loads,gzip.open(folder/f'trace-{sid}.jsonl.gz','rt')):
            if e['event']=='selected':rounds+=1
            if e['event']!='pool':continue
            pools+=1
            calls=e['calls']
            valid+=len(calls)
            multi+=len(calls)>1
            n=sum(c['tool']=='ReturnAnswer' for c in calls)
            mixed+=0<n<len(calls)
            tools+=len({c['tool'] for c in calls if c['tool']!='ReturnAnswer'})
            duplicates+=e['checks'].count('duplicate')
            for g in e['grades']:
                grades+=len(g)
                missing+=sum(v is None for v in g.values())
    return dict(count=len(rows),correct=sum(bool(r.get('score')) for r in rows),
                errors=sum('score' not in r for r in rows),rounds=rounds,ordinary=pools,valid=valid,multi=multi,
                mixed=mixed,tool_families=tools,duplicates=duplicates,grades=grades,missing=missing)

def rank(m):
    # Accuracy first, then coverage of options at decision time, then economy.
    return (m['correct'], -m['errors'], m['mixed']/max(1,m['ordinary']),
            m['tool_families']/max(1,m['ordinary']), -m['rounds'])

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work',type=Path,required=True)
    parser.add_argument('--data',required=True)
    parser.add_argument('--full-root',type=Path,required=True)
    parser.add_argument('--url',required=True)
    parser.add_argument('--jev-url',required=True)
    parser.add_argument('--workers',type=int,default=2)
    a=parser.parse_args()
    a.work.mkdir(parents=True,exist_ok=True)
    lock=(a.work/'.schedule.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    def run(cfg,full=False):
        prop,dec,review,backend=cfg
        folder=(a.full_root/('v3-trial-'+name(cfg))) if full else (a.work/'development'/name(cfg))
        cmd=[sys.executable,'-m','image_mac.run','--mode','trial','--bench','HR_Bench','--offline-tools','--seed','42',
             '--data',a.data,'--url',a.url,'--out',str(folder),'--proposal',prop,'--decision',dec,'--review',review]
        if not full:cmd.append('--development')
        if backend=='jev':cmd.extend(['--jev-url',a.jev_url])
        log=a.work/(('full-' if full else 'dev-')+name(cfg)+'.log')
        with log.open('a') as f:
            for attempt in range(3):
                rc=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT).returncode
                if rc==0:break
                if attempt==2:raise RuntimeError(f'{name(cfg)} failed; see {log}')
                time.sleep(15)
        result=metrics(folder)
        write(folder/'component-metrics.json',result)
        print('complete',folder.name,result,flush=True)
        return result
    # Components compared one at a time on exactly the same eight images and balanced option positions.
    singles=list(dict.fromkeys([DEFAULT,*[(p,'linear','original','vlm') for p in PROPOSALS],
                  *[('native',d,'original','vlm') for d in POLICIES],
                  *[('native','linear',r,b) for r,b in REVIEWS]]))
    with ThreadPoolExecutor(a.workers) as pool:
        observed=dict(zip(singles,pool.map(run,singles)))
        def best(variants):return max(variants,key=lambda c:rank(observed[c]))
        def record():write(a.work/'development-summary.json',{name(c):v for c,v in observed.items()})
        record()
        # Independent component winners inform interaction tests. Keep one alternative proposal and a GPU JEV route.
        prop=best([(p,'linear','original','vlm') for p in PROPOSALS])[0]
        alt=best([(p,'linear','original','vlm') for p in PROPOSALS if p!=prop])[0]
        decision=best([('native',d,'original','vlm') for d in POLICIES])[1]
        review=best([('native','linear',r,'vlm') for r in ('original','grounded')])[2]
        interactions=list(dict.fromkeys([(prop,decision,review,'vlm'),(alt,decision,review,'vlm'),
                                          (prop,decision,'grounded','jev'),(alt,decision,'grounded','jev')]))
        pending=[c for c in interactions if c not in observed]
        observed.update(zip(pending,pool.map(run,pending)))
        record()
        first=best([c for c in observed if c!=DEFAULT and c[3]=='vlm'])
        second=best([c for c in observed if c!=DEFAULT and c[3]=='vlm' and c[0]!=first[0]])
        third=best([c for c in observed if c[3]=='jev'])
        finalists=[first,second,third]
        write(a.work/'finalists.json',[dict(config=c,development=observed[c]) for c in finalists])
        results=list(pool.map(lambda c:run(c,True),finalists))
        write(a.work/'final-results.json',{name(c):r for c,r in zip(finalists,results)})
if __name__=='__main__':main()
