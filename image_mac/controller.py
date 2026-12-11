"""Per-step selection over MuSE tool calls. Execution stays in the upstream loop."""
import asyncio
import json
import math
import re
from statistics import mean

import httpx
import jsonschema

from . import prompts as p
from .visual_review import ADAPTER_SHA256, VISUAL_SCOPE, original_thumbnail
from .policies import batch_schema, decision
from .wire import canonical,stable_seed

ANSWER='ReturnAnswer'
def parse_action(text,schemas,letters):
    text=text.strip()
    wrapped=re.fullmatch(r'<candidate>(.*?)</candidate>',text,re.S)
    if wrapped:text=wrapped[1].strip()
    fenced=re.fullmatch(r'```(?:json)?\s*(.*?)\s*```',text,re.S|re.I)
    if fenced:text=fenced[1]
    call=json.loads(text)
    if not isinstance(call,dict) or set(call)!={'tool','args'} or not isinstance(call['args'],dict):
        raise ValueError('Expected tool and args')
    name=call['tool']
    if name==ANSWER:
        if set(call['args'])!={'answer'} or call['args']['answer'] not in letters:
            raise ValueError('Invalid answer option')
    elif not isinstance(name,str) or name not in schemas:
        raise ValueError('Unknown tool')
    else:
        jsonschema.validate(call['args'],schemas[name]['parameters'])
    return call

def native_action(message, schemas, letters, remaining):
    tools=message.get('tool_calls') or []
    if not tools:
        text=(message.get('content') or '').strip()
        if text=='NO_ALTERNATIVE':return None
        match=re.search(r'(?:^|\n)Answer:\s*\(?([A-Z])\)?[.]?\s*$',text)
        if not match or match[1] not in letters:raise ValueError('Missing native Answer: option')
        return {'tool':ANSWER,'args':{'answer':match[1]}}
    if len(tools)>remaining:raise ValueError('Tool group exceeds remaining budget')
    actions=[]
    for item in tools:
        f=item['function']
        actions.append(parse_action(canonical({'tool':f['name'],'args':json.loads(f['arguments'])}),schemas,letters))
    return actions[0] if len(actions)==1 else {'tool':'ToolGroup','args':{'calls':actions}}


def observations(history):
    pending={}
    rows=[]
    for msg in history:
        if msg['role']=='assistant':
            tools = msg.get('tool_calls') or []
            actions = [{'tool': item['function']['name'], 'args': json.loads(item['function']['arguments'])}
                       for item in tools]
            group = len(rows) + 1
            for item, action in zip(tools, actions):
                pending[item['id']] = (action, group)
        elif msg['role']=='tool':
            out=msg['content']
            action, group = pending[msg['tool_call_id']]
            failed = out.lower().startswith(('error', 'failed', 'an error occurred when calling tool'))
            rows.append(dict(step=len(rows)+1, group=group, call=action, observation=out,
                             success=bool(out.strip()) and not failed))
    return rows

def feedback_history(history,selected):
    reviews=dict(selected[-2:])
    result=[]
    pending=None
    for msg in history:
        if pending is not None and msg['role'] in ('assistant','tool'):
            result.append(dict(role='user',content=p.REVIEW+'\n'+canonical(pending)))
            pending=None
        result.append(msg)
        if msg['role']=='tool' and msg['tool_call_id'] in reviews:
            pending=reviews[msg['tool_call_id']]
    if pending is not None:
        result.append(dict(role='user',content=p.REVIEW+'\n'+canonical(pending)))
    return result

def value(row,axes=None):
    values=[g['score'] for k,g in row.items() if g is not None and (axes is None or k in axes)]
    return mean(values) if values else 0.

def trigger(calls,grades):
    if not calls:return 'no_legal_candidates'
    if all(all(g is not None and g['score']==-1 for g in row.values()) for row in grades):
        return 'all_applicable_negative'
    if all(c['tool']==ANSWER and any(g and g['score']==-1 for g in row.values()) for c,row in zip(calls,grades)):
        return 'all_terminal_negative'
    return None

