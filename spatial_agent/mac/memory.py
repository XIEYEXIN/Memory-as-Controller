"""Two transient views of actual execution; no model-authored memory summary."""
import copy
import re


def text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return '\n'.join(p.get('text', '') for p in content if isinstance(p, dict))
    return ''


def bounded(value, limit=6000):
    """Mark truncation explicitly; a cut observation is never a complete one."""
    if not isinstance(value, str):
        return value
    value = re.sub(r'0x[0-9a-fA-F]+', '<address>', value)
    value = re.sub(r'https?://\S+', '<source-address>', value)
    value = re.sub(r'(?<!\w)/(?:data|home|tmp)/[^\s\]\)\'\"]+', '<local-path>', value)
    if len(value) <= limit:
        return value
    return {'text': value[:limit//2]+'\n[... truncated ...]\n'+value[-limit//2:],
            'truncated': True, 'original_chars': len(value)}


def observation(step, feedback, delivered_images=0):
    """Use the native, actually delivered feedback and compact query details."""
    queries = []
    for q in (step.get('tool_query_metadata') or step.get('vlm_queries', [])):
        answer = q.get('answer') or ''
        queries.append(dict(query_type=q.get('query_type'), question=bounded(q.get('question', '')),
            answer=bounded(answer), num_images=q.get('num_images'),
            image_sources=q.get('image_sources', []),
            requested_num_images=q.get('requested_num_images'), input_truncated=q.get('input_truncated'),
            output_empty=not bool(answer.strip()), finish_reason=q.get('finish_reason'),
            output_truncated=q.get('output_truncated'),
            error=bounded(q.get('error'))))
    # Native feedback repeats VLM answers in stdout and the VLM Queries section.
    # Preserve them once; retain system status, rollback and warnings separately.
    header = re.split(r'\n\[(?:Output|VLM Queries|Variables|Inline Images|Tool Calls)\]', feedback)[0]
    header = re.sub(r'(?:Code|Tool call) executed in [\d.]+s\.', 'Call executed.', header)
    warnings = [line for line in feedback.splitlines() if '[WARNING]' in line or '[System]' in line]
    return dict(system_feedback=bounded(header, 1500), warnings=[bounded(w, 1000) for w in warnings],
                stdout=bounded(step.get('stdout', '')) if not queries else '', queries=queries,
                variables={k: bounded(v, 1500) for k, v in step.get('new_variables', {}).items()},
                displayed_image_count=delivered_images,
                error=bounded(step.get('error'), 2000))


async def feedback_with_memory(state, config):
    from spatial_agent.nodes.feedback_node import feedback_node
    result = await feedback_node(state, config)
    ac = config['configurable']['agent_config']
    if ac.executor_type != 'react' or ac.controller_mode != 'memory_controller':
        return result
    response = state.get('current_llm_response') or {}
    step = state.get('current_step_result') or {}
    # Do not invent an execution record for an invalid/unexecuted proposal.
    if not response.get('tool_call'):
        return result
    messages = result.get('messages', [])
    feedback = '\n'.join(text(m.content) for m in messages if getattr(m, 'type', None)=='human')
    delivered_images = sum(1 for m in messages if getattr(m, 'type', None)=='human' and isinstance(m.content, list)
                           for p in m.content if isinstance(p, dict) and p.get('type')=='image_url')
    record = dict(step=state['step_count'], call=copy.deepcopy(response['tool_call']),
        status='error' if step.get('error') else 'success',
        planner_content={k: response[k] for k in ('purpose', 'reasoning', 'next_goal')},
        observation=observation(step, feedback, delivered_images))
    if ac.spatial_protocol == 'v3-lanes':
        record.pop('planner_content')
        # In-memory references to what was delivered after rollback and show limits.
        record['attachments'] = [p for m in messages if getattr(m, 'type', None) == 'human'
            and isinstance(m.content, list) for p in m.content if p.get('type') == 'image_url']
        record['feedback'] = feedback
        warnings = re.search(r'\n\[Warnings\]\n(.*?)(?=\n\[|\Z)', feedback, re.S)
        if warnings:
            record['observation']['warnings'].append(bounded(warnings[1], 1000))
    elif ac.spatial_protocol == 'v3':
        record.pop('planner_content')
    result['mac_history'] = [*state.get('mac_history', []), record]
    return result


def views(history):
    evidence, consistency = [], []
    for record in history:
        base = {k: copy.deepcopy(record[k]) for k in ('step', 'call', 'status', 'observation')}
        consistency.append(base)
        if record['status'] != 'success':
            continue
        obs = record['observation']
        # A successful wrapper with an empty/error-only VLM result is not evidence.
        queries = obs.get('queries', [])
        usable_query = any(not q.get('output_empty') and not q.get('error')
                           and not str(q.get('answer', '')).startswith('[VLM Error]') for q in queries)
        if queries and not usable_query:
            continue
        evidence.append({**base, 'planner_content': copy.deepcopy(record['planner_content'])})
    return evidence, consistency


def metadata_view(metadata):
    allowed = ('is_video', 'fps', 'total_frames', 'duration_sec', 'num_images', 'num_frames',
               'num_videos', 'reconstruct_max_frames')
    value = {k: metadata[k] for k in allowed if metadata.get(k) is not None}
    if metadata.get('videos'):
        value['videos'] = [metadata_view(v) for v in metadata['videos']]
    return value
