"""Current v3 rubrics and routing for tool actions and terminal candidates."""
import asyncio
import json
import re

from spatial_agent.mac import evaluators
from spatial_agent.mac.v3_evaluators import input_views

N = """Score the expected evidence gain of this tool action. Use its actual arguments and the successful observations in information. The action has not run.
+1: It can supply a missing observation or necessary input that helps distinguish answers. Locating an object, obtaining its mask, establishing scale, or connecting views can each be a useful single step.
0: An ordinary recheck, a rephrased question, or an unclear gain. Different frame indices within the same brief segment do not by themselves add evidence.
-1: The target is already resolved and this repetition adds nothing relevant, the output is unrelated, or the final round cannot use the intermediate result.
A new attribute on the same frame or a targeted check of an unreliable observation can earn +1. A query label, successful execution, or an object reference does not establish what the image shows. The main agent saw images; you see text and provenance."""

G = """Check the tool interface, execution prerequisites, and exact repetition against executed history. Apply the first applicable rule.
-1: The tool is missing, a required argument is absent, an argument violates the type, dimensions or index bounds, or a variable is missing or rolled back. Name the field.
-1: prior_identical_steps is nonempty. Cite a matching step. An empty list rules out an exact repeat. A different frame, query, variable expression, number, or frame order makes the calls distinct even with the same tool and target.
0: A specific execution prerequisite cannot be verified. Name it.
+1: The call is valid and has no exact match. Exploration, verification and preparation can all be valid. Ignore expected gain, claims about video facts, and whether the call alone solves the task."""

S = """Judge only this ReturnAnswer. Do the observations already support this specific option or value over its closest alternative? Check for evidence gaps first.
-1: A number, dimension or identity written in the candidate or query is presented as a tool result. A mask area in pixels, a reconstruction reference, a scale factor or a distance between supplied constants does not measure the target's physical extent.
-1: The question specifies an origin and facing direction, but only screen coordinates or a VLM quadrant label are available and the reference axis is still unresolved.
-1: An exact total is inferred from a local lower bound, sampled sightings or overlapping views without deduplication. Repeated estimates from one source have not resolved a material discrepancy.
-1: Queries share the same images or orientation assumption and agree without grounding the requested reference frame. Co-occurrence or absence in sparse frames is used to establish causality, event order or absence throughout the video.
-1: The answer relies on a success flag, empty result, incomplete preparation, or an unexecuted calculation; or it lists several quantities without identifying the requested one.
-1: A numeric question receives only a claim that measurement is impossible after one method failed. Running out of rounds adds no evidence.
0: Text alone cannot settle sufficiency and the decisive information may be in images seen by the main agent. Do not infer absence from your lack of image access.
+1: Actual observations distinguish the closest alternative. A grounded approximation with a plausible scale and matching units can suffice, as can reliable cross-view correspondence or counts with coverage and deduplication.
Use recorded observations, queries and sources. Do not invent observations from outside knowledge."""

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
