"""Compare ordinary decisions without executing counterfactual tools or changing histories."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from image_mac.policies import DECISIONS,decision
from image_mac.data import rows

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('results',type=Path)
    p.add_argument('data',type=Path)
    a=p.parse_args()
    gold={}
    for r in rows(a.data,'HR_Bench','evaluation'):
        options=[i for i,c in enumerate(r['choices']) if c.strip().casefold()==r['answer'].strip().casefold()]
        assert len(options)==1
        gold[str(r['idx'])]=chr(65+options[0])
    totals={k:Counter() for k in DECISIONS}
    seen=set()
    for folder in sorted(a.results.glob('v3-new*')):
        for f in folder.glob('sample-*.json'):
            sid=str(json.loads(f.read_text())['sample_id'])
            assert sid not in seen
            seen.add(sid)
            for e in map(json.loads,gzip.open(folder/f'trace-{sid}.jsonl.gz','rt')):
                if e['event']!='pool' or not e['calls']:continue
                for k,c in totals.items():
                    scores,ix=decision(e['calls'],e['base'],e['grades'],k)
                    if k=='linear':assert ix==e['initial'] and scores==e['combined']
                    pick=e['calls'][ix]
                    c['rounds']+=1
                    c['change']+=ix!=e['initial']
                    c['picked_answer']+=pick['tool']=='ReturnAnswer'
                    c['picked_gold']+=pick['tool']=='ReturnAnswer' and pick['args']['answer']==gold[sid]
    assert seen==set(gold)
    print(json.dumps(totals,indent=2))
if __name__=='__main__':main()
