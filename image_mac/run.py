"""Run MuSE's original execution loop with a seeded ReAct or MaC decision point."""
import argparse
import asyncio
import fcntl
import gzip
import hashlib
import json
import os
import re
from pathlib import Path
import tempfile

from agent.mm_agent import MultimodalAgent
from api.vision_utils import build_multimodal_message
from runner.runner import make_options, evaluate_answer, extract_answer
from runner.task_instructions import get_task_instruction
from .policies import PROPOSALS, REVIEWS, DECISIONS
from . import prompts
from .controller import ANSWER, Selector, feedback_history
from .data import REVISION,SPLITS,rows,metadata,verified,development_rows
from .wire import Wire,canonical,stable_seed

ROOT=Path(__file__).resolve().parents[1]
TOOLS=['ocr','solve_math_equation','web_search','localize_objects','zoom_in','calculator','crop','visualize_regions','estimate_region_depth','estimate_object_depth','get_image2images_similarity','get_image2texts_similarity','get_text2images_similarity']
OFFLINE = [name for name in TOOLS if name not in ('solve_math_equation', 'web_search')]
LOCAL=['crop','zoom_in','visualize_regions','calculator']

def question(row):
    q=(row.get('prompt') or row['question']).strip()
    if row.get('choices') and not row.get('prompt'):
        q+='\n\n'+'\n'.join(make_options(row['choices'])[2])
    return q+'\n\n'+get_task_instruction(row['type'])

def examples(root,bench,evaluation):
    files=metadata(root)
    def identities(row):
        return {files[f'images/{bench}/images/{im}']['blobId'] for im in row['images']}
    used_images=set().union(*(identities(row) for row in evaluation))
    used_questions={(row.get('question') or row['prompt']).strip() for row in evaluation}
    selected=[]
    for row in rows(root,bench,'exploration'):
        q=(row.get('question') or row['prompt']).strip()
        if q in used_questions or used_images.intersection(identities(row)):continue
        choices = row['choices']
        matches = [i for i, choice in enumerate(choices)
                   if str(choice).strip().casefold() == str(row['answer']).strip().casefold()]
        if len(matches) != 1:
            continue
        labels, _, options = make_options(choices)
        stem = q
        # Some official rows already embed the options. Render a single canonical list.
        stem = re.split(r'\n\s*(?:\(A\)|A[.)])\s+', stem, maxsplit=1)[0].strip()
        idx = matches[0]
        selected.append(stem + '\n' + '\n'.join(options)
                        + '\nCorrect answer: (' + labels[idx] + ') ' + str(choices[idx]))
        used_questions.add(q)
        used_images.update(identities(row))
        if len(selected)==4:return '\n\n'.join(selected)
    raise ValueError('Four separate exploration examples required')

class ImageAgent(MultimodalAgent):
    async def _call_llm(self,system_prompt,conversation_history,tools=None,tool_choice=None):
        history=conversation_history
        wire_history=feedback_history(history,self.selected) if self.mode!='react' else history
        messages=[dict(role='system',content=system_prompt)]
        mm_kwargs={}
        for msg in wire_history:
            if isinstance(msg['content'],list):
                content,params=build_multimodal_message(msg['content'],model_name=self.model_name)
                mm_kwargs.update(params)
                messages.append(dict(role=msg['role'],content=content))
            else:messages.append(msg)
        self.wire.mm_kwargs=mm_kwargs
        step=sum(m['role']=='tool' for m in history)
        self.turn+=1
        if step==0:self.original=messages[1]
        if self.mode == 'notool':
            reply, end = await self.wire.generation(
                [dict(role='system', content=prompts.FRESH), self.original], 0.1,
                stable_seed(self.decode_seed, self.sample, 'notool'), 10000, 'notool')
            if end != 'stop' or not reply.get('content'):
                raise ValueError(f'Incomplete no-tool reply: {end}')
            return {'answer': reply['content'], 'tool_calls': []}
        if self.mode=='react':
            msg,end=await self.wire.generation(messages,0.7 if self.paper else 0.1,
                stable_seed(self.decode_seed,self.sample,step,'react'),40000 if self.paper else 10000,'react',tools=tools)
            if end not in ('stop','tool_calls') or not (msg.get('content') or msg.get('tool_calls')):
                raise ValueError(f'Incomplete ReAct reply: {end}')
            self.wire.emit('react_action',functions=[t['function'] for t in msg.get('tool_calls') or []])
            return dict(answer=msg.get('content') or '',tool_calls=msg.get('tool_calls') or [])
        call,review=await self.selector.choose(history,messages,tools,step,self.max_iterations-step)
        self.wire.emit('selected',step=step,call=call,grades=review)
        if call['tool']==ANSWER:
            return dict(answer='Answer: '+call['args']['answer'],tool_calls=[])
        actions=call['args']['calls'] if call['tool']=='ToolGroup' else [call]
        functions=[dict(id=f'call_{step}_{i}',type='function',function=dict(name=a['tool'],arguments=canonical(a['args']))) for i,a in enumerate(actions)]
        self.selected.append((functions[-1]['id'],review))
        return dict(answer='',tool_calls=functions)
    def _call_tool(self,tool_name,arguments):
        result=super()._call_tool(tool_name,arguments)
        if isinstance(result,dict):
            feedback={k:v for k,v in result.items() if k not in ('output_image','output_video')}
            self.wire.emit('execution',tool=tool_name,feedback=feedback,returned_image=bool(result.get('output_image')))
        return result

