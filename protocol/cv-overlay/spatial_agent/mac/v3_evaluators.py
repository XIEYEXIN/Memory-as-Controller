"""Spatial v3 evaluator views, rubrics and independent response validation."""
import json
import re
from statistics import mean
from spatial_agent.mac import evaluators
from spatial_agent.mac.memory import metadata_view

N = """Judge the evidence gain of a tool and whether current observations suffice for a terminal answer. Only text, actual queries, sources and visual access are visible to you. Do not predict results or assess legality. Grade candidates separately; ties are allowed.
Check the requested identity, time span, units, negation, ordinal and strongest qualifier. A focused check of a missing condition earns +1. Give an answer -1 when it promotes a partial observation to a stronger conclusion about causality, intent, intensity or the whole video. A still frame does not establish audible dialogue or a mental state. Do not equate sampled sightings with events or the first sampled frame with the onset.
Resolve conflicting, empty or truncated evidence through a new source or targeted check (+1). Sparse absence, a repeated same-source claim or a success flag cannot by itself establish a conclusion (-1). A same-source repeat with no new goal after sufficient evidence earns -1. A supported answer that distinguishes options earns +1. Preparation for relevant evidence earns +1 when another round can use it; preparation too late to use earns -1. The budget alone never supports an answer. Unknown gain or sufficiency earns 0; unseen pixels alone warrant 0. Masks and reconstruction do not establish identity."""
G = """Judge only executability and confirmable contradictions with reliable history. The main agent sees images; you see recorded arguments, status, variables, errors and warnings. Check the contract before a historical contradiction.
Score -1 for invalid types, names, bounds or rolled-back variables. A legal repeat, partial action or search for an unconfirmed object scores +1. An unknown prerequisite scores 0. A legal answer with no reliable exclusion scores +1; invalid submission or a reliably excluded conclusion scores -1; unresolved attribution of objects, values or time spans scores 0. Rechecking a suspect premise is valid. Incomplete observations or speculation do not establish exclusion.
InputImages[i] indexes sampled frames, frame_index refers to an original frame and seconds require fps. The InputImages container is not itself a single image or plain image list. vlm.ask_with_thinking and locate take visual_input and question. Check supported lists, slices and single images against the actual contract. show accepts resolved images."""
FORMAT = """Score every ID once with -1, 0 or +1. Give one short English sentence stating the specific reason for this axis, at most 180 characters. Return only schema-compliant JSON."""
AXES = ('evidence', 'consistency')


def input_views(state, candidates, access):
    history = [{k: r[k] for k in ('step', 'call', 'status', 'observation')} for r in state.get('mac_history', [])]
    information = []
    for record in history:
        if record['status'] != 'success':
            continue
        obs = record['observation']
        valid = [q for q in obs['queries'] if not q['output_empty'] and not q.get('error')
                 and not str(q['answer']).startswith('[VLM Error]')]
        if obs['queries'] and not valid:
            continue
        information.append({**record, 'observation': {**obs, 'queries': valid}})
    options = dict(re.findall(r'^([A-Z])\. (.+)$',state['instruction'],re.M))
    actions = []
    for candidate in candidates:
        action = {k:candidate[k] for k in ('candidate_id','call')}
        if action['call']['tool'] == 'ReturnAnswer':
            label = action['call'].get('args',{}).get('answer')
            if isinstance(label,str) and label in options:
                action['answer_text'] = options[label]
        actions.append(action)
    common = dict(question=state['instruction'], candidates=actions,
                  metadata=metadata_view(state['input_metadata']), initial_visual_access=access)
    return common, information, history


def prepare(state, candidates, cfg, access):
    common,information,history = input_views(state,candidates,access)
    actions = common['candidates']
    calls=[c['call'] for c in candidates]+[r['call'] for r in history]
    # Preserve native data-type/geometry contracts, but keep agent planning and
    # cross-verification advice out of the legality-only judge.
    module_calls=[c for c in calls if c.get('tool','').startswith('tools.')]
    contract=evaluators.tool_docs(module_calls,cfg,state['input_metadata'])
    contract += "\nReturnAnswer(answer) submits a valid answer without a prior tool call. vlm.locate accepts up to 8 images and returns location text. vlm.ask_with_thinking accepts up to 64 and returns text. Excess images are clipped."
    return dict(evidence=dict(system=N+'\n'+FORMAT, user={**common,'information':information,
                     'remaining_action_rounds':state['max_steps']-state['step_count']}),
                consistency=dict(system=G+'\n'+FORMAT+'\n'+contract,
                    user={**common, 'history':history,'available_variables':sorted(state.get('variable_registry',{}))}))


async def evaluate(client, cfg, session, requests, ids, emit, phase):
    grades = {cid: dict.fromkeys(AXES) for cid in ids}
    schema = evaluators.schema(ids)
    schema['json_schema']['schema']['properties']['evaluations']['items']['properties']['reason'].update(minLength=1,maxLength=180)
    for axis in AXES:
        req = requests[axis]
        messages = [dict(role='system',content=req['system']),dict(role='user',content=json.dumps(req['user'],ensure_ascii=False))]
        for attempt in (1,2):
            raw, _, meta = await client.generate(messages, role_params=cfg.evaluator_params,session_id=session,
                usage_session_id=session,response_format=schema,purpose=axis+'_evaluator',return_metadata=True)
            try:
                if meta.get('output_truncated') or meta.get('output_empty'):
                    raise ValueError('Evaluator output empty/truncated')
                parsed = evaluators.parse_scores(raw,ids)
                if any(len(v['reason'])>180 for v in parsed.values()):
                    raise ValueError('Reason exceeds 180 characters')
            except (ValueError,KeyError,TypeError) as exc:
                emit('evaluator_error',axis=axis,attempt=attempt,phase=phase,error=str(exc))
                continue
            for cid in ids:
                grades[cid][axis] = parsed[cid]
            break
    return grades


def aggregate(row, axes=None):
    if axes is None:
        axes = row.keys()
    values = [row[a]['score'] for a in axes if row[a] is not None]
    return mean(values) if values else None
