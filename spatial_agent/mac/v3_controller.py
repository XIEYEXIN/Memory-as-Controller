"""One native action per round, independently graded with a bounded recovery."""
import hashlib
import json
import re
from dataclasses import replace

from spatial_agent.mac import ngs
from spatial_agent.mac.controller import ABSTAIN, diversity_hint, parse_candidate, validate_config
from spatial_agent.mac.scoring import score, softmax, ScoringProtocolError, ContextBudgetError
from spatial_agent.mac.v3_evaluators import AXES, aggregate, evaluate, prepare


LIST4_ANSWER_GUIDANCE = (
    'If the frames you have seen and the actual observations already support an answer, '
    'include ReturnAnswer with that answer as one of the four candidates. It can be proposed '
    'alongside further checks. If the evidence is insufficient, use the slots for useful tool actions.'
)


def with_reviews(messages, reviews):
    result = []
    by_step = {r['step']:r for r in reviews[-2:]}
    for i, message in enumerate(messages):
        result.append(message)
        if message['role'] != 'user' or not i or messages[i-1]['role'] != 'assistant':
            continue
        content = message['content']
        text = content if isinstance(content,str) else next((p.get('text','') for p in content if p.get('type')=='text'),'')
        match = re.match(r'=== Step (\d+) Execution Feedback ===',text)
        review = by_step.get(int(match[1])) if match else None
        if review is None:
            continue
        try:
            actual, _ = parse_candidate(messages[i-1]['content'],review['step'])
        except (ValueError,TypeError):
            continue
        if actual != review['call']:
            continue
        lines = ['Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.']
        for label,axis in zip(('N','G'), AXES):
            g=review['grades'][axis]
            if g is None:
                lines.append(f"{label}=null: review unavailable")
            else:
                lines.append(f"{label}={g['score']} | Evaluation: {g['evaluation']} | Suggestion: {g['suggestion']}")
        result.append(dict(role='user',content='\n'.join(lines)))
    return result


def recovery_trigger(candidates, grades, selected):
    if not candidates:
        return 'no_legal_candidates'
    def values(c):
        return {g['score'] for g in grades[c['candidate_id']].values() if g is not None}
    if all(all(g is not None and g['score']==-1 for g in row.values()) for row in grades.values()):
        if any('sufficiency' in row for row in grades.values()):
            return 'all_applicable_negative'
        return 'all_double_negative'
    if all(c['call']['tool']=='ReturnAnswer' and -1 in values(c) for c in candidates):
        return 'all_terminal_negative'
    c=candidates[selected]
    if c['call']['tool']=='ReturnAnswer' and values(c)=={-1,1}:
        return 'terminal_disagreement'
    return None


def compare(pool, grades):
    axes = [axis for axis in (*AXES,'sufficiency') if all(grades[c['candidate_id']].get(axis) is not None for c in pool)]
    return max(pool,key=lambda c:aggregate(grades[c['candidate_id']],axes) or 0), axes


def parsed(raw, meta, step, instruction):
    if meta.get('output_truncated') or not raw.strip():
        raise ValueError('Incomplete candidate: '+str(meta['finish_reason']))
    call,_ = parse_candidate(raw,step)
    if call['tool']=='ReturnAnswer':
        arguments=call.get('args') or {}
        if set(arguments) != {'answer'}:
            raise ValueError('ReturnAnswer requires exactly one answer argument')
        answer=arguments['answer']
        choices=re.findall(r'^([A-Z])\. ',instruction,re.M)
        if answer is None or not str(answer).strip() or (choices and answer not in choices):
            raise ValueError('ReturnAnswer requires a valid answer for this question')
    call['args'] = call.get('args') or {}
    return call


