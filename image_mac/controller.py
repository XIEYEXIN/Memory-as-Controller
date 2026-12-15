"""Per-step selection over MuSE tool calls. Execution stays in the upstream loop."""
import asyncio
import json
import re
from statistics import mean

import jsonschema

from . import prompts as p
from .ordered import lane_request
from .history_record import planner_history
from .review_history import ReviewHistory, project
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
    if len(actions)>1 and any(a['tool']==ANSWER for a in actions):
        raise ValueError('ReturnAnswer must be a standalone action')
    return actions[0] if len(actions)==1 else {'tool':'ToolGroup','args':{'calls':actions}}


def observations(history, *, with_ids=False):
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
            row=dict(step=len(rows)+1, group=group, call=action, observation=out,
                     success=bool(out.strip()) and not failed)
            rows.append((msg['tool_call_id'],row) if with_ids else row)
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
    def __init__(self,wire,version,seed,question_id,question,letters,examples,*,schema_last=False,history_tokenizer=None):
        self.history_tokenizer=history_tokenizer
        self.schema_last=schema_last
        self.selected_text=""
        self.wire=wire
        self.version=version
        self.statuses=[]
        self.seed=seed
        self.qid=question_id
        self.question=question
        self.letters=letters
        self.examples=examples
        self.proposal = 'lanes' if version == 'v3-lanes' else 'native'
        self.limit=asyncio.Semaphore(2)

    async def grade(self,call,schemas,history,step,remaining,phase,index):
        view = history if isinstance(history, ReviewHistory) else None
        if view is not None:
            history = view.history
        axes=['sufficiency'] if call['tool']==ANSWER else ['evidence','consistency']
        async def review(axis):
            rubric={'evidence':p.N,'consistency':p.G,'sufficiency':p.S_BASIC}[axis]
            state=dict(question=self.question)
            if view is None:
                state['visual_access']='Planner sees original and returned images. Evaluator sees text and image references.'
            elif axis=='consistency':
                rubric=p.G_STATUS
                state.update(available_image_ids=view.available_image_ids,system_feedback=view.system_feedback)
            else:
                rubric=p.N_VISUAL if axis=='evidence' else p.S_VISUAL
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
            elif view is None:
                state['information']=[r for r in history if r['success']]
            if axis=='evidence':state['remaining_action_rounds']=remaining
            if axis == 'sufficiency':
                rubric += '\n\n' + self.examples
            state['candidates']=[{'candidate_id':str(index),'call':call}]
            content = (view.evidence_content(state) if view is not None and axis!='consistency'
                       else canonical(state))
            async with self.limit:
                for attempt in range(2):
                    try:
                        schema=p.RESPONSE_FORMAT
                        fmt=p.FORMAT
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
        self.selected_text=""
        schemas={t['function']['name']:t['function'] for t in tools}
        instructions=p.ACTION+'\nRegistered functions:\n'+canonical(list(schemas.values()))
        if self.version=='v3-new' and step<8:instructions+=f'\nAction round {step+1}. '+p.EARLY
        context=[*context,dict(role='user',content=instructions)]
        calls=[];errors=[]
        native_context=context[:-1]
        if self.version=='v3-new' and step<8:
            native_context=[*native_context,dict(role='user',content=f'Action round {step+1}. '+p.EARLY)]
        records=(project(observations(history,with_ids=True),native_context,self.statuses)
                 if self.version=='v3-lanes' else observations(history))
        if self.history_tokenizer is not None:
            native_context=planner_history(native_context,records,self.history_tokenizer)
        texts=[]
        async def native(hint,temp,idx,packet=None):
            if self.schema_last:
                hint=lane_request(step,idx,calls,packet)
            inp=[*native_context,dict(role='user',content=hint)] if hint else native_context
            message,end=await self.wire.generation(inp,temp,stable_seed(self.seed,self.qid,step,'proposal',idx),10000,'native_planner',tools=tools)
            if end not in ('stop','tool_calls'):raise ValueError('Incomplete native proposal: '+end)
            return native_action(message,schemas,self.letters,remaining),message.get("content") or ""
        def keep(candidate,text):
            if candidate in calls:
                errors.append('duplicate')
            else:
                calls.append(candidate)
                texts.append(text)

        for i in range(6):
            hint = ''
            if i and not self.schema_last:
                instruction = p.DIVERSITY if self.proposal == 'native' else p.ALTERNATIVES+' '+p.LANES[i-1]
                hint = instruction+'\n'+canonical(calls)
            try:
                candidate,text=await native(hint,1. if i else 0.,i)
            except (ValueError,TypeError,jsonschema.ValidationError) as exc:
                errors.append(str(exc)[:250])
                continue
            if candidate is None:
                if self.proposal == 'native' and i:
                    break
                errors.append('No alternative for this approach')
                continue
            keep(candidate,text)
            if len(calls)==4:
                break
        async def grades_for(pool,phase):
            return await asyncio.gather(*(self.grade(c,schemas,records,step,remaining,phase,i) for i,c in enumerate(pool)))
        z=await self.wire.logits(context,calls) if len(calls)>1 else [0.]*len(calls)
        grades=await grades_for(calls,'normal')
        combined = [base + 2 * value(row) for base, row in zip(z, grades)]
        initial = max(range(len(combined)), key=combined.__getitem__) if calls else None
        win,review=(calls[initial],grades[initial]) if calls else (None,None)
        reason=trigger(calls,grades)
        self.wire.emit('pool',calls=calls,checks=errors,base=z,grades=grades,combined=combined,initial=initial,recovery=reason)
        if reason:
            packet=dict(trigger=reason,candidates=calls,grades=grades,validation=errors)
            try:
                repair,text=await native(p.NATIVE_RECOVER+'\n'+canonical(packet),0.5,6,packet)
                if repair is None:raise ValueError('Empty recovery action')
            except (ValueError,TypeError,jsonschema.ValidationError) as exc:
                raise ValueError('No valid recovery action') from exc
            self.wire.emit('recovery', calls=[repair], selected=0, rescored=False)
            if self.schema_last:self.selected_text=text
            return repair, None
        if self.schema_last:self.selected_text=texts[initial]
        return win,review
