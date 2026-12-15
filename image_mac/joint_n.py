"""One visual N request for all tool candidates, with an ID-checked partial retry."""
import json
from collections import Counter

import jsonschema

from . import prompts as p
from .wire import stable_seed

N_WEIGHT = 2.25
G_WEIGHT = 0.75

RUBRIC = """Evaluate the expected evidence gain of the proposed tool actions for this image question.
You receive the question, options, successful historical tool calls and their feedback, remaining action budget, and unexecuted tool candidates.
Score each candidate independently against the same history. A tool group receives one level. Several candidates may deserve the same level. Never assume that another proposal will run.

3 = Directly checks a decisive unresolved detail with a suitable input or a clearly better view.
2 = Supplies a necessary intermediate observation that a later step can still use.
1 = A relevant recheck with uncertain additional value.
0 = Irrelevant, already resolved, purely decorative, or unusable within the remaining steps.

A detector query, a supplied label and a similarity score do not establish what an unseen image says. Do not penalize a useful intermediate step for failing to solve the entire question.
""" + p.VISUAL_ACCESS + """

Return one JSON object with a reviews array. Include each candidate_id exactly once, unchanged. Each item must contain candidate_id, level, evaluation and suggestion.
Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result."""


def response_format(ids):
    fields = dict(candidate_id={'type':'string','enum':list(ids)},
                  level={'type':'integer','enum':[0,1,2,3]},
                  evaluation=p.TEXT_SCHEMA, suggestion=p.TEXT_SCHEMA)
    item = dict(type='object', properties=fields, required=list(fields), additionalProperties=False)
    reviews = dict(type='array', items=item, minItems=len(ids), maxItems=len(ids))
    schema = dict(type='object', properties=dict(reviews=reviews), required=['reviews'],
                  additionalProperties=False)
    return dict(type='json_schema', json_schema=dict(name='joint_evidence', strict=True, schema=schema))


def _read(text, schema):
    data = json.loads(text)
    if not isinstance(data, dict) or set(data) != {'reviews'} or not isinstance(data['reviews'], list):
        raise ValueError('Expected a reviews array')
    rows = data['reviews']
    counts = Counter(row['candidate_id'] for row in rows if isinstance(row,dict)
                     and isinstance(row.get('candidate_id'),str))
    item = schema['json_schema']['schema']['properties']['reviews']['items']
    good = {}
    for row in rows:
        try:
            jsonschema.validate(row,item)
            key = row['candidate_id']
            if counts[key] != 1:
                continue
            p.check_sentences(row)
            level = row['level']
            good[key] = dict(level=level,score=(2*level-3)/3,
                             evaluation=row['evaluation'],suggestion=row['suggestion'])
        except (ValueError,jsonschema.ValidationError):
            continue
    return good


async def review(selector, tools, view, step, remaining, phase, *, rubric=RUBRIC):
    pending = {str(i):action for i,action in tools}
    grades = {i:None for i,_ in tools}
    for attempt in range(2):
        if not pending:
            break
        candidates = [dict(candidate_id=i,call=action) for i,action in pending.items()]
        state = dict(question=selector.question,remaining_action_rounds=remaining,candidates=candidates)
        messages = [dict(role='system',content=rubric),dict(role='user',content=view.evidence_content(state))]
        schema = response_format(pending)
        seed = stable_seed(selector.seed,selector.qid,step,phase,'joint_evidence',attempt)
        try:
            async with selector.limit:
                msg,end = await selector.wire.generation(messages,.1,seed,4096,'joint_evidence',schema=schema)
            if end != 'stop':
                raise ValueError(f'Incomplete joint review: {end}')
            valid = _read(msg['content'],schema)
            for key,row in valid.items():
                grades[int(key)] = row
                del pending[key]
            if pending:
                raise ValueError('Missing, invalid or ambiguous review')
        except (ValueError,TypeError,KeyError) as exc:
            selector.wire.emit('invalid_review',axis='joint_evidence',phase=phase,
                               candidate_ids=list(pending),attempt=attempt+1,error=str(exc)[:300])
    return grades
