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
from api.vision_utils import build_multimodal_message, image_protocol
from runner.runner import make_options, evaluate_answer, extract_answer
from runner.task_instructions import get_task_instruction
from . import prompts, ordered, react_json, joint_n, bg
from .review_history import execution_status
from .controller import InvalidAction, ANSWER, MAC_MODES, Selector, feedback_history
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
        if self.turn == 0:
            self.image_turns = {}
        for msg in wire_history:
            if isinstance(msg['content'],list):
                # Paths in the per-question tool history are immutable. Reuse the
                # exact same encoded views for every subsequent Planner and review.
                key = canonical(msg['content'])
                if key not in self.image_turns:
                    self.image_turns[key] = build_multimodal_message(
                        msg['content'],model_name=self.model_name,on_image=self.wire.emit)
                content,params=self.image_turns[key]
                mm_kwargs.update(params)
                messages.append(dict(role=msg['role'],content=content))
            else:messages.append(msg)
        self.wire.mm_kwargs=mm_kwargs
        # The same action budget as MultimodalAgent.act, including failures
        # without a tool id. Do not count evaluator comments or image messages.
        step=sum(m['role']=='tool' for m in history)+sum(
            m.get('role')=='user' and isinstance(m.get('content'),str)
            and m['content'].startswith((REACT_FAILURE,react_json.INVALID,'Action failed: '))
            for m in history[1:])
        self.turn+=1
        if step == 0:
            self.original = messages[1]
            self.original_mm_kwargs = mm_kwargs.copy()
        if self.mode == 'notool':
            reply, end = await self.fresh_no_tool()
            if end != 'stop' or not reply.get('content'):
                raise ValueError(f'Incomplete no-tool reply: {end}')
            return {'answer': reply['content'], 'tool_calls': []}
        messages = ordered.ordered_context(messages)
        if self.mode=='react':
            messages = react_json.planner_messages(messages, tools)
            msg,end=await self.wire.generation(messages,0.1,
                stable_seed(self.decode_seed,self.sample,step,'react'),10000,'react',tools=None)
            if end == 'length':
                self.wire.emit('react_truncated', step=step, feedback=REACT_FAILURE, executed=False)
                return dict(retry_feedback=REACT_FAILURE)
            try:
                if end not in ('stop','tool_calls'):
                    raise ValueError(f'Incomplete ReAct reply: {end}')
                reply = react_json.parse_reply(msg,tools,self.letters,step)
            except (ValueError, TypeError, AttributeError, RecursionError) as exc:
                self.wire.emit('react_invalid',step=step,error=str(exc)[:180],executed=False)
                return dict(retry_feedback=react_json.INVALID+' '+str(exc)[:240])
            self.wire.emit('react_action',functions=[t['function'] for t in reply['tool_calls']])
            return reply
        try:
            call,review=await self.selector.choose(history,messages,tools,step,self.max_iterations-step)
        except InvalidAction as exc:
            feedback=f'Action failed: {exc}. No tool was executed. Choose the next action.'
            self.wire.emit('failed_step',step=step,feedback=feedback,executed=False)
            return dict(retry_feedback=feedback)
        self.wire.emit('selected',step=step,call=call,grades=review)
        if call['tool']==ANSWER:
            return dict(answer='Answer: '+call['args']['answer'],tool_calls=[])
        if call['tool'] == 'ToolGroup':
            return dict(retry_feedback='Action failed: only one tool may run. No tool was executed.')
        functions=[dict(id=f'call_{step}_0', type='function',
                        function=dict(name=call['tool'], arguments=canonical(call['args'])))]
        self.selected.append((functions[-1]['id'],review))
        return dict(answer=self.selector.selected_text,tool_calls=functions)
    def _call_tool(self,tool_name,arguments):
        # Dispatch selected actions exactly once. The actual tool validates
        # required arguments. Transport failures also become ordinary feedback.
        from tool.gpu_client import ToolInfrastructureError
        try:
            result=super()._call_tool(tool_name,arguments)
        except ToolInfrastructureError as exc:
            result={'error':str(exc)[:300]}
        if isinstance(result,str) and not execution_status(result)['success']:
            result={'error':result.split('Traceback:')[0].strip()[:500]}
        if self.mode in MAC_MODES:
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
    if args.mode in MAC_MODES:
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
    qa=examples(args.data,args.bench,samples) if args.mode in MAC_MODES and args.mode not in ('v3-stop','bg-mac') else ''
    tools = [] if args.mode == 'notool' else (LOCAL if args.local_tools else OFFLINE if args.offline_tools else TOOLS)
    if tools == TOOLS and not all(os.environ.get(k) for k in ('GOOGLE_SEARCH_API_KEY','WOLFRAM_ALPHA_API_KEYS')):
        raise ValueError('The 13-tool profile requires Serper and Wolfram Alpha keys')
    protocol=dict(upstream='ad1d6c7b209cd68f6336b884eb733856e836b173',data_revision=revision,
        dataset_sha256=hashlib.sha256((args.data/'data'/args.bench/'evaluation/dataset.jsonl').read_bytes()).hexdigest(),
        code_sha256=source_hash(),
        model=args.model,benchmark=args.bench,decode_seed=args.seed,profile='aligned',
        tools=tools,localization=os.getenv('MUSE_LOCALIZER','hf-sam3') if 'localize_objects' in tools else None,max_iterations=20,mode=args.mode,backend='vlm',examples_sha256=hashlib.sha256(qa.encode()).hexdigest(),
        parser='qwen3_coder_client' if args.client_parser else 'server',
        temperature=[0,1] if args.mode in MAC_MODES else 0.1,budget=10000,thinking=False)
    protocol['vision']=image_protocol(args.model)
    protocol.update(failure_policy='single-attempt-v1',review_attempts=1,fresh_attempts=1)
    if args.mode!='notool':
        protocol.update(on_length='failed_step_feedback',on_limit='fresh_with_notool_seed')
    if args.mode!='notool':
        protocol['profile'] += '/schema-last'
    if args.mode in MAC_MODES:
        protocol['profile'] += '/single-tool-originals'
        protocol.update(max_tools_per_action=1, proposal='fixed' if args.mode=='v3-fixed' else 'lanes',
                        review='original_and_returned_images',decision='linear',split='evaluation')
    if args.mode == 'bg-mac':
        protocol.update(proposal='tool_only_lanes',g='program_filter',n='joint_visual',
                        review='original_and_returned_images',s='answer_gap',review_examples=0,
                        decision='belief_gate',gate=bg.PROFILE,extra_check='execute_valid_tool')
    elif args.mode == 'v3-stop':
        protocol.update(s='answer_gap',decision='mixed_veto_or_terminal_base',max_extra_checks=1,
                        extra_check='single_json_both_positive',review_examples=0)
    elif args.mode == 'v3-program-g':
        protocol.update(g='program_filter',n='independent',decision='2N_or_2S')
    elif args.mode == 'v3-joint-n':
        protocol.update(g='independent',n='joint_four_levels',decision='weighted',
                        weights=dict(N=joint_n.N_WEIGHT,G=joint_n.G_WEIGHT,S=2))
    if args.mode=='react':
        protocol['profile'] += '/single-json'
        protocol.update(parser='single_json',on_invalid='failed_step_feedback')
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
    if args.mode in MAC_MODES:
        protocol['rendered_questions_sha256']=hashlib.sha256(canonical([question(r) for r in samples]).encode()).hexdigest()
    prior=getattr(args,'prior',None)
    if prior is not None:
        # Preserve immutable, separately reported legacy records. Never replay
        # questions already attempted by a different version of the harness.
        old=json.loads((prior/'protocol.json').read_text())
        if args.mode in MAC_MODES and any(old.get(k) != protocol[k] for k in ('max_tools_per_action', 'review')):
            raise ValueError('Prior run used a different tool limit or evaluator image protocol')
        for key in ('model','benchmark','decode_seed','dataset_sha256','mode','tools','vision','max_iterations'):
            if protocol[key]!=old[key]:raise ValueError(f'Prior run mismatch: {key}')
        if [s['idx'] for s in samples]!=old['cohort']:raise ValueError('Prior cohort mismatch')
        finished=[str(json.loads(f.read_text())['sample_id']) for pattern in
                  ('sample-*.json','unscored-*.json') for f in prior.glob(pattern)]
        if len(set(finished))!=len(finished) or not set(finished)<=set(map(str,old['cohort'])):
            raise ValueError('Invalid prior terminal IDs')
        if any(f.name[6:-9] not in finished for f in prior.glob('trace-*.jsonl.gz')):
            raise ValueError('Unresolved prior trace, refusing automatic replay')
        protocol.update(prior_code=old['code_sha256'],excluded_prior_ids=sorted(finished))
        samples=[s for s in samples if str(s['idx']) not in finished]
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
        agent.mode=args.mode;agent.decode_seed=args.seed
        for row in samples:
            sid=str(row['idx'])
            if sid in done:continue
            if (out/f'trace-{sid}.jsonl.gz').exists():
                raise RuntimeError(f'Unfinished trace {sid}: refusing to repeat requests automatically')
            imgs=[args.data/'images'/args.bench/'images'/p for p in row['images']]
            if not all(verified(f,files[f.relative_to(args.data).as_posix()]) for f in imgs):raise FileNotFoundError(f'Missing image for {sid}; run image_mac.data --images')
            agent.turn=0;agent.selected=[];agent.sample=args.bench+':'+sid
            q=question(row)
            with tempfile.TemporaryDirectory(dir=scratch) as sample_dir, gzip.open(out/f'trace-{sid}.jsonl.gz','wt') as trace:
                agent.memory_dir=sample_dir
                def emit(event,**fields):
                    trace.write(json.dumps(dict(event=event,**fields),ensure_ascii=False)+'\n');trace.flush()
                wire=Wire(args.url,args.model,emit);agent.wire=wire;wire.parser=parser
                agent.letters=make_options(row['choices'])[0]
                if args.mode in MAC_MODES:
                    agent.selector=Selector(wire,args.mode,args.seed,agent.sample,
                                            ordered.without_format(q),agent.letters,qa)
                try:
                    forced=False
                    agent.original=None
                    reason=None
                    try:
                        result=await agent.act(q,images=list(map(str,imgs)),return_history=True,verbose=False,task_metadata={'dataset_id':sid})
                        answer=result['response']
                        if not result['success']:
                            reason=answer[:400]
                    except (RuntimeError,ValueError,OSError,TimeoutError) as exc:
                        reason=f'{type(exc).__name__}: {str(exc)[:300]}'
                    if reason:
                        forced=args.mode!='notool' and agent.original is not None
                        wire.emit('terminal_failure',reason=reason,forced=forced)
                        error=reason
                        if forced:
                            try:
                                last,end=await agent.fresh_no_tool()
                                if end!='stop' or not (last.get('content') or '').strip():
                                    raise ValueError(f'Incomplete no-tool reply: {end}')
                                answer=last['content']
                                error=None
                            except Exception as exc:
                                error=str(exc)[:300] or type(exc).__name__
                        if error:
                            wire.emit('no_answer',error=error,forced=forced)
                            failed=out/f'unscored-{sid}.json'
                            tmp=failed.with_suffix('.tmp')
                            tmp.write_text(json.dumps(dict(sample_id=sid,termination=error,
                                action_rounds=0 if args.mode=='notool' else agent.turn,forced=forced)))
                            tmp.replace(failed)
                            print(f'{args.bench} {args.mode} {sid} unscored: {error}',flush=True)
                            continue
                    prediction=extract_answer(answer)
                    record=dict(sample_id=sid,answer=prediction,score=evaluate_answer(prediction,row['answer'],row['type'],row['choices']),
                                action_rounds=0 if args.mode=='notool' else agent.turn,forced=forced,termination='fresh' if forced else 'answer')
                    tmp=out/f'.sample-{sid}.tmp';tmp.write_text(json.dumps(record));tmp.replace(out/f'sample-{sid}.json')
                    print(f"{args.bench} {args.mode} {sid} committed",flush=True)
                finally:
                    agent.image_turns = {}
                    agent.original = None
                    await wire.http.aclose()
        await agent.close()
    lock.close()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--prior',type=Path,help='Exclude terminal IDs from a frozen earlier protocol')
    p.add_argument('--schema-last', action='store_true', help=argparse.SUPPRESS)  # old launchers, now always on
    p.add_argument('--full-split',action='store_true',help='Use all original Zoom or MME rows instead of the frozen 100')
    p.add_argument('--bench',choices=SPLITS,required=True)
    p.add_argument('--mode',choices=['notool','react',*MAC_MODES],required=True)
    p.add_argument('--data',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--model',default='Qwen3.5-9B');p.add_argument('--url',default='http://127.0.0.1:8000/v1')
    p.add_argument('--seed',type=int,choices=(42,43,44,45,46,47),default=42)
    p.add_argument('--limit',type=int)
    profiles=p.add_mutually_exclusive_group()
    profiles.add_argument('--offline-tools', action='store_true',help='All eleven local tools; omit the two external services')
    profiles.add_argument('--local-tools',action='store_true',help='Four-tool diagnostic only')
    p.add_argument('--client-parser',type=Path,help='Use matching local vLLM Qwen3-Coder parser on a server without auto tool parsing')
    a=p.parse_args()
    asyncio.run(run(a))
if __name__=='__main__':main()
