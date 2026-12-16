"""Per-step selection over MuSE tool calls. Execution stays in the upstream loop."""
import asyncio
import json
import re
from statistics import mean

import jsonschema

from . import bg, fixed, joint_n, program_g, stop, prompts as p
from .ordered import lane_request
from .review_history import project
from .wire import canonical,stable_seed

MAC_MODES = ('v3-lanes', 'v3-fixed', 'v3-program-g', 'v3-joint-n', 'v3-stop', 'bg-mac')
ANSWER='ReturnAnswer'
def parse_action(text,schemas,letters,*,dispatch=False):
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
        if set(call['args'])!={'answer'} or not isinstance(call['args']['answer'],str) or call['args']['answer'] not in letters:
            raise ValueError('Invalid answer option')
    elif not isinstance(name,str) or name not in schemas:
        raise ValueError('Unknown tool')
    elif not dispatch:
        jsonschema.validate(call['args'],schemas[name]['parameters'])
    return call

def native_action(message, schemas, letters, remaining, *, dispatch=False):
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
        actions.append(parse_action(canonical({'tool':f['name'],'args':json.loads(f['arguments'])}),schemas,letters,dispatch=dispatch))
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

def adjustment(version, row):
    if version == 'v3-joint-n' and 'sufficiency' not in row:
        # Do not transfer a failed N's weight to G, or vice versa.
        return sum(weight * row[axis]['score'] for axis, weight in
                   (('evidence',joint_n.N_WEIGHT), ('consistency',joint_n.G_WEIGHT))
                   if row.get(axis) is not None)
    return 2 * value(row)


def trigger(calls,grades):
    if not calls:return 'no_legal_candidates'
    if all(all(g is not None and g['score']==-1 for g in row.values()) for row in grades):
        return 'all_applicable_negative'
    if all(c['tool']==ANSWER and any(g and g['score']==-1 for g in row.values()) for c,row in zip(calls,grades)):
        return 'all_terminal_negative'
    return None

class InvalidAction(ValueError):
    """One spent action step with no dispatchable tool or answer."""


