"""Current v3 rubrics and routing for tool actions and terminal candidates."""
import asyncio
import json
import re

from spatial_agent.mac import evaluators
from spatial_agent.mac.v3_evaluators import input_views

N = """Score the expected evidence gain of this unexecuted tool group. Read its actual arguments, successful observations, queries, sources and remaining rounds. The main agent saw images; you see text and provenance.
+1: The result could distinguish plausible answers or supply a usable missing input: target identity, mask, scale, boundary, reference direction, event order or coverage. One feasible intermediate step suffices.
+1: A targeted change of crop, interval, attribute, available modality, or neutral question could resolve a specific discrepancy or test a competing explanation. State what new observation matters.
0: Ordinary rechecking, redisplaying unchanged input frames, rephrasing or overlapping views without a specific new discriminator. Changed indices alone do not show gain.
-1: The call is irrelevant, repeats a resolved finding without a purpose, asks for a guess about an unavailable fact, assumes the disputed premise and can only endorse it, or produces an intermediate result that cannot be used before the budget ends."""

G = """Check only interface validity, execution prerequisites and exact repetition for the native tool action or group. Apply the first applicable rule.
-1: The tool is missing, a required argument is absent, a type, coordinate dimension or index violates the contract, or a required variable is missing or rolled back. Identify the field.
-1: prior_identical_steps is nonempty. Cite a matching executed step. An empty list rules out an exact repeat. Different frames, order, query, variable expression or numeric arguments make calls distinct.
0: A specific execution prerequisite cannot be verified. Name it.
+1: The call satisfies the contract and has no exact match. Bad assumptions about a scene, weak evidence gain or similar goals are outside this axis. A valid exploratory or preparatory call can earn +1."""

S = """Judge only this ReturnAnswer. Compare the option's actual meaning or requested value with the closest plausible alternative using recorded observations, queries and sources. Apply -1 for a demonstrated gap, 0 for uncertainty about unseen pixels, +1 for distinguishing evidence.
-1: The claimed measurement exists only in the query, candidate, object reference or planned computation. Check that actual inputs identify the target endpoints or surfaces, the scale and units apply, and the output gives the requested quantity. A pixel area, scale factor, distance between supplied constants or generic size prior alone cannot establish physical extent.
-1: A direction or comparison uses screen position without the requested origin and facing axis, or uses a different object, region or viewpoint without correspondence. Repeated labels from the same views or assumption cannot resolve this gap.
-1: An exact total uses sightings, a local lower bound, mixed classes or rooms, or overlapping views without coverage and deduplication. Agreement on a typical value does not resolve materially conflicting observations.
-1: The evidence belongs to another interval, event, person or reference label. A local example cannot establish the whole video's focus, a change across time, or which shared attribute the question asks about without a link to that scope.
-1: A visible feature, co-occurrence, reaction or generic setting supports several explanations for a purpose, cause, internal state or relationship. A leading query's premise is not an observation. Check the strongest remaining alternative even if the query compared only two choices.
-1: Sparse non-detections or an incomplete sequence cannot establish absence, a topic never discussed, or that all listed alternatives fail. Separate visible objects from what was explicitly discussed; check event order when order distinguishes choices.
-1: A success flag, empty result, failed method, unexecuted calculation or exhausted budget substitutes for the requested answer, or a list of dimensions never identifies the requested one.
0: The text leaves sufficiency open and relevant detail could be in the planner's images. Do not infer a concrete flaw merely because you lack those images.
+1: The observations distinguish the closest alternative for the requested target and scope. A grounded approximation with plausible scale and matching units, linked viewpoints, a deduplicated count, or a specific visual or textual cue can suffice. Independent corroboration helps; one decisive observation can suffice."""

FORMAT = """For each ID return -1, 0, or +1 and one complete English sentence giving the decisive reason. Aim for 6-12 words; use at most 18 words and 140 characters. End with a period. Do not use line breaks, lists, or a chain of reasoning. Return only the required JSON."""
REASON_LIMIT = 140


