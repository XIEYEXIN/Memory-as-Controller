"""Fetch pinned MuSE evaluation files into a local dataset directory."""
import argparse
import json
from pathlib import Path
import hashlib
import time
from urllib.request import urlretrieve
from urllib.parse import quote
from concurrent.futures import ThreadPoolExecutor
from tempfile import NamedTemporaryFile

REVISION = 'a105b7a11cdf80f18951cb0349441b2b257e2b47'
BASE = f'https://huggingface.co/datasets/ShijianW01/MuSEAgent-Eval/resolve/{REVISION}'
SPLITS = {'VStar':96, 'HR_Bench':100, 'Zoom_Bench':311, 'MME_RealWorld_Lite':960}

EXTERNAL = {'CV-Bench':'bc284db50d036958861cb60cdd7b77612052ce0d',
            'BLINK':'a3666eb249237ba3d5eca8db21176cc47967e040'}
EXTERNAL.update({'MMStar': '5b581d485fcfbb0f4c8fc0440fc4ecea17fb4ba1750c6446fd20833070552e95', '3DSRBench': 'aca625c2131252f438eb258a97565e0c4f00b8b4dce28ace084981ec5202ef65', 'SEED-Bench-Image': '4465a3ddcc287d53fec8e41521e84d8971dbe4de82d04dab44cc462f271beea3', 'MMBench': '27a54ae2e8f54502361cc5a41ed5fc35f4253af74734b5593d7b1de545eb5656'})
MUSE_SPLITS = tuple(SPLITS)
SPLITS.update({bench:100 for bench in EXTERNAL})

def metadata(root, revision=REVISION):
    path=root/'file-metadata.json'
    if revision != REVISION and not path.exists():
        raise FileNotFoundError('Run scripts/prepare_image_cohorts.py first')
    if not path.exists():
        root.mkdir(parents=True,exist_ok=True)
        with NamedTemporaryFile(dir=root,delete=False) as temp:
            tmp=Path(temp.name)
        try:
            urlretrieve('https://huggingface.co/api/datasets/ShijianW01/MuSEAgent-Eval/revision/'+REVISION+'?blobs=true',tmp)
            if json.loads(tmp.read_text()).get('sha')!=REVISION:raise ValueError('Dataset revision mismatch')
            tmp.replace(path)
        finally:tmp.unlink(missing_ok=True)
    data=json.loads(path.read_text())
    if data['sha']!=revision:raise ValueError('Dataset revision mismatch')
    return {r['rfilename']:r for r in data['siblings']}

def verified(path, entry):
    if not path.is_file() or path.stat().st_size!=entry['size']:return False
    raw=path.read_bytes()
    if entry.get('lfs'):
        return hashlib.sha256(raw).hexdigest()==entry['lfs']['sha256']
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==entry['blobId']

def fetch(root, name, entries):
    target = root / name
    if verified(target, entries[name]):
        return target
    target.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        path = Path(tmp.name)
    try:
        for attempt in range(3):
            try:
                urlretrieve(BASE+'/'+quote(name), path)
                if not verified(path,entries[name]):raise IOError('Checksum mismatch: '+name)
                break
            except OSError:
                if attempt==2:raise
                time.sleep(1+attempt)
        path.replace(target)
    finally:
        path.unlink(missing_ok=True)
    return target

def rows(root, bench, split):
    return [json.loads(line) for line in (root/'data'/bench/split/'dataset.jsonl').read_text().splitlines() if line.strip()]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('--bench', choices=MUSE_SPLITS, nargs='+',default=list(MUSE_SPLITS))
    p.add_argument('--images', action='store_true')
    p.add_argument('--limit',type=int)
    a=p.parse_args()
    entries=metadata(a.root)
    for bench in a.bench:
        for split in ['evaluation','exploration']:
            fetch(a.root, f'data/{bench}/{split}/dataset.jsonl',entries)
        samples=rows(a.root,bench,'evaluation')
        if len(samples)!=SPLITS[bench]:
            raise ValueError(f'{bench}: unexpected evaluation split size {len(samples)}')
        if a.images:
            names=sorted({f'images/{bench}/images/{im}' for r in samples[:a.limit] for im in r['images']})
            with ThreadPoolExecutor(4) as pool:
                list(pool.map(lambda n:fetch(a.root,n,entries),names))
        print(f'{bench}: {len(samples)} evaluation rows',flush=True)
if __name__=='__main__':
    main()
