"""One native Spatial action per lane. Only the selected action enters the kernel."""
import asyncio
from dataclasses import replace
import hashlib
import re
from statistics import mean

from . import lanes_prompts as prompts, fixed
from .controller import ABSTAIN, parse_candidate, validate_config
from .scoring import ContextBudgetError, ScoringProtocolError, score, softmax


class InvalidRecovery(ValueError):
    """Dispatch failed. The step node charges one round and returns feedback."""


def seed_for(cfg, session, step, *parts):
    key = prompts.canonical([cfg.decode_seed, cfg.benchmark, session, step, *parts])
    return int.from_bytes(hashlib.sha256(key.encode()).digest()[:4], 'big')


def parse(raw, meta, step, instruction):
    if meta.get('output_truncated') or meta.get('finish_reason') != 'stop' or not raw.strip():
        raise ValueError('Incomplete proposal: '+str(meta.get('finish_reason')))
    if len(re.findall(r'\*\*Tool[ _]Call\*\*', raw, re.I)) != 1:
        raise ValueError('Exactly one Tool Call section is required')
    body = re.split(r'\*\*Tool[ _]Call\*\*',raw,flags=re.I)[-1].lstrip(': \n\t')
    if body.startswith('```') and (body.count('```')!=2 or not body.rstrip().endswith('```')):
        raise ValueError('Use a single complete JSON block with no extra action')
    call, _ = parse_candidate(raw, step)
    call['tool'] = call['tool'].strip()
    call['args'] = call.get('args') or {}
    prompts.canonical(call)
    if call['tool'] == 'ReturnAnswer':
        args = call['args']
        choices = re.findall(r'^([A-Z])\.\s+', instruction, re.M)
        ans = args.get('answer')
        if (set(args) != {'answer'} or type(ans) not in (int, float, str)
                or not str(ans).strip() or (choices and ans not in choices)):
            raise ValueError('ReturnAnswer needs one valid option letter or the requested free answer')
    return call


def reviewed_context(messages, history, reviews):
    by_step = {r['step']: r for r in reviews if r}
    # A tool executed after R has no grades but still occupies one of the two slots.
    recent = {r['step'] for r in history[-2:]}
    result = []
    for i, msg in enumerate(messages):
        result.append(msg)
        if msg['role'] != 'user' or not i or messages[i-1]['role'] != 'assistant':
            continue
        content = msg['content']
        if isinstance(content, list):
            content = next((p['text'] for p in content if p['type']=='text'), '')
        found = re.match(r'=== Step (\d+) Execution Feedback ===', content)
        if not found:
            continue
        step = int(found[1])
        if step not in recent or step not in by_step:
            continue
        review = by_step[step]
        try:
            actual, _ = parse_candidate(messages[i-1]['content'], step)
        except (TypeError, ValueError):
            continue
        if actual == review['call']:
            result.append(dict(role='user', content=prompts.REVIEW+'\n'+prompts.canonical(review['grades'])))
    return result


def trigger(pool, grades):
    if not pool:
        return 'no_legal_candidates'
    if all(all(g is not None and g['score']==-1 for g in row.values()) for row in grades.values()):
        return 'all_applicable_negative'
    # Kept for parity with MuSE. S is the sole terminal axis, so this overlaps the rule above.
    if all(c['call']['tool']=='ReturnAnswer' and any(
            g and g['score']==-1 for g in grades[c['candidate_id']].values()) for c in pool):
        return 'all_terminal_negative'
    return None


def value(row):
    scores = [r['score'] for r in row.values() if r is not None]
    return mean(scores) if scores else None


async def evaluate(state, env, pool, emit):
    cfg, client = env['agent_config'], env['llm_client']
    session, step = state['session_id'], state['step_count']
    access = {k:list(env.get(k) or []) for k in
              ('key_frame_list_indices','key_frame_indices','key_frame_video_idx')}
    access.update(key_frame_count=len(env.get('key_frames') or []),
                  reference_image_count=len(env.get('ref_images') or []))
    limit = asyncio.Semaphore(2)

    async def grade(candidate, axis):
        cid = candidate['candidate_id']
        request = prompts.messages(axis, state, cfg, candidate, access)
        async with limit:
            raw, _, meta = await client.generate(
                request, role_params=cfg.evaluator_params, session_id=session,
                usage_session_id=session, response_format=prompts.SCHEMA,
                seed=seed_for(cfg,session,step,'normal',cid,axis,0),
                purpose=axis+'_evaluator', return_metadata=True)
            try:
                if meta.get('finish_reason') != 'stop' or meta.get('output_truncated') or not raw:
                    raise ValueError('Incomplete review: '+str(meta.get('finish_reason')))
                return prompts.parse_grade(raw)
            except (ValueError, TypeError) as exc:
                emit('evaluator_error',candidate_id=cid,axis=axis,attempt=1,error=str(exc)[:300])
        return None

    async def one(candidate):
        axes = ('sufficiency',) if candidate['call']['tool']=='ReturnAnswer' else ('evidence','consistency')
        return candidate['candidate_id'], dict(zip(axes, await asyncio.gather(
            *(grade(candidate,axis) for axis in axes))))
    return dict(await asyncio.gather(*(one(c) for c in pool)))


