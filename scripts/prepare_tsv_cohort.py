from pathlib import Path
import re,hashlib,io,json,base64,random,csv,collections
from PIL import Image
csv.field_size_limit(100000000)
import argparse
protocol=Path(__file__).resolve().parents[1]/'protocol'
targets={'MMStar':'MMStar','3DSRBench':'3DSRBench','SEED-Bench-Image':'SEEDBench_IMG','MMBench':'MMBench_DEV_EN_V11'}
def sha(data):return hashlib.sha256(data).hexdigest()
def enc(x):return (json.dumps(x,sort_keys=True,ensure_ascii=False)+'\n').encode()
def save(p,data):
 p=Path(p)
 if p.exists():
  assert p.read_bytes()==data,p
  return
 p.parent.mkdir(parents=True,exist_ok=True)
 tmp=p.with_suffix('.tmp')
 tmp.write_bytes(data);tmp.replace(p)
def prep(b,t):
 path=raw_dir/(t+'.tsv')
 expected=json.loads((protocol/(b+'.json')).read_text())
 url,md5=expected['source'],expected['md5']
 h=hashlib.sha256();m=hashlib.md5()
 with path.open('rb') as f:
  for block in iter(lambda:f.read(1024*1024),b''):h.update(block);m.update(block)
 assert m.hexdigest()==md5
 rev=h.hexdigest();assert rev==expected['revision'];rows=[];refs={};discard=[]
 with path.open(encoding='utf-8-sig',newline='') as f:
  for r in csv.DictReader(f,delimiter='\t'):
   idx=r['index']
   im=r.pop('image')
   refs[idx]=idx if len(im)>32 else refs[im]
   if b=='3DSRBench' and '-' in r['qid']:continue
   if b=='MMBench' and int(idx)>=1000000:continue
   ch=[r[k].strip() for k in 'ABCD' if r[k].strip()]
   if len(ch)<2 or not r['answer'] in list('ABCD'[:len(ch)]) or not all(r[k].strip() for k in 'ABCD'[:len(ch)]) or len(set(x.casefold() for x in ch))<len(ch):
    discard.append(idx);continue
   q=r['question'].strip()
   if r.get('hint','').strip():q=r['hint'].strip()+'\n\n'+q
   assert q and re.fullmatch('[0-9]+',idx)
   rows.append(dict(idx=idx,question=q,choices=ch,answer=r[r['answer']].strip(),sub_task=r['category'],type='multi-choice',dataset=b,ref=refs[idx],source_id=r.get('qid',idx)))
 rng=random.Random(42);rng.shuffle(rows)
 # Draw the same random sample once and keep the original order of options.
 selected=[];imgs=set();stems=set();examples=[]
 for r in rows:
  if r['ref'] in imgs:continue
  if len(selected)<100:selected.append(r)
  elif r['question'] not in stems:examples.append(r)
  else:continue
  imgs.add(r['ref']);stems.add(r['question'])
  if len(examples)==4:break
 assert len(selected)==100 and len(examples)==4,(b,len(stems),len(examples))
 manifest={};names={}
 def put(name,data):
  digest=sha(data)
  manifest[name]=dict(rfilename=name,size=len(data),blobId=digest,lfs={'sha256':digest})
  save(root/b/name,data)
 with path.open(encoding='utf-8-sig',newline='') as f:
  for r in csv.DictReader(f,delimiter='\t'):
   if r['index'] not in imgs:continue
   raw=base64.b64decode(r['image'],validate=True)
   with Image.open(io.BytesIO(raw)) as pic:
    name=sha(raw)+'.'+pic.format.lower()
    pic.verify()
   put(f'images/{b}/images/{name}',raw);names[r['index']]=name
 for r in selected+examples:r['images']=[names[r.pop('ref')]]
 assert not set(r['images'][0] for r in selected)&set(r['images'][0] for r in examples)
 for split,items in [('evaluation',selected),('exploration',examples)]:put(f'data/{b}/{split}/dataset.jsonl',b''.join(map(enc,items)))
 ids=[x['idx'] for x in selected]
 pinned=dict(revision=rev,files=manifest,ids=ids,example_ids=[x['idx'] for x in examples],source=url,md5=md5,excluded_malformed=discard,eligible=len(rows))
 assert pinned==expected, 'Cohort differs from frozen protocol'
 save(root/b/'file-metadata.json',enc(dict(sha=rev,siblings=list(manifest.values()))))
 print(b,len(rows),len(discard),len(set(names.values())),collections.Counter(x['sub_task'] for x in selected),flush=True)
 return rev

if __name__=='__main__':
 parser=argparse.ArgumentParser(description='Reproduce one fixed cohort from a local VLMEvalKit TSV.')
 parser.add_argument('bench',choices=targets)
 parser.add_argument('raw',type=Path)
 parser.add_argument('root',type=Path)
 args=parser.parse_args()
 root,raw_dir=args.root,args.raw
 prep(args.bench,targets[args.bench])
