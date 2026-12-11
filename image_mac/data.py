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

def metadata(root):
    path=root/'file-metadata.json'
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
    if data['sha']!=REVISION:raise ValueError('Dataset revision mismatch')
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
    p.add_argument('--bench', choices=SPLITS, nargs='+',default=list(SPLITS))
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


def development_rows(root, bench, evaluation, size=8):
    """Select disjoint exploration images; reserve the four original rubric examples."""
    import random
    entries = metadata(root)
    def keys(row):
        return {entries[f'images/{bench}/images/{im}']['blobId'] for im in row['images']}
    seen = set().union(*(keys(row) for row in evaluation))
    questions = {row['question'].strip() for row in evaluation}
    candidates = []
    for row in rows(root, bench, 'exploration'):
        stem = row['question'].strip()
        choices = row['choices']
        matches = [i for i, opt in enumerate(choices) if opt.strip().casefold() == row['answer'].strip().casefold()]
        if stem in questions or keys(row) & seen or len(matches) != 1:
            continue
        questions.add(stem)
        seen.update(keys(row))
        candidates.append(row)
    eligible = [r for r in candidates[4:] if len(r['choices']) == 4 and not r.get('prompt')]
    rng = random.Random(42)
    picked = rng.sample(eligible, size)
    placements = list(range(4)) * (size // 4)
    rng.shuffle(placements)
    result = []
    for row, position in zip(picked, placements):
        choices = list(row['choices'])
        correct = next(i for i, opt in enumerate(choices) if opt.strip().casefold() == row['answer'].strip().casefold())
        # Rotate the entire list to retain cyclic order. Original evaluation is read verbatim.
        offset = (correct - position) % 4
        result.append(dict(row, choices=choices[offset:] + choices[:offset]))
    return result
