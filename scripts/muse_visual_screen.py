"""Extend a completed MuSE component screen with paired image-aware answer reviewers."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
from pathlib import Path
import subprocess
import sys
import time

from muse_component_trials import DEFAULT, metrics, name, write

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('work','old-source','visual-source','data','full-root'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--urls',nargs=2,required=True)
    p.add_argument('--jev-url',required=True)
    p.add_argument('--visual-url',required=True)
    a=p.parse_args()
    def wait_for_existing_writer(folder):
        lock_file=folder/'.lock'
        if not lock_file.exists():return
        with lock_file.open('a') as handle:
            fcntl.flock(handle,fcntl.LOCK_EX)
            fcntl.flock(handle,fcntl.LOCK_UN)
    def run(cfg,slot,full=False):
        prop,decision,review,backend=cfg
        d=(a.full_root/('v3-trial-'+name(cfg))) if full else a.work/'development'/name(cfg)
        wait_for_existing_writer(d)
        try:
            result=metrics(d)
        except (ValueError,FileNotFoundError):
            flags=['--mode','trial','--offline-tools','--bench','HR_Bench','--seed','42','--data',str(a.data),
                   '--url',a.urls[slot%2],'--out',str(d),'--proposal',prop,'--decision',decision,'--review',review]
            source=a.old_source
            if not full:flags+=['--development']
            if backend=='jev':flags+=['--jev-url',a.jev_url]
            if backend in ('visualjev-image-s','qwen-image-s'):
                source=a.visual_source
                flags+=['--visual-s',backend.removesuffix('-image-s')]
                if backend=='visualjev-image-s':flags+=['--visual-url',a.visual_url]
            if decision=='typecenter':source=a.work/'source-calibration'
            log=a.work/(('dev-' if not full else 'full-')+name(cfg)+'.log')
            for trial in range(3):
                with log.open('a') as f:
                    rc=subprocess.run([sys.executable,'-m','image_mac.run',*flags],cwd=source,stdout=f,stderr=subprocess.STDOUT).returncode
                if rc==0:break
                if trial==2:raise RuntimeError(f'{name(cfg)} failed; see {log}')
                time.sleep(20)
            result=metrics(d)
        write(d/'component-metrics.json',result)
        return result

    observed={tuple(k.split('-')):v for k,v in json.loads((a.work/'development-summary.json').read_text()).items() if len(k.split('-'))==4}
    # This cross was already running when the screening matrix was extended.
    cross=('batch','linear','grounded','jev')
    observed[cross]=run(cross,0)
    extra=[('batch','linear','grounded','vlm'),('batch','linear','grounded','qwen-image-s'),('batch','linear','grounded','visualjev-image-s')]
    with ThreadPoolExecutor(2) as pool:
        extra.extend([('batch','typecenter','original','vlm'),('batch','typecenter','grounded','jev')])
        # Keep the image-aware arms isolated by protocol and compare them against the same grounded text arm.
        for cfg,result in zip(extra,pool.map(run,extra,[i%2 for i in range(len(extra))])):observed[cfg]=result
        write(a.work/'development-summary.json',{name(k):v for k,v in observed.items()})
        decision_replay=json.loads((a.work/'decision-replay.json').read_text())
        def eligible(cfg):
            # A formula that changed zero choices in the frozen screen adds no tested mechanism on its own.
            return cfg!=DEFAULT and not (cfg[0]=='native' and cfg[2:] ==('original','vlm') and not decision_replay.get(cfg[1], {'change':1})['change'])
        def rank(cfg):
            m=observed[cfg];n=max(1,m['ordinary'])
            return m['correct'],-m['errors'],-m['rounds']/m['count'],m['mixed']/n,m['valid']/n
        self_arms=[c for c in observed if eligible(c) and c[3] in ('vlm','qwen-image-s')]
        first=max(self_arms,key=rank)
        second=max((c for c in self_arms if c[0]!=first[0] or c[2:]!=first[2:]),key=rank)
        third=max((c for c in observed if c[3] in ('jev','visualjev-image-s')),key=rank)
        final=[first,second,third]
        write(a.work/'finalists.json',[dict(config=c,development=observed[c]) for c in final])
        fs=[pool.submit(run,c,i,True) for i,c in enumerate(final[:2])]
        results=[f.result() for f in fs]
        results.append(run(third,0,True))
    write(a.work/'final-results.json',{name(c):r for c,r in zip(final,results)})

if __name__=='__main__':main()
