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
from . import prompts, ordered, react_json
from .review_history import execution_status
from .controller import ANSWER, Selector, feedback_history
from .data import REVISION,SPLITS,rows,metadata,verified,EXTERNAL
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
    files=metadata(root,EXTERNAL.get(bench,REVISION))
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

REACT_FAILURE = ("The previous action failed because the response reached the generation length limit. "
                 "No tool was executed and no observation was produced. "
                 "Choose the next action using the existing evidence. Keep your response concise.")

class ImageAgent(MultimodalAgent):
    async def fresh_no_tool(self):
        self.wire.mm_kwargs = self.original_mm_kwargs
        return await self.wire.generation(
            [dict(role='system', content=prompts.FRESH), self.original], 0.1,
            stable_seed(self.decode_seed, self.sample, 'notool'), 10000, 'notool')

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
        if self.mode=='react':
            step += sum(m.get('role') == 'user' and m.get('content') in (REACT_FAILURE, react_json.INVALID) for m in history)
        if step == 0:
            self.original = messages[1]
            self.original_mm_kwargs = mm_kwargs.copy()
        if self.mode == 'notool':
            reply, end = await self.fresh_no_tool()
            if end != 'stop' or not reply.get('content'):
                raise ValueError(f'Incomplete no-tool reply: {end}')
            return {'answer': reply['content'], 'tool_calls': []}
        json_turn = self.mode == 'react' and getattr(self, 'schema_last', False)
        if getattr(self, 'schema_last', False):
            messages = ordered.ordered_context(messages)
            if self.mode == 'react':
                messages = react_json.planner_messages(messages, tools)
        if self.mode=='react':
            msg,end=await self.wire.generation(messages,0.7 if self.paper else 0.1,
                stable_seed(self.decode_seed,self.sample,step,'react'),40000 if self.paper else 10000,'react',tools=None if json_turn else tools)
            if end == 'length':
                self.wire.emit('react_truncated', step=step, feedback=REACT_FAILURE, executed=False)
                return dict(retry_feedback=REACT_FAILURE)
            if json_turn:
                if end not in ('stop','tool_calls'):
                    raise ValueError(f'Incomplete ReAct reply: {end}')
                try:
                    reply = react_json.parse_reply(msg,tools,self.selector.letters,step)
                except (ValueError, RecursionError) as exc:
                    self.wire.emit('react_invalid',step=step,error=str(exc)[:180],executed=False)
                    return dict(retry_feedback=react_json.INVALID)
                self.wire.emit('react_action',functions=[t['function'] for t in reply['tool_calls']])
                return reply
            if len(msg.get('tool_calls') or []) > self.max_iterations-step:
                msg = dict(msg, tool_calls=msg['tool_calls'][:self.max_iterations-step])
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
        return dict(answer=self.selector.selected_text,tool_calls=functions)
    def _call_tool(self,tool_name,arguments):
        result=super()._call_tool(tool_name,arguments)
        if self.mode=='v3-lanes':
            self.selector.statuses.append(execution_status(result))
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
    schema_last = getattr(args, 'schema_last', False)
    history_tokenizer = None
    history_digest = None
    if getattr(args, 'history_tokenizer', None) is not None:
        if not schema_last or args.mode != 'v3-lanes':
            raise ValueError('History ablation requires --mode v3-lanes --schema-last')
        from transformers import AutoTokenizer
        history_tokenizer = AutoTokenizer.from_pretrained(args.history_tokenizer, local_files_only=True)
        history_digest = hashlib.sha256(history_tokenizer.backend_tokenizer.to_str().encode()).hexdigest()
    if schema_last:
        if args.mode not in ('react','v3-lanes'):
            raise ValueError('--schema-last supports react and v3-lanes only')
    if schema_last and args.mode == 'v3-lanes':
        probe = Wire(args.url,args.model,lambda *args, **kwargs: None)
        try:
            await probe.verify_ordered_template()
        finally:
            await probe.http.aclose()
    revision = EXTERNAL.get(args.bench, REVISION)
    files=metadata(args.data,revision)
    for split in ('evaluation','exploration'):
        name=f'data/{args.bench}/{split}/dataset.jsonl'
        if not verified(args.data/name,files[name]):raise ValueError('Frozen split differs: '+name)
    samples=rows(args.data,args.bench,'evaluation')
    if args.bench in EXTERNAL:
        protocol_file = ROOT/'protocol'/f'{args.bench}.json'
        pinned = json.loads(protocol_file.read_text())
        if pinned['revision'] != revision or pinned['files'] != files:
            raise ValueError('External cohort manifest mismatch')
    if len(samples)!=SPLITS[args.bench]:raise ValueError('Unexpected split size')
    ids=[str(r['idx']) for r in samples]
    if len(ids)!=len(set(ids)):raise ValueError('Duplicate IDs in evaluation')
    qa=examples(args.data,args.bench,samples) if args.mode in ('v3-new','v3-lanes') else ''
    tools = [] if args.mode == 'notool' else (LOCAL if args.local_tools else OFFLINE if args.offline_tools else TOOLS)
    if tools == TOOLS and not all(os.environ.get(k) for k in ('GOOGLE_SEARCH_API_KEY','WOLFRAM_ALPHA_API_KEYS')):
        raise ValueError('The 13-tool profile requires Serper and Wolfram Alpha keys')
    protocol=dict(upstream='ad1d6c7b209cd68f6336b884eb733856e836b173',data_revision=revision,
        dataset_sha256=hashlib.sha256((args.data/'data'/args.bench/'evaluation/dataset.jsonl').read_bytes()).hexdigest(),
        code_sha256=source_hash(),
        model=args.model,benchmark=args.bench,decode_seed=args.seed,profile='paper' if args.paper else 'aligned',
        tools=tools,localization=os.getenv('MUSE_LOCALIZER','hf-sam3') if 'localize_objects' in tools else None,max_iterations=20,mode=args.mode,backend='vlm',examples_sha256=hashlib.sha256(qa.encode()).hexdigest(),
        parser='qwen3_coder_client' if args.client_parser else 'server',temperature={'notool':0.1,'react':0.7 if args.paper else 0.1,'v3-new':[0,1],'v3-lanes':[0,1]}[args.mode],budget=40000 if args.paper else 10000,thinking=False)
    if schema_last:
        protocol['profile'] += '/schema-last'
        if args.mode == 'react':
            protocol['profile'] += '/single-json'
            protocol.update(parser='single_json',on_invalid='failed_step_feedback')
    if history_tokenizer is not None:
        protocol.update(planner_history='v3-History',history_tokenizer_sha256=history_digest)
    if args.mode in ('v3-new','v3-lanes'):
        protocol.update(proposal='lanes' if args.mode=='v3-lanes' else 'native',
                        review='returned_images' if args.mode=='v3-lanes' else 'original',decision='linear',split='evaluation')
    if args.mode=='react':
        protocol.update(on_length='failed_step_feedback', on_limit='fresh_with_notool_seed')
    if args.mode!='notool' and os.getenv('MUSE_SHARED_GPU')=='1':
        from tool.gpu_client import install
        protocol['gpu_tools']=install()
    if args.bench in ('Zoom_Bench','MME_RealWorld_Lite') and not args.full_split:
        import random
        spec=json.loads((ROOT/'protocol'/(args.bench+'.json')).read_text())
        assert args.bench==spec['bench'] and protocol['dataset_sha256']==spec['dataset_sha256']
        picks=set(random.Random(spec['sampling_seed']).sample(range(len(samples)),100))
        samples=[s for i,s in enumerate(samples) if i in picks]
        assert [s['idx'] for s in samples]==spec['cohort']
        protocol.update(sampling_seed=spec['sampling_seed'],selection='100 from official evaluation, original order')
    if args.bench in EXTERNAL:
        assert [str(s['idx']) for s in samples]==list(map(str,pinned['ids']))
        protocol.update(sampling_seed=42,selection='frozen cohort in protocol/')
    if args.limit is not None:
        samples=samples[:args.limit]
    if args.mode in ('v3-new','v3-lanes'):
        protocol['rendered_questions_sha256']=hashlib.sha256(canonical([question(r) for r in samples]).encode()).hexdigest()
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
    done.update(str(json.loads(f.read_text())['sample_id']) for f in out.glob('unscored-*.json'))
    with tempfile.TemporaryDirectory(prefix='muse-eval-') as scratch:
        agent=ImageAgent(tool_bank=tools,model_name=args.model,base_url=args.url,api_keys=['local'],max_iterations=20,
            max_concurrent_per_key=1,memory_dir=scratch,system_template_dir=str(ROOT/'template'))
        parser=None
        if args.client_parser and protocol['parser']!='single_json':
            from transformers import AutoTokenizer
            from vllm.tool_parsers.qwen3coder_tool_parser import Qwen3CoderToolParser
            parser=Qwen3CoderToolParser(AutoTokenizer.from_pretrained(args.client_parser,local_files_only=True))
        agent.schema_last=schema_last;agent.mode=args.mode;agent.paper=args.paper;agent.decode_seed=args.seed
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
                wire=Wire(args.url,args.model,emit);agent.wire=wire;wire.parser=parser;wire.schema_last=schema_last
                agent.selector=Selector(wire,args.mode,args.seed,agent.sample,ordered.without_format(q) if schema_last or args.mode=='v3-lanes' else q,
                                        make_options(row['choices'])[0],qa,schema_last=schema_last,history_tokenizer=history_tokenizer)
                try:
                    result=await agent.act(q,images=list(map(str,imgs)),return_history=True,verbose=False,task_metadata={'dataset_id':sid})
                    answer=result['response'];forced=False
                    if not result['success']:
                        individual_failure = (
                            answer in ('Error calling LLM: No valid recovery action', 'Error calling LLM: Incomplete no-tool reply: length')
                            or re.fullmatch(r'Error calling LLM: Image size \(\d+ pixels\) exceeds limit of \d+ pixels, could be decompression bomb DOS attack\.', answer)
                            or re.fullmatch(r'Error calling LLM: [a-z_]+: context exhausted \(\d+ input tokens\)', answer)
                            or re.fullmatch(r'Error calling LLM: absolute aspect ratio must be smaller than [0-9.]+, got [0-9.]+', answer)
                        )
                        if individual_failure:
                            failed = out / f'unscored-{sid}.json'
                            tmp = failed.with_suffix('.tmp')
                            tmp.write_text(json.dumps(dict(sample_id=sid, termination=answer, action_rounds=0 if args.mode=='notool' else agent.turn)))
                            tmp.replace(failed)
                            continue
                        if not answer.startswith('Maximum action iterations'):raise RuntimeError(answer)
                        if args.mode=='react':
                            last,end=await agent.fresh_no_tool()
                            if end != 'stop' or not last.get('content'):
                                if end != 'length':
                                    raise ValueError(f'Incomplete no-tool reply: {end}')
                                failed=out/f'unscored-{sid}.json'
                                tmp=failed.with_suffix('.tmp')
                                tmp.write_text(json.dumps(dict(sample_id=sid, termination='Incomplete no-tool reply: length',
                                                               action_rounds=agent.turn, forced=True)))
                                tmp.replace(failed)
                                continue
                            answer=last['content']
                            forced=True
                        else:
                            last,end=await wire.generation([dict(role='system',content=prompts.FRESH),agent.original],0.1,
                                stable_seed(args.seed,agent.sample,'fresh'),10000,'fresh')
                            if end!='stop' or not last.get('content'):raise ValueError('Incomplete fresh answer')
                            answer=last['content'];forced=True
                    prediction=extract_answer(answer)
                    record=dict(sample_id=sid,answer=prediction,score=evaluate_answer(prediction,row['answer'],row['type'],row['choices']),
                                action_rounds=0 if args.mode=='notool' else agent.turn,forced=forced,termination='fresh' if forced else 'answer')
                    tmp=out/f'.sample-{sid}.tmp';tmp.write_text(json.dumps(record));tmp.replace(out/f'sample-{sid}.json')
                    print(f"{args.bench} {args.mode} {sid} committed",flush=True)
                finally:
                    await wire.http.aclose()
        await agent.close()
    lock.close()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--history-tokenizer',type=Path,help='Enable v3-History with the local model tokenizer directory (v3-lanes schema-last only)')
    p.add_argument('--schema-last', action='store_true', help='Put response instructions after history (ReAct or v3-lanes, ordered Qwen template required for v3-lanes)')
    p.add_argument('--full-split',action='store_true',help='Use all original Zoom or MME rows instead of the frozen 100')
    p.add_argument('--bench',choices=SPLITS,required=True)
    p.add_argument('--mode',choices=['notool','react','v3-new','v3-lanes'],required=True)
    p.add_argument('--data',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--model',default='Qwen3.5-9B');p.add_argument('--url',default='http://127.0.0.1:8000/v1')
    p.add_argument('--seed',type=int,choices=(42,43,44,45,46,47),default=42)
    p.add_argument('--limit',type=int)
    profiles=p.add_mutually_exclusive_group()
    profiles.add_argument('--offline-tools', action='store_true',help='All eleven local tools; omit the two external services')
    profiles.add_argument('--local-tools',action='store_true',help='Four-tool diagnostic only')
    p.add_argument('--client-parser',type=Path,help='Use matching local vLLM Qwen3-Coder parser on a server without auto tool parsing');p.add_argument('--paper',action='store_true',help='Use ReAct T=0.7 and 40000 output budget with the same truncation and fallback policy')
    a=p.parse_args()
    if a.paper and a.mode!='react':p.error('--paper is the ReAct protocol')
    asyncio.run(run(a))
if __name__=='__main__':main()
