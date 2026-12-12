"""Prepare immutable CV-Bench test or BLINK val cohorts from the official Parquet files."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import io
import json
from pathlib import Path
import random
import re
import sys

import pyarrow.parquet as pq
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from image_mac.data import EXTERNAL

def materialize(path, data):
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f'Existing file differs: {path}')
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_bytes(data)
    tmp.replace(path)

def encode(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False) + '\n').encode()

def convert(row, bench, task, key):
    if not re.fullmatch(r'[a-zA-Z0-9_-]+',key):
        raise ValueError(f'Unexpected id: {key}')
    choices = [str(x).strip() for x in row['choices']]
    answer = str(row['answer']).strip().strip('()')
    if len(answer)!=1 or not 0 <= ord(answer)-65 < len(choices):
        raise ValueError(f'Invalid label for {key}')
    if len(set(x.casefold() for x in choices)) != len(choices):
        raise ValueError(f'Ambiguous choices for {key}')
    prompt = row['prompt'].strip()
    positions = [prompt.rfind(f'({chr(65+i)})') for i in range(len(choices))]
    if positions[0] < 0 or positions != sorted(positions):
        raise ValueError(f'Check option order in {key}: {positions}')
    normalized = ' '.join(prompt.casefold().split())
    for i, text in enumerate(choices):
        option = f'({chr(65+i)}) {text}'
        if ' '.join(option.casefold().split()) not in normalized:
            raise ValueError(f'Option text mismatch in {key}')
    fields = ['image'] if bench=='CV-Bench' else [f'image_{i}' for i in range(1,5)]
    blobs = {}
    for col in fields:
        if not row.get(col):continue
        raw = row[col]['bytes']
        with Image.open(io.BytesIO(raw)) as im:
            ext = im.format.lower()
            im.verify()
        filename = sha256(raw).hexdigest()+'.'+ext
        blobs[filename] = raw
    images = [sha256(row[k]['bytes']).hexdigest() for k in fields if row.get(k)]
    names = {n.split('.')[0]:n for n in blobs}
    if not images:raise ValueError(f'No image for {key}')
    item = dict(idx=key, images=[names[h] for h in images], dataset=bench, type='multi-choice',
                sub_task=task, question=row['question'].strip(), prompt=prompt,
                choices=choices, answer=choices[ord(answer)-65])
    return item, blobs

def prepare(bench, folder, root):
    files = sorted(folder.glob('test_?d.parquet' if bench=='CV-Bench' else '*/val-*.parquet'))
    if len(files)!=(2 if bench=='CV-Bench' else 14):raise ValueError('Missing source files')
    by_task = defaultdict(list)
    source_hashes = {}
    for f in files:
        source_hashes[str(f.relative_to(folder))]=sha256(f.read_bytes()).hexdigest()
        cols=['task','idx'] if bench=='CV-Bench' else ['idx']
        for i,row in enumerate(pq.read_table(f,columns=cols).to_pylist()):
            task = row['task'] if bench=='CV-Bench' else f.parent.name
            key = f'{f.stem}-{row["idx"]}' if bench=='CV-Bench' else str(row['idx'])
            by_task[task].append((f,i,task,key))
    rng=random.Random(42)
    tasks=sorted(by_task)
    if len(tasks)!=(4 if bench=='CV-Bench' else 14):raise ValueError('Check task names')
    rng.shuffle(tasks)
    selected, reserve = [], []
    for i,t in enumerate(tasks):
        group=by_task[t]
        rng.shuffle(group)
        n=100//len(tasks)+int(i<100%len(tasks))
        selected.extend(group[:n])
        reserve.extend(group[n:n+24])
    rng.shuffle(selected)
    rng.shuffle(reserve)
    keys={(f,i):(t,key) for f,i,t,key in selected+reserve}
    records={}
    for f in files:
        i=0
        for batch in pq.ParquetFile(f).iter_batches(batch_size=32):
            for j in range(batch.num_rows):
                if (f,i) in keys:
                    task,key=keys[f,i]
                    if key in records:raise ValueError(f'Duplicate key {key}')
                    records[key]=batch.slice(j,1).to_pylist()[0]
                i+=1
    rows=[];examples=[];images=set();questions=set();media={}
    for f,i,t,k in selected+reserve:
        if len(examples)==4:break
        r,blobs=convert(records[k],bench,t,k)
        if len(rows)<100:rows.append(r)
        elif r['question'] in questions or images.intersection(blobs):continue
        else:examples.append(r)
        images.update(blobs)
        questions.add(r['question'])
        media.update(blobs)
    if len(rows)!=100 or len(examples)!=4:raise ValueError('Incomplete cohort')
    manifest={}
    def put(name,raw):
        digest=sha256(raw).hexdigest()
        manifest[name]=dict(rfilename=name,blobId=digest,size=len(raw),lfs={'sha256':digest})
        materialize(root/name,raw)
    for name,raw in media.items():put(f'images/{bench}/images/{name}',raw)
    for split,items in [('evaluation',rows),('exploration',examples)]:
        put(f'data/{bench}/{split}/dataset.jsonl',b''.join(map(encode,items)))
    pinned=dict(revision=EXTERNAL[bench],sources=source_hashes,files=manifest,
                ids=[r['idx'] for r in rows],example_ids=[r['idx'] for r in examples])
    materialize(ROOT/'protocol'/f'{bench}.json',encode(pinned))
    materialize(root/'file-metadata.json',encode(dict(sha=EXTERNAL[bench],siblings=list(manifest.values()))))
    print(bench,Counter(r['sub_task'] for r in rows), Counter(len(r['images']) for r in rows))
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bench',choices=EXTERNAL)
    parser.add_argument('folder',type=Path)
    parser.add_argument('root',type=Path)
    args=parser.parse_args()
    prepare(args.bench,args.folder,args.root)