class Selector:
    def __init__(self,wire,version,seed,question_id,question,letters,examples,jev_url=None, *, proposal="native", review="original", decision_policy="linear", option_text=None, visual_s=None, visual_url=None, image_path=None):
        self.wire=wire
        self.version=version
        self.seed=seed
        self.qid=question_id
        self.question=question
        self.letters=letters
        self.examples=examples
        self.jev_url=jev_url
        self.visual_s=visual_s
        self.visual_url=visual_url
        self.image_path=image_path
        self.thumbnail=None
        self.proposal=proposal
        self.review=review
        self.decision_policy=decision_policy
        self.option_text=option_text or {}
        self.limit=asyncio.Semaphore(2)

    async def grade(self,call,schemas,history,step,remaining,phase,index):
        grounded = self.review == 'grounded'
        success=[r for r in history if r['success']]
        axes=['sufficiency'] if call['tool']==ANSWER else ['evidence','consistency']
        async def review(axis):
            rubric={'evidence':p.N,'consistency':p.G,'sufficiency':p.S if grounded else p.S_BASIC}[axis]
            state=dict(question=self.question,visual_access='Planner sees original and returned images. Evaluator sees text and image references.')
            if axis=='consistency':
                used=call['args']['calls'] if call['tool']=='ToolGroup' else [call]
                rubric+='\nTool contract:\n'+canonical([schemas[a['tool']] for a in used])
                if call['tool'] == 'ToolGroup':
                    groups = {}
                    for row in history:
                        groups.setdefault(row['group'], []).append(row['call'])
                    identical = [step for step, actions in groups.items() if actions == used]
                else:
                    identical = [row['step'] for row in history if row['call'] == call]
                state.update(history=history, prior_identical_steps=identical)
            else:
                state['information']=success
            if axis=='evidence':state['remaining_action_rounds']=remaining
            if grounded:
                rubric += {'evidence':p.EVIDENCE_RULES, 'consistency':p.CONTRACT_RULES, 'sufficiency':p.ANSWER_RULES}[axis]
                if axis == 'consistency':
                    generated = [m[1] for h in history if (m := re.match(r'^Generated (img_\d+):', h['observation']))]
                    state['known_image_ids'] = ['img_0', *generated]
                if axis == 'sufficiency':
                    state['submitted_option_text'] = self.option_text[call['args']['answer']]
            elif axis == 'sufficiency':
                rubric += '\n\n' + self.examples
            state['candidates']=[{'candidate_id':str(index),'call':call}]
            visual = axis == 'sufficiency' and self.visual_s
            if visual:
                state['visual_access']=VISUAL_SCOPE
                rubric+='\n'+VISUAL_SCOPE
                if self.thumbnail is None:
                    self.thumbnail=original_thumbnail(self.image_path)
            async with self.limit:
                for attempt in range(2):
                    try:
                        if visual == 'visualjev':
                            opts=[p.FEEDBACK[axis][s][0] for s in (-1,0,1)]
                            async with httpx.AsyncClient(trust_env=False,timeout=180) as h:
                                resp=await h.post(self.visual_url.rstrip('/')+'/predict',json=dict(state=state,rubric=rubric,options=opts,image_png=self.thumbnail))
                                resp.raise_for_status()
                                row=resp.json()
                            probs=row['probabilities'];idx=row['answer_index']
                            if (row.get('adapter_sha256')!=ADAPTER_SHA256 or row.get('input_mode')!='original_thumbnail'
                                or len(probs)!=3 or not all(math.isfinite(x) and 0<=x<=1 for x in probs)
                                or not math.isclose(sum(probs),1,abs_tol=1e-5) or type(idx)!=int or idx!=probs.index(max(probs))):
                                raise ValueError('Invalid VisualJev identity or score distribution')
                            score=(-1,0,1)[idx];ev,adv=p.FEEDBACK[axis][score]
                            return axis,dict(score=score,evaluation=ev,suggestion=adv,probabilities=probs)
                        if self.jev_url:
                            labels=(-1,0,1)
                            opts=[f'{s:+d}: {p.FEEDBACK[axis][s][0]}' for s in labels]
                            async with httpx.AsyncClient(trust_env=False,timeout=3600) as h:
                                resp=await h.post(self.jev_url.rstrip('/')+'/predict',json=dict(state=state,rubric=rubric,options=opts))
                                resp.raise_for_status()
                                row=resp.json()
                            i=row['answer_index']; probs=row['probabilities']
                            if (row['checkpoint_id']!=p.JEV_CHECKPOINT or row['input_mode']!='text_only' or row['model']!=p.JEV_MODEL or
                                type(i)!=int or len(probs)!=3 or not all(math.isfinite(x) and 0<=x<=1 for x in probs)
                                or not math.isclose(sum(probs),1,abs_tol=1e-5) or i!=probs.index(max(probs))):
                                raise ValueError('Invalid JEV distribution or identity')
                            score=labels[i];ev,adv=p.FEEDBACK[axis][score]
                            return axis,dict(score=score,evaluation=ev,suggestion=adv,probabilities=probs)
                        schema=p.RESPONSE_FORMAT
                        fmt=p.REVIEW_STYLE if grounded else p.FORMAT
                        content=canonical(state)
                        if visual == 'qwen':
                            content=[dict(type='image_url',image_url={'url':'data:image/png;base64,'+self.thumbnail}),dict(type='text',text=content)]
                        msg,finish=await self.wire.generation([dict(role='system',content=rubric+'\n'+fmt),dict(role='user',content=content)],
                            0.1,stable_seed(self.seed,self.qid,step,phase,index,axis,attempt),4096,axis,schema=schema)
                        if finish!='stop':raise ValueError(f'Incomplete review: {finish}')
                        row=json.loads(msg['content'])
                        jsonschema.validate(row,schema['json_schema']['schema'])
                        for k,s in row.items():
                            if k!='score' and (len(s)>140 or len(s.split())>18 or not s.endswith('.') or not re.search('[A-Za-z]',s) or re.search(r'\n|[!?。！？]|\.\s+\S',s)):
                                raise ValueError('Review sentence contract')
                        return axis,row
                    except (ValueError,KeyError,TypeError,jsonschema.ValidationError) as exc:
                        self.wire.emit('invalid_review',axis=axis,phase=phase,index=index,attempt=attempt+1,error=str(exc)[:300])
            return axis,None
        return dict(await asyncio.gather(*(review(a) for a in axes)))

    async def choose(self,history,context,tools,step,remaining):
        schemas={t['function']['name']:t['function'] for t in tools}
        instructions=p.ACTION+'\nRegistered functions:\n'+canonical(list(schemas.values()))
        if step<8:instructions+=f'\nAction round {step+1}. '+p.EARLY
        context=[*context,dict(role='user',content=instructions)]
        calls=[];errors=[]
        native_context=context[:-1]
        if step<8:
            native_context=[*native_context,dict(role='user',content=f'Action round {step+1}. '+p.EARLY)]
        async def native(hint,temp,idx):
            inp=[*native_context,dict(role='user',content=hint)] if hint else native_context
            message,end=await self.wire.generation(inp,temp,stable_seed(self.seed,self.qid,step,'proposal',idx),10000,'native_planner',tools=tools)
            if end not in ('stop','tool_calls'):raise ValueError('Incomplete native proposal: '+end)
            return native_action(message,schemas,self.letters,remaining)
        def keep(candidate):
            if candidate in calls:
                errors.append('duplicate')
            else:
                calls.append(candidate)

        if self.proposal == 'batch':
            fmt = batch_schema(schemas,self.letters,remaining)
            msg,end = await self.wire.generation([*context,dict(role='user',content=p.BATCH)],0.5,
                stable_seed(self.seed,self.qid,step,'proposal',0),10000,'batch_proposal',schema=fmt)
            try:
                if end != 'stop':
                    raise ValueError('Incomplete batch: '+end)
                batch = json.loads(msg['content'])
                jsonschema.validate(batch,fmt['json_schema']['schema'])
                for raw in batch['actions']:
                    if raw['tool']=='ToolGroup':
                        for member in raw['args']['calls']:
                            parse_action(canonical(member),schemas,self.letters)
                        keep(raw)
                    else:
                        keep(parse_action(canonical(raw),schemas,self.letters))
            except (ValueError,TypeError,jsonschema.ValidationError) as exc:
                errors.append(str(exc)[:250])
        else:
            for i in range(6):
                hint = ''
                if i:
                    instruction = p.DIVERSITY if self.proposal == 'native' else p.ALTERNATIVES+' '+p.LANES[i-1]
                    hint = instruction+'\n'+canonical(calls)
                try:
                    candidate=await native(hint,1. if i else 0.,i)
                except (ValueError,TypeError,jsonschema.ValidationError) as exc:
                    errors.append(str(exc)[:250])
                    continue
                if candidate is None:
                    if self.proposal == 'native' and i:
                        break
                    errors.append('No alternative for this approach')
                    continue
                keep(candidate)
                if len(calls)==4:
                    break
        records=observations(history)
        async def grades_for(pool,phase):
            return await asyncio.gather(*(self.grade(c,schemas,records,step,remaining,phase,i) for i,c in enumerate(pool)))
        z=await self.wire.logits(context,calls) if len(calls)>1 else [0.]*len(calls)
        grades=await grades_for(calls,'normal')
        combined,initial=decision(calls,z,grades,self.decision_policy)
        win,review=(calls[initial],grades[initial]) if calls else (None,None)
        reason=trigger(calls,grades)
        self.wire.emit('pool',calls=calls,checks=errors,base=z,grades=grades,combined=combined,initial=initial,recovery=reason)
        if reason:
            packet=dict(trigger=reason,candidates=calls,grades=grades,validation=errors)
            try:
                repair=await native(p.NATIVE_RECOVER+'\n'+canonical(packet),0.5,6)
                if repair is None:raise ValueError('Empty recovery action')
            except (ValueError,TypeError,jsonschema.ValidationError) as exc:
                raise ValueError('No valid recovery action') from exc
            self.wire.emit('recovery', calls=[repair], selected=0, rescored=False)
            return repair, None
        return win,review