class Selector:
    def __init__(self,wire,version,seed,question_id,question,letters,examples):
        self.selected_text=""
        self.wire=wire
        if version not in MAC_MODES:
            raise ValueError(f'Unknown MaC version: {version}')
        self.version = version
        self.fixed = version == 'v3-fixed'
        self.checked_gap = False
        self.statuses=[]
        self.seed=seed
        self.qid=question_id
        self.question=question
        self.letters=letters
        self.examples=examples
        self.limit=asyncio.Semaphore(2)

    async def grade(self,call,schemas,history,step,remaining,phase,index):
        view = history
        history = view.history
        if call['tool'] == ANSWER and self.version == 'v3-stop':
            return await stop.review(self,call,schemas,view,step,remaining,index)
        if call['tool'] == ANSWER:
            axes = ['sufficiency']
        elif self.version == 'v3-program-g':
            axes = ['evidence']
        elif self.version == 'v3-joint-n':
            axes = ['consistency']  # N is evaluated once for the tool pool.
        else:
            axes = ['evidence','consistency']
        async def review(axis):
            state=dict(question=self.question)
            if axis=='consistency':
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
            if axis=='evidence':state['remaining_action_rounds']=remaining
            if axis == 'sufficiency':
                rubric += '\n\n' + self.examples
            state['candidates']=[{'candidate_id':str(index),'call':call}]
            content = (view.evidence_content(state) if axis!='consistency'
                       else canonical(state))
            async with self.limit:
                try:
                    schema=p.RESPONSE_FORMAT
                    fmt=p.FORMAT
                    msg,finish=await self.wire.generation([dict(role='system',content=rubric+'\n'+fmt),dict(role='user',content=content)],
                        0.1,stable_seed(self.seed,self.qid,step,phase,index,axis,0),4096,axis,schema=schema)
                    if finish!='stop':raise ValueError(f'Incomplete review: {finish}')
                    row=json.loads(msg['content'])
                    jsonschema.validate(row,schema['json_schema']['schema'])
                    p.check_sentences(row)
                    return axis,row
                except (ValueError,KeyError,TypeError,jsonschema.ValidationError) as exc:
                    self.wire.emit('invalid_review',axis=axis,phase=phase,index=index,attempt=1,error=str(exc)[:300])
            return axis,None
        return dict(await asyncio.gather(*(review(a) for a in axes)))

    async def choose(self,history,context,tools,step,remaining):
        self.selected_text=""
        schemas={t['function']['name']:t['function'] for t in tools}
        instructions=p.ACTION+'\nRegistered functions:\n'+canonical(list(schemas.values()))
        native_context=context
        context=[*context,dict(role='user',content=instructions)]
        calls=[];errors=[]
        records=project(observations(history,with_ids=True),native_context,self.statuses)
        texts=[]
        gated = self.version == "bg-mac"
        async def native(temp,idx,packet=None):
            hint=(bg.lane(step,idx,calls) if gated else
                  lane_request(step,idx,calls,packet,fixed_directions=self.fixed))
            inp=[*native_context,dict(role='user',content=hint)]
            message,end=await self.wire.generation(inp,temp,stable_seed(self.seed,self.qid,step,'proposal',idx),10000,'native_planner',tools=tools)
            if end not in ('stop','tool_calls'):raise ValueError('Incomplete native proposal: '+end)
            return native_action(message,schemas,self.letters,remaining,dispatch=packet is not None),message.get("content") or ""

        for i in range(0 if gated and remaining < 2 else 6):
            family = fixed.FAMILIES.get(i) if self.fixed else None
            if family and fixed.covered(family, calls):
                self.wire.emit('proposal_skipped',slot=i,reason='family_already_in_pool')
                continue
            try:
                candidate,text=await native(1. if i else 0.,i)
                if candidate is None:
                    errors.append('No alternative for this approach')
                    continue
                if gated:
                    if candidate['tool']==ANSWER:
                        raise ValueError('Only tools can enter the belief-gated pool')
                    if bg.cost(candidate)>=remaining:
                        raise ValueError('Reserve one step for submission')
                    program_g.validate(candidate,records,schemas)
                if family:
                    fixed.validate(family,candidate,text)
            except (ValueError,TypeError,KeyError,AttributeError,RecursionError,jsonschema.ValidationError) as exc:
                errors.append(str(exc)[:250])
                continue
            if candidate in calls:
                errors.append('duplicate')
                continue
            if self.fixed:
                self.wire.emit('proposal_accepted',slot=i,candidate_id=len(calls))
            calls.append(candidate)
            texts.append(text)
            if len(calls)==4:
                break
        if gated:
            return await bg.decide(self,native_context,context,schemas,records,step,remaining,
                                   calls,texts,errors)
        if self.version == 'v3-program-g':
            # Keep sampling identical to lanes, then filter before logits and reviews.
            accepted = []
            accepted_texts = []
            for slot,(action,text) in enumerate(zip(calls,texts)):
                try:
                    program_g.validate(action,records,schemas)
                except ValueError as exc:
                    errors.append(str(exc))
                    self.wire.emit('program_g_rejected',phase='normal',slot=slot,call=action,error=str(exc))
                    continue
                accepted.append(action)
                accepted_texts.append(text)
            calls,texts = accepted,accepted_texts

        z=await self.wire.logits(context,calls) if len(calls)>1 else [0.]*len(calls)
        if self.version=='v3-stop' and calls and all(c['tool']==ANSWER for c in calls):
            return await stop.terminal_pool(self,native_context,schemas,records,step,remaining,calls,texts,z,errors)
        reviews = [self.grade(c,schemas,records,step,remaining,'normal',i) for i,c in enumerate(calls)]
        if self.version == 'v3-joint-n':
            candidates = [(i,c) for i,c in enumerate(calls) if c['tool'] != ANSWER]
            evidence,*grades = await asyncio.gather(
                joint_n.review(self,candidates,records,step,remaining,'normal'), *reviews)
            for i,row in evidence.items():
                grades[i]['evidence'] = row
        else:
            grades = await asyncio.gather(*reviews)
        if self.version == 'v3-stop':
            combined,initial,reason = stop.rank(calls,z,grades,adjustment,trigger)
        else:
            combined = [base + adjustment(self.version,row) for base,row in zip(z,grades)]
            initial = max(range(len(combined)), key=combined.__getitem__) if calls else None
            reason=trigger(calls,grades)
        win,review=(calls[initial],grades[initial]) if calls else (None,None)
        self.wire.emit('pool',calls=calls,checks=errors,base=z,grades=grades,combined=combined,initial=initial,recovery=reason)
        if reason:
            packet=dict(trigger=reason,candidates=calls,grades=grades,validation=errors)
            try:
                repair,text=await native(0.5,6,packet)
                if repair is None:raise ValueError('Empty recovery action')
            except (ValueError,KeyError,TypeError,AttributeError,RecursionError,jsonschema.ValidationError) as exc:
                self.wire.emit('invalid_recovery',error=str(exc)[:300])
                raise InvalidAction(f'Invalid recovery action: {str(exc)[:240]}') from exc
            self.wire.emit('recovery', calls=[repair], selected=0, rescored=False)
            self.selected_text=text
            return repair, None
        self.selected_text=texts[initial]
        return win,review