def enabled(cfg):
    return cfg.spatial_protocol == 'v3' and cfg.mac_v3_revision == 'ngs'


def call_key(call):
    return json.dumps(call, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def jobs(state, pool, cfg, access):
    tools = [c for c in pool if c['call']['tool'] != 'ReturnAnswer']
    answers = [c for c in pool if c['call']['tool'] == 'ReturnAnswer']
    history = state.get('mac_history', [])
    prior = {}
    for record in history:
        prior.setdefault(call_key(record['call']), []).append(record['step'])
    tool_groups = [[c] for c in tools] if cfg.mac_individual_tool_reviews else [tools]
    for group in tool_groups:
        if not group:
            continue
        common,information,records = input_views(state,group,access)
        yield 'evidence', N+'\n'+FORMAT, {**common, 'information':information,
            'remaining_action_rounds':state['max_steps']-state['step_count']}
        g = {**common, 'history':records, 'available_variables':sorted(state.get('variable_registry',{})),
             'candidates':[{**a,'prior_identical_steps':prior.get(call_key(a['call']),[])} for a in common['candidates']]}
        # Build the API reference only from this group's tools and real history.
        calls = [c['call'] for c in group] + [r['call'] for r in history]
        contract = evaluators.tool_docs([c for c in calls if c['tool'].startswith('tools.')], cfg, state['input_metadata'])
        yield 'consistency', G+'\n'+FORMAT+'\n'+contract+(
            '\nvlm.locate(visual_input, question) and vlm.ask_with_thinking(visual_input, question) '
            'both require an image or image list and a question string. They return text. '
            'The runtime clips excess images to 8 for locate and 64 for ask_with_thinking.'), g
    for answer in answers:
        common,information,_ = input_views(state,[answer],access)
        yield 'sufficiency', S+'\n'+FORMAT, {**common,'information':information}


async def grade(client,cfg,session,state,pool,access,emit,phase):
    grades = {c['candidate_id']: {} for c in pool}
    semaphore = asyncio.Semaphore(2)

    async def review(axis,system,user):
        ids = [c['candidate_id'] for c in user['candidates']]
        for cid in ids:
            grades[cid][axis] = None
        schema = evaluators.schema(ids)
        reason = schema['json_schema']['schema']['properties']['evaluations']['items']['properties']['reason']
        reason.update(minLength=1, maxLength=REASON_LIMIT)
        if cfg.mac_evaluator_candidates_last:
            # Keep the shared observation prefix stable across candidates of this role.
            user = user.copy()
            user['candidates'] = user.pop('candidates')
        messages = [dict(role='system',content=system),dict(role='user',content=json.dumps(user,ensure_ascii=False))]
        async with semaphore:
            for attempt in (1,2):
                raw,_,meta = await client.generate(messages,role_params=cfg.evaluator_params,session_id=session,
                    usage_session_id=session,response_format=schema,purpose=axis+'_evaluator',return_metadata=True)
                try:
                    if meta.get('output_truncated') or meta.get('output_empty'):
                        raise ValueError('Empty or truncated evaluation')
                    parsed = evaluators.parse_scores(raw,ids)
                    for row in parsed.values():
                        text=row['reason'].strip()
                        if (len(text)>REASON_LIMIT or len(text.split())>18 or not text.endswith('.')
                                or '\n' in text or '\r' in text
                                or re.search(r'[。！？!?](?=.)|(?<!\d)\.\s+(?=\S)', text)):
                            raise ValueError('Expected one short sentence')
                except (ValueError,TypeError,KeyError) as exc:
                    emit('evaluator_error',phase=phase,axis=axis,ids=ids,attempt=attempt,error=str(exc))
                    continue
                for cid in ids:
                    grades[cid][axis] = parsed[cid]
                break

    await asyncio.gather(*(review(*job) for job in jobs(state,pool,cfg,access)))
    return grades