def source_hash():
    files = [ROOT / 'config.py']
    for package in ('agent', 'api', 'image_mac', 'mm_memory', 'runner', 'tool'):
        files.extend((ROOT / package).rglob('*.py'))
    files.extend((ROOT / 'template').glob('*.jinja2'))
    digest = hashlib.sha256()
    for f in sorted(files):
        digest.update(f.relative_to(ROOT).as_posix().encode() + b'\0')
        digest.update(hashlib.sha256(f.read_bytes()).digest())
    return digest.hexdigest()


async def run(args):
    files=metadata(args.data)
    for split in ('evaluation','exploration'):
        name=f'data/{args.bench}/{split}/dataset.jsonl'
        if not verified(args.data/name,files[name]):raise ValueError('Frozen split differs: '+name)
    samples=rows(args.data,args.bench,'evaluation')
    if len(samples)!=SPLITS[args.bench]:raise ValueError('Unexpected split size')
    ids=[str(r['idx']) for r in samples]
    if len(ids)!=len(set(ids)):raise ValueError('Duplicate IDs in evaluation')
    qa=examples(args.data,args.bench,samples) if args.mode == 'v3-new' or (args.mode == 'trial' and args.review == 'original') else ''
    if args.development:
        samples=development_rows(args.data,args.bench,samples)
    tools = [] if args.mode == 'notool' else (LOCAL if args.local_tools else OFFLINE if args.offline_tools else TOOLS)
    if tools == TOOLS and not all(os.environ.get(k) for k in ('GOOGLE_SEARCH_API_KEY','WOLFRAM_ALPHA_API_KEYS')):
        raise ValueError('The 13-tool profile requires Serper and Wolfram Alpha keys')
    protocol=dict(upstream='ad1d6c7b209cd68f6336b884eb733856e836b173',data_revision=REVISION,
        dataset_sha256=hashlib.sha256((args.data/'data'/args.bench/'evaluation/dataset.jsonl').read_bytes()).hexdigest(),
        code_sha256=source_hash(),
        model=args.model,benchmark=args.bench,decode_seed=args.seed,profile='paper' if args.paper else 'aligned',
        tools=tools,localization=os.getenv('MUSE_LOCALIZER','hf-sam3') if 'localize_objects' in tools else None,max_iterations=20,mode=args.mode,backend='jev' if args.jev_url else 'vlm',examples_sha256=hashlib.sha256(qa.encode()).hexdigest(),
        parser='qwen3_coder_client' if args.client_parser else 'server',temperature={'notool':0.1,'react':0.7 if args.paper else 0.1,'v3-new':[0,1],'trial':0.5 if args.proposal=='batch' else [0,1]}[args.mode],budget=40000 if args.paper else 10000,thinking=False)
    if args.visual_s:
        protocol.update(backend=args.visual_s+'-image-s',visual_input='original_thumbnail_png_200704px',tool_review_backend='vlm')
    if args.mode == 'trial' or args.development:
        protocol.update(proposal=args.proposal, review=args.review, decision=args.decision,
                        split='balanced-exploration' if args.development else 'evaluation',
                        rendered_questions_sha256=hashlib.sha256(canonical([question(r) for r in samples]).encode()).hexdigest())
    if args.limit is not None:
        samples=samples[:args.limit]
    protocol['cohort']=[s['idx'] for s in samples]
    out=args.out.resolve()
    if args.limit is not None and args.limit<1:raise ValueError('limit must be positive')
    out.mkdir(parents=True,exist_ok=True)
    lock=(out/'.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    man=out/'protocol.json'
    if man.exists() and json.loads(man.read_text())!=protocol:raise ValueError('Output protocol mismatch')
    if not man.exists():
        tmp=man.with_suffix('.tmp');tmp.write_text(json.dumps(protocol,indent=2));tmp.replace(man)
    done=set()
    for f in out.glob('sample-*.json'):
        done.add(str(json.loads(f.read_text())['sample_id']))
    if args.mode in ('v3-new','trial'):
        done.update(str(json.loads(f.read_text())['sample_id']) for f in out.glob('unscored-*.json'))
    with tempfile.TemporaryDirectory(prefix='muse-eval-') as scratch:
        agent=ImageAgent(tool_bank=tools,model_name=args.model,base_url=args.url,api_keys=['local'],max_iterations=20,
            max_concurrent_per_key=1,memory_dir=scratch,system_template_dir=str(ROOT/'template'))
        parser=None
        if args.client_parser:
            from transformers import AutoTokenizer
            from vllm.tool_parsers.qwen3coder_tool_parser import Qwen3CoderToolParser
            parser=Qwen3CoderToolParser(AutoTokenizer.from_pretrained(args.client_parser,local_files_only=True))
        agent.mode=args.mode;agent.paper=args.paper;agent.decode_seed=args.seed
        for row in samples:
            sid=str(row['idx'])
            if sid in done:continue
            imgs=[args.data/'images'/args.bench/'images'/p for p in row['images']]
            if not all(verified(f,files[f.relative_to(args.data).as_posix()]) for f in imgs):raise FileNotFoundError(f'Missing image for {sid}; run image_mac.data --images')
            agent.turn=0;agent.selected=[];agent.sample=args.bench+':'+sid
            q=question(row)
            with tempfile.TemporaryDirectory(dir=scratch) as sample_dir, gzip.open(out/f'trace-{sid}.jsonl.gz','wt') as trace:
                agent.memory_dir=sample_dir
                def emit(event,**fields):
                    trace.write(json.dumps(dict(event=event,**fields),ensure_ascii=False)+'\n');trace.flush()
                wire=Wire(args.url,args.model,emit);agent.wire=wire;wire.parser=parser
                if args.visual_s and len(imgs)!=1:raise ValueError('Image-aware S requires exactly one original image')
                agent.selector=Selector(wire,args.mode,args.seed,agent.sample,q,make_options(row['choices'])[0],qa,args.jev_url,proposal=args.proposal,review=args.review,decision_policy=args.decision,option_text=dict(zip(make_options(row['choices'])[0],row['choices'])),visual_s=args.visual_s,visual_url=args.visual_url,image_path=imgs[0])
                try:
                    result=await agent.act(q,images=list(map(str,imgs)),return_history=True,verbose=False,task_metadata={'dataset_id':sid})
                    answer=result['response'];forced=False
                    if not result['success']:
                        if args.mode in ('v3-new','trial') and (
                            answer == 'Error calling LLM: No valid recovery action'
                            or re.fullmatch(r'Error calling LLM: absolute aspect ratio must be smaller than [0-9.]+, got [0-9.]+', answer)
                        ):
                            failure = out / f'unscored-{sid}.json'
                            tmp = failure.with_suffix('.tmp')
                            tmp.write_text(json.dumps(dict(sample_id=sid, termination=answer)))
                            tmp.replace(failure)
                            continue
                        if not answer.startswith('Maximum action iterations'):raise RuntimeError(answer)
                        if args.mode!='react':
                            last,end=await wire.generation([dict(role='system',content=prompts.FRESH),agent.original],0.1,
                                stable_seed(args.seed,agent.sample,'fresh'),10000,'fresh')
                            if end!='stop' or not last.get('content'):raise ValueError('Incomplete fresh answer')
                            answer=last['content'];forced=True
                    prediction=extract_answer(answer)
                    record=dict(sample_id=sid,answer=prediction,score=evaluate_answer(prediction,row['answer'],row['type'],row['choices']),
                                action_rounds=0 if args.mode=='notool' else agent.turn,forced=forced,termination='fresh' if forced else ('answer' if result['success'] else 'limit'))
                    tmp=out/f'.sample-{sid}.tmp';tmp.write_text(json.dumps(record));tmp.replace(out/f'sample-{sid}.json')
                    print(f"{args.bench} {args.mode} {sid} committed",flush=True)
                finally:
                    await wire.http.aclose()
        await agent.close()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bench',choices=SPLITS,required=True)
    p.add_argument('--mode',choices=['notool','react','v3-new','trial'],required=True)
    p.add_argument('--data',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--model',default='Qwen3.5-9B');p.add_argument('--url',default='http://127.0.0.1:8000/v1')
    p.add_argument('--seed',type=int,choices=(42,43,44),default=42)
    p.add_argument('--limit',type=int)
    profiles=p.add_mutually_exclusive_group()
    profiles.add_argument('--offline-tools', action='store_true',help='All eleven local tools; omit the two external services')
    profiles.add_argument('--local-tools',action='store_true',help='Four-tool diagnostic only')
    p.add_argument('--client-parser',type=Path,help='Use matching local vLLM Qwen3-Coder parser on a server without auto tool parsing');p.add_argument('--jev-url');p.add_argument('--paper',action='store_true',help='Use original ReAct T=0.7 and 40000 output budget')
    p.add_argument('--visual-s',choices=('qwen','visualjev'))
    p.add_argument('--visual-url',help='VisualJev thumbnail choice endpoint')
    p.add_argument('--development',action='store_true')
    p.add_argument('--proposal',choices=PROPOSALS,default='native')
    p.add_argument('--review',choices=REVIEWS,default='original')
    p.add_argument('--decision',choices=DECISIONS,default='linear')
    a=p.parse_args()
    if a.mode!='trial' and (a.jev_url or (a.proposal,a.review,a.decision)!=('native','original','linear')):p.error('Component experiments require --mode trial')
    if a.visual_s and (a.mode!='trial' or a.review!='grounded' or a.jev_url):p.error('Image-aware S requires grounded trial reviews and Qwen N/G')
    if bool(a.visual_url)!=(a.visual_s=='visualjev'):p.error('--visual-url must accompany --visual-s visualjev')
    if a.paper and a.mode!='react':p.error('--paper is the ReAct protocol')
    asyncio.run(run(a))
if __name__=='__main__':main()