async def choose(state, config, messages):
    env=config['configurable']; cfg=env['agent_config']; client=env['llm_client']
    session,step=state['session_id'],state['step_count']
    validate_config(cfg)
    context=with_reviews(messages,state.get('selected_reviews',[]))
    if ngs.enabled(cfg) and step < 8:
        context = [*context, dict(role='user', content=(
            f'Action round {step+1} of {state["max_steps"]}. During the first 8 rounds, prefer gathering discriminating evidence. '
            'Use ReturnAnswer early if the available evidence already suffices.'))]
    seed=cfg.mac_seed+int(hashlib.sha256((session+str(step)).encode()).hexdigest()[:8],16)
    def emit(kind,**data):
        if env.get('logger'):
            env['logger'].log_step(session,dict(event_type=kind,step_index=step,**data))
    async def draw(prompt,temp,index,purpose):
        return await client.generate(prompt,role_params=replace(cfg.main_params,temperature=temp),
            session_id=session,usage_session_id=session,seed=seed+index,purpose=purpose,return_metadata=True)
    access = dict(key_frame_list_indices=list(env.get('key_frame_list_indices') or []),
                  original_frame_indices=list(env.get('key_frame_indices') or []),
                  key_frame_video_indices=list(env.get('key_frame_video_idx') or []))
    access.update(key_frame_count=len(env.get('key_frames',[])),reference_image_count=len(env.get('ref_images',[])))
    async def grade(pool,phase):
        if ngs.enabled(cfg):
            return await ngs.grade(client,cfg,session,state,pool,access,emit,phase)
        return await evaluate(client,cfg,session,prepare(state,pool,cfg,access),[c['candidate_id'] for c in pool],emit,phase)
    candidates=[]; checks=[]; anchor=None
    def accept(raw, meta):
        if raw.strip() == ABSTAIN and not meta.get('output_truncated'):
            checks.append(dict(status='abstained'))
            return None
        try:
            call = parsed(raw, meta, step, state['instruction'])
        except ValueError as exc:
            checks.append(dict(status='invalid', error=str(exc)[:400]))
            return None
        if any(c['call'] == call for c in candidates):
            checks.append(dict(status='duplicate'))
            return None
        candidate = dict(candidate_id=f'c{len(candidates)+1}', call=call, raw=raw)
        candidates.append(candidate)
        checks.append(dict(status='valid', candidate_id=candidate['candidate_id']))
        return candidate

    mode = cfg.mac_proposal_mode
    if mode == 'list4':
        instruction = ('Propose four distinct useful alternative next actions for the SAME current state in ONE reply. '
            'Wrap EACH separate native four-section Markdown response in <candidate> and </candidate>. '
            'Each block needs its own Purpose, Reasoning, Next Goal and exactly one fenced JSON Tool Call. '
            'Alternatives are mutually exclusive. None has run. Each must use only the current state. '
            f'{LIST4_ANSWER_GUIDANCE} Return four complete candidate blocks. No text outside the blocks.')
        raw, _, meta = await draw([*context, dict(role='user', content=instruction)], cfg.mac_temperature, 0, 'candidate_list4')
        blocks = re.findall(r'<candidate>((?:(?!</?candidate>).)*)</candidate>', raw, re.S)
        for block in blocks[:4]:
            if len(re.findall(r'\*\*Purpose\*\*', block, re.I)) != 1:
                checks.append(dict(status='invalid', error='Expected one native envelope per block'))
                continue
            accept(block.strip(), dict(meta, output_truncated=False))
        if not blocks:
            checks.append(dict(status='invalid',error='Could not parse any closed candidate blocks'))
        emit('list_proposal_format', closed_blocks=len(blocks), missing_slots=max(0,4-len(blocks)),
             truncated=meta.get('output_truncated'), prefix_seed=seed)
    elif mode == 'sequential':
        for i in range(cfg.mac_max_samples):
            calls=[c['call'] for c in candidates]
            prompt=context if not i else [*context,dict(role='user',content=diversity_hint(calls))]
            raw,_,meta=await draw(prompt,cfg.mac_temperature if i else 0,i,'native_candidate')
            if i and raw.strip()==ABSTAIN and not meta.get('output_truncated'):
                checks.append(dict(status='abstained'));break
            try:
                call=parsed(raw,meta,step,state['instruction'])
            except ValueError as exc:
                checks.append(dict(status='invalid',error=str(exc)[:400]));continue
            if call in calls:
                checks.append(dict(status='duplicate'));continue
            candidate=dict(candidate_id=f'c{len(candidates)+1}',call=call,raw=raw)
            candidates.append(candidate)
            checks.append(dict(status='valid',candidate_id=candidate['candidate_id']))
            if not i: anchor=candidate
            if len(candidates)==cfg.mac_candidate_count:break
    else:
        raise ValueError(f'Unknown proposal mode {mode}')
    public=[{k:c[k] for k in ('candidate_id','call')} for c in candidates]
    emit('mac_candidates',checks=checks,candidates=public,sample_count=len(checks))
    logits=[0.0]*len(candidates); details=[]; grades={}; selected=0
    if len(candidates)>1:
        for attempt in (1,2):
            try:
                logits,details=await score(client,context,candidates,session);break
            except ContextBudgetError:
                raise
            except Exception as exc:
                emit('base_scoring_error',attempt=attempt,error=str(exc))
                if attempt==2:raise ScoringProtocolError('Base scoring failed') from exc
    if candidates:
        grades=await grade(candidates,'normal')
        raw_scores = [aggregate(grades[c['candidate_id']]) or 0 for c in candidates]
        controls = [(f+1)/2 for f in raw_scores] if cfg.mac_unit_interval else raw_scores
        values = [z + cfg.mac_beta*f for z,f in zip(logits,controls)]
        selected=max(range(len(values)),key=values.__getitem__)
    trigger=recovery_trigger(candidates,grades,selected)
    winner=candidates[selected] if candidates else None
    latest=grades
    if trigger:
        packet=dict(trigger=trigger,candidates=public,grades=grades,validation=checks)
        hint=('Review the unexecuted proposals, fallible evaluations and validation errors below. Use actual observations and propose one native four-section Markdown response. '
              'Put one JSON action in Tool Call. ReturnAnswer is allowed. Do not invent observations.\n'+json.dumps(packet,ensure_ascii=False))
        recovery_temperature = cfg.mac_temperature if mode == 'list4' else 0
        raw,_,meta=await draw([*context,dict(role='user',content=hint)],recovery_temperature,cfg.mac_max_samples,'recovery_candidate')
        try:
            repair=dict(candidate_id='R',call=parsed(raw,meta,step,state['instruction']),raw=raw)
        except ValueError as exc:
            emit('recovery_invalid',trigger=trigger,error=str(exc))
            winner=anchor
            if winner and winner['candidate_id'] not in latest and winner['call']['tool']!='ReturnAnswer':
                latest=await grade([winner],'recovery_anchor_feedback')
            if winner is None:
                return '',None,str(exc)
        else:
            if mode == 'list4':
                winner = repair
                latest = await grade([repair], 'recovery')
                emit('recovery_selected', trigger=trigger, selected='R', selected_call=repair['call'],
                     evaluations=latest, temperature=recovery_temperature)
            else:
                pool=([anchor] if anchor else [])+[repair]
                latest=await grade(pool,'recovery')
                winner,axes=compare(pool,latest)
                emit('recovery_comparison',trigger=trigger,candidates=[{k:c[k] for k in ('candidate_id','call')} for c in pool],
                     evaluations=latest,common_axes=axes,selected=winner['candidate_id'])
    cid=winner['candidate_id']
    emit('mac_decision',candidates=public,selected=cid,initial_selected=candidates[selected]['candidate_id'] if candidates else None,
         base_logits=logits if details else None,scoring=details,base_argmax=candidates[max(range(len(logits)),key=logits.__getitem__)]['candidate_id'] if details else None,
         controlled_probs=softmax(values) if candidates else [],evaluations=grades,recovery=trigger,selected_call=winner['call'])
    review=dict(step=step,call=winner['call'],grades=latest[cid]) if winner['call']['tool']!='ReturnAnswer' else None
    return winner['raw'],review,None