async def choose(state, config, messages):
    env = config['configurable']
    cfg, client = env['agent_config'], env['llm_client']
    validate_config(cfg)
    if cfg.mac_variant not in ('v3-lanes', 'v3-fixed'):
        raise ValueError('Unsupported mac_variant: '+cfg.mac_variant)
    session, step = state['session_id'], state['step_count']
    context = reviewed_context(messages,state.get('mac_history',[]),state.get('selected_reviews',[]))
    pool, checks = [], []

    def emit(kind, **data):
        if env.get('logger'):
            env['logger'].log_step(session,dict(event_type=kind, step_index=step, **data))

    restricted = cfg.mac_variant == "v3-fixed"
    propose = fixed.proposal if restricted else prompts.proposal

    async def draw(index, temp, purpose, repair=None):
        hint = propose(step,index,[p['call'] for p in pool],repair)
        return await client.generate([*context,dict(role='user',content=hint)],
            role_params=replace(cfg.main_params,temperature=temp),session_id=session,
            usage_session_id=session,seed=seed_for(cfg,session,step,'proposal',index),
            purpose=purpose,return_metadata=True)

    for i in range(cfg.mac_max_samples):
        if restricted and fixed.covered(i,pool):
            checks.append(dict(sample=i,status='family_already_covered'))
            continue
        raw, _, meta = await draw(i,cfg.mac_temperature if i else 0,'lanes_proposal' if i else 'lanes_anchor')
        if i and (raw or '').strip()==ABSTAIN and meta.get('finish_reason')=='stop' and not meta.get('output_truncated'):
            checks.append(dict(sample=i,status='abstained'))
            continue
        try:
            call = parse(raw or '',meta,step,state['instruction'])
            if restricted and i in fixed.FAMILIES and not fixed.matches(i,call['tool']):
                raise ValueError(f"Attempt {i} does not allow {call['tool']}")
        except (ValueError,TypeError) as exc:
            checks.append(dict(sample=i,status='invalid',error=str(exc)[:300]))
            continue
        if any(c['call']==call for c in pool):
            checks.append(dict(sample=i,status='duplicate'))
            continue
        cid = f'c{len(pool)+1}'
        pool.append(dict(candidate_id=cid,call=call,raw=raw))
        checks.append(dict(sample=i,status='valid',candidate_id=cid))
        if len(pool)==cfg.mac_candidate_count:
            break
    public = [dict(candidate_id=c['candidate_id'],call=c['call']) for c in pool]
    emit('mac_candidates',sample_count=sum(x["status"]!="family_already_covered" for x in checks),checks=checks,candidates=public)
    logits, details = [0.0]*len(pool), []
    if len(pool)>1:
        try:
            logits, details = await score(client,context,public,session)

        except ContextBudgetError:
            raise
        except Exception as exc:
            emit('base_scoring_error',attempt=1,error=str(exc))
            raise ScoringProtocolError('Base scoring failed') from exc
    grades = await evaluate(state,env,public,emit)
    values = [value(grades[c['candidate_id']]) for c in pool]
    combined = [z if f is None else z+cfg.mac_beta*f for z,f in zip(logits,values)]
    best = max(range(len(pool)),key=combined.__getitem__) if pool else None
    reason = trigger(pool,grades)
    record = dict(candidates=public,evaluations=grades,aggregate=values,scoring=details,
                  base_logits=logits if len(pool)>1 else None,
                  base_argmax=pool[logits.index(max(logits))]['candidate_id'] if len(pool)>1 else None,
                  combined=combined,controlled_probs=softmax(combined) if pool else [],
                  initial_selected=pool[best]['candidate_id'] if pool else None,recovery=reason)
    if reason:
        packet = dict(trigger=reason,candidates=public,grades=grades,validation=checks)
        raw, _, meta = await draw(6,0.5,'lanes_recovery',packet)
        try:
            repair = parse(raw or '',meta,step,state['instruction'])
        except (ValueError,TypeError) as exc:
            emit('mac_decision',**record,selected=None,recovery_error=str(exc)[:300])
            raise InvalidRecovery('No valid recovery action: '+str(exc)) from exc
        emit('mac_decision',**record,selected='R',selected_call=repair,rescored=False)
        return raw, None
    winner = pool[best]
    cid = winner['candidate_id']
    emit('mac_decision',**record,selected=cid,selected_call=winner['call'])
    review = None if winner['call']['tool']=='ReturnAnswer' else dict(
        step=step,call=winner['call'],grades=grades[cid])
    return winner['raw'], review
