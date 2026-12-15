"""v3-stop: inspect a proposed answer for a testable gap, never propose a letter."""
import json

import jsonschema

from . import prompts
from .wire import canonical, stable_seed


RUBRIC = """Decide whether to delay this proposed answer for one concrete tool check.
Use the question, options, proposed answer, successful calls and their feedback, available image IDs, tool contracts and remaining steps.
Inspect what the returned views actually show, including whether the relevant target is visible and legible.
Request a check only if a specific unresolved visual fact could change the answer and one available tool can use the current inputs to test it before the budget runs out.
Allow submission if the evidence suffices, no useful check is feasible, or the proposed check would merely repeat an observation. Missing text alone does not establish a visual gap. A partial view does not invalidate observations from other views.
""" + prompts.VISUAL_ACCESS + """
Never recommend another answer or assume an unexecuted result. Return exactly one JSON object with check, evaluation, gap and tool.
Give one concise English sentence in evaluation. For check=true, state one testable fact in gap as one concise English sentence and name one registered function in tool. For check=false, set gap and tool to null. Each sentence must end with a period and use at most 18 words and 140 characters."""

FORCE = """## One additional observation

A reviewer requested a check. The review may be mistaken and is not an observation.
Use the question, images and actual results to propose exactly one tool call testing the missing fact. The suggested tool is optional. Use only available inputs."""

OUTPUT = """## Response format

Return only one JSON object with exactly two fields: "tool" and "args".
Use a registered function name and its execution arguments. Do not give a final answer, a list, an explanation or NO_ALTERNATIVE."""


def _format(name, schema):
    return dict(type='json_schema',json_schema=dict(name=name,strict=True,schema=schema))


def _object(**fields):
    return dict(type='object',properties=fields,required=list(fields),additionalProperties=False)


def review_format(schemas):
    return _format('answer_gap', _object(
        check=dict(type='boolean'), evaluation=prompts.TEXT_SCHEMA,
        gap=dict(anyOf=[prompts.TEXT_SCHEMA,dict(type='null')]),
        tool=dict(anyOf=[dict(type='string',enum=list(schemas)),dict(type='null')])))


def tool_format(schemas):
    # The response grammar has no answer, list, or decline alternative.
    choices = [_object(tool=dict(type='string',enum=[name]),
                       args=dict(fn['parameters'],additionalProperties=False))
               for name,fn in schemas.items()]
    return _format('gap_tool',dict(anyOf=choices))


async def review(selector,call,schemas,view,step,remaining,index,*,rubric=RUBRIC):
    state = dict(question=selector.question,candidates=[dict(candidate_id=str(index),call=call)],
                 available_image_ids=view.available_image_ids,available_tools=list(schemas.values()),
                 remaining_action_rounds=remaining)
    messages = [dict(role='system',content=rubric),
                dict(role='user',content=view.evidence_content(state))]
    schema = review_format(schemas)
    async with selector.limit:
        for attempt in range(2):
            seed = stable_seed(selector.seed,selector.qid,step,'normal',index,'answer_gap',attempt)
            try:
                msg,end = await selector.wire.generation(messages,.1,seed,4096,'answer_gap',schema=schema)
                if end != 'stop':
                    raise ValueError(f'Incomplete gap review: {end}')
                row = json.loads(msg['content'])
                jsonschema.validate(row,schema['json_schema']['schema'])
                if row['check'] != (row['gap'] is not None) or row['check'] != (row['tool'] is not None):
                    raise ValueError('Only a requested check must include both gap and tool')
                prompts.check_sentences(dict(evaluation=row['evaluation'],suggestion=row['gap'] or row['evaluation']))
                return dict(gap=row)
            except (ValueError,KeyError,TypeError,jsonschema.ValidationError) as exc:
                selector.wire.emit('invalid_review',axis='answer_gap',index=index,attempt=attempt+1,
                                   error=str(exc)[:300])
    return dict(gap=None)


def tool_messages(context,schemas,step,gap):
    # Render the registry as text, since this request uses constrained JSON, not native XML.
    system,*history = context
    registry = '\n'.join(canonical(dict(type='function',function=fn)) for fn in schemas.values())
    header = '# Tools\n\nYou have access to the following functions:\n\n<tools>\n'+registry+'\n</tools>\n\n'
    hint = dict(evaluation=gap['evaluation'],gap=gap['gap'],suggested_tool=gap['tool'])
    tail = '\n\n'.join([f'Action round {step+1}.',FORCE,canonical(hint),OUTPUT])
    return [dict(role='system',content=header+system['content'].strip()),*history,dict(role='user',content=tail)]


async def propose_tool(selector,context,schemas,step,gap):
    seed = stable_seed(selector.seed,selector.qid,step,'gap_tool')
    messages = tool_messages(context,schemas,step,gap)
    schema = tool_format(schemas)
    try:
        msg,end = await selector.wire.generation(messages,.5,seed,10000,'gap_tool',schema=schema)
        if end != 'stop' or msg.get('tool_calls'):
            raise ValueError(f'Expected one complete JSON function: {end}')
        action = json.loads(msg['content'])
        jsonschema.validate(action,schema['json_schema']['schema'])
    except (ValueError,KeyError,TypeError,jsonschema.ValidationError) as exc:
        selector.wire.emit('gap_tool',accepted=False,error=str(exc)[:300])
        return None
    return action


async def extra_tool(selector,context,schemas,view,step,remaining,gap):
    action = await propose_tool(selector,context,schemas,step,gap)
    if action is None:
        return None
    grades = await selector.grade(action,schemas,view,step,remaining,'gap_tool',0)
    accepted = all(grades[k] is not None and grades[k]['score']==1 for k in ('evidence','consistency'))
    selector.wire.emit('gap_tool',call=action,grades=grades,accepted=accepted)
    return (action,grades) if accepted else None


async def terminal_pool(selector,context,schemas,view,step,remaining,calls,texts,z,errors):
    i = max(range(len(calls)),key=z.__getitem__)
    grades = [None]*len(calls)
    reason = 'already_checked' if selector.checked_gap else 'budget' if remaining<2 else None
    if not reason:
        grades[i] = await review(selector,calls[i],schemas,view,step,remaining,i)
    selector.wire.emit('pool',calls=calls,checks=errors,base=z,grades=grades,combined=z,
                       initial=i,recovery=None,decision='terminal_gap',skip_gap=reason)
    gap = grades[i] and grades[i]['gap']
    if gap and gap['check']:
        selector.checked_gap = True
        extra = await extra_tool(selector,context,schemas,view,step,remaining,gap)
        if extra:
            return extra
    selector.selected_text = texts[i]
    return calls[i],grades[i]


def rank(calls,z,grades,adjustment,trigger):
    """Mixed or tool-only pool. A veto has no numeric score and cannot win on prior."""
    combined = []
    for base,row in zip(z,grades):
        if 'gap' not in row:
            combined.append(base+adjustment('v3-stop',row))
        elif row['gap'] is None:
            combined.append(base)
        elif row['gap']['check']:
            combined.append(None)
        else:
            combined.append(base+2)
    eligible = [i for i,d in enumerate(combined) if d is not None]
    initial = max(eligible,key=combined.__getitem__) if eligible else None
    # At least one tool remains in any nonempty pool handled here.
    reason = None
    if not any('gap' in grades[i] for i in eligible):
        reason = trigger([calls[i] for i in eligible],[grades[i] for i in eligible])
    return combined,initial,reason
