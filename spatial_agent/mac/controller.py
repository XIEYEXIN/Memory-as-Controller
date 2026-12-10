"""Sample native responses, evaluate independent views, execute only the winner."""
import copy
from dataclasses import replace
import hashlib
import json
import math

from spatial_agent.llm.react_response_schema import ReactResponseValidator
from spatial_agent.llm.response_schema import LLMResponseValidator
from spatial_agent.mac import evaluators
from spatial_agent.mac.scoring import ContextBudgetError, ScoringProtocolError, policy, score, softmax


ABSTAIN = 'NO_ALTERNATIVE'


def validate_config(config):
    if config.executor_type != 'react':
        raise ValueError('MaC requires the native react structured executor')
    if not 1 <= config.mac_candidate_count <= 4 or not config.mac_candidate_count <= config.mac_max_samples <= 6:
        raise ValueError('Require 1 <= candidate_count <= 4 and candidate_count <= max_samples <= 6')
    if not math.isfinite(config.mac_beta) or not math.isfinite(config.mac_temperature) or config.mac_temperature <= 0:
        raise ValueError('MaC beta and positive sampling temperature must be finite')


def diversity_hint(calls):
    return ('Propose one more useful alternative for the SAME current state. The earlier '
            'proposals below were NOT EXECUTED and supply no observations or variables. '
            'Do not repeat them or merely paraphrase the same query. Follow the ORIGINAL '
            'markdown envelope and SINGLE JSON tool-call format. If no meaningfully different '
            'useful call remains, return exactly NO_ALTERNATIVE. This declines an alternative '
            'proposal, not the task. Do not invent evidence or answers to create diversity.\n'
            'Earlier proposals (not executed): '+json.dumps(calls, ensure_ascii=False, separators=(',', ':')))


def parse_candidate(raw, step):
    # Reuse exactly the native validator/translator, without extra semantic filters.
    parsed = ReactResponseValidator.validate(raw, step=step)
    clean = LLMResponseValidator._strip_thinking(raw) or raw
    envelope = ReactResponseValidator._parse_markdown_schema(clean)
    call = json.loads(envelope['tool_call'])
    return call, parsed


async def propose_and_select(state, config, messages):
    cfg = config['configurable']; ac = cfg['agent_config']; client = cfg['llm_client']
    logger = cfg.get('logger'); session = state['session_id']; step = state['step_count']
    validate_config(ac)
    before = copy.deepcopy(messages)
    memory_before = copy.deepcopy(state.get('mac_history', []))
    candidates, checks, first, attempts = [], [], None, 0
    params = replace(ac.main_params, temperature=ac.mac_temperature)
    seed_base = ac.mac_seed+int(hashlib.sha256((session+str(step)).encode()).hexdigest()[:8], 16)
    def emit(event, **data):
        if logger:
            logger.log_step(session, dict(event_type=event, step_index=step, **data))

    for index in range(ac.mac_max_samples):
        if len(candidates) >= ac.mac_candidate_count:
            break
        current = copy.deepcopy(messages)
        if index:
            current.append(dict(role='user', content=diversity_hint([c['call'] for c in candidates])))
        # API/transport/context errors are not invalid model proposals.
        raw, reasoning, metadata = await client.generate(current, role_params=params,
            session_id=session, usage_session_id=session, seed=seed_base+index,
            purpose='native_candidate', return_metadata=True)
        attempts += 1
        if first is None:
            first = (raw, reasoning)
        if index and raw.strip() == ABSTAIN:
            checks.append(dict(sample=index, status='abstained')); break
        try:
            if metadata.get('output_truncated'):
                raise ValueError('Truncated proposal is not a complete candidate')
            call, parsed = parse_candidate(raw, step)
            if any(call == c['call'] for c in candidates):
                checks.append(dict(sample=index, status='duplicate')); continue
            cid = 'c'+str(len(candidates)+1)
            candidates.append(dict(candidate_id=cid, call=call, raw=raw, reasoning=reasoning))
            checks.append(dict(sample=index, status='valid', candidate_id=cid))
        except ValueError as exc:
            checks.append(dict(sample=index, status='invalid', error=str(exc)))
    emit('mac_candidates', sample_count=attempts, checks=checks,
         candidates=[dict(candidate_id=c['candidate_id'], call=c['call']) for c in candidates])
    if not candidates:
        # Feed the genuine first malformed response into native format-error handling.
        emit('mac_bypass', reason='no_valid_candidate_native_format_feedback')
        return first
    selected = 0
    if len(candidates) == 1:
        emit('mac_decision', selected=candidates[0]['candidate_id'], fallback='single_legal_candidate',
             base_probs=[1.0], controlled_probs=[1.0])
    else:
        logits = None
        for attempt in range(2):
            try:
                logits, details = await score(client, messages, candidates, session)
                break
            except ContextBudgetError:
                raise
            except Exception as exc:
                emit('base_scoring_error', attempt=attempt+1, error=str(exc))
                if attempt:
                    raise ScoringProtocolError('Base likelihood scoring failed; experiment must stop') from exc
        base = softmax(logits); ids = [c['candidate_id'] for c in candidates]
        visual_access = dict(key_frame_list_indices=list(cfg.get('key_frame_list_indices', [])),
                             original_frame_indices=list(cfg.get('key_frame_indices', [])),
                             key_frame_video_indices=list(cfg.get('key_frame_video_idx') or []),
                             key_frame_count=len(cfg.get('key_frames', [])),
                             reference_image_count=len(cfg.get('ref_images', [])))
        data = evaluators.requests(state, candidates, ac, visual_access); scores = {}; fallback = None
        for axis in ('evidence', 'consistency'):
            item = data[axis]
            for attempt in range(2):
                try:
                    emit('evaluator_input', axis=axis, system=item['system'], user=item['user'])
                    raw, _, meta = await client.generate([
                        dict(role='system', content=item['system']),
                        dict(role='user', content=json.dumps(item['user'], ensure_ascii=False))],
                        role_params=ac.evaluator_params, session_id=session, usage_session_id=session,
                        response_format=evaluators.schema(ids), purpose=axis+'_evaluator', return_metadata=True)
                    emit('evaluator_output', axis=axis, content=raw, **meta)
                    if meta.get('output_truncated'):
                        raise ValueError('Evaluator output truncated')
                    scores[axis] = evaluators.parse_scores(raw, ids); break
                except ContextBudgetError:
                    raise
                except Exception as exc:
                    emit('evaluator_error', axis=axis, attempt=attempt+1, error=str(exc))
            if axis not in scores:
                fallback = 'evaluator_failure_base_policy'; break
        n = [scores['evidence'][cid]['score'] for cid in ids] if not fallback else [0]*len(ids)
        g = [scores['consistency'][cid]['score'] for cid in ids] if not fallback else [0]*len(ids)
        controlled = policy(logits, n, g, ac.mac_beta)
        selected = max(range(len(candidates)), key=controlled.__getitem__)
        emit('mac_decision', candidates=[dict(candidate_id=c['candidate_id'], call=c['call']) for c in candidates],
             scoring_method='teacher_forced_canonical_action_mean_logprob', scoring=details,
             base_logits=logits, base_probs=base, evaluations=scores, evidence_scores=n,
             consistency_scores=g, beta=ac.mac_beta, controlled_probs=controlled,
             base_argmax=ids[max(range(len(ids)), key=base.__getitem__)], selected=ids[selected], fallback=fallback)
    if messages != before or state.get('mac_history', []) != memory_before:
        raise RuntimeError('Proposal or evaluator mutated the live messages/memory')
    winner = candidates[selected]
    return winner['raw'], winner['reasoning']
