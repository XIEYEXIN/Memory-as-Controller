"""vLLM canonical-action likelihoods with exact suffix/prefix verification."""
import hashlib
import json
import math

import httpx


SCORING_PROMPT = '''Represent the next action as compact canonical JSON, without explanation.
Use {"tool":"NAME","args":{EXECUTION_ARGUMENTS}} with JSON object keys sorted.
Keep the original SpatialClaw tool interface and Python reference strings.
For a final answer use the actual ReturnAnswer call and its answer argument.
Omit purpose, reasoning and next_goal. Do not add any other text.'''


class ContextBudgetError(ValueError):
    pass


class ScoringProtocolError(RuntimeError):
    pass


async def post(client, path, payload):
    endpoint = client._pick_endpoint(None).rstrip('/').removesuffix('/v1')
    async with httpx.AsyncClient(timeout=httpx.Timeout(client.config.llm_timeout_sec, connect=30),
                                 trust_env=False) as http:
        response = await http.post(endpoint+path, json=payload,
            headers={'Authorization': 'Bearer '+client._api_key})
        response.raise_for_status()
        return response.json()


async def check_budget(client, messages, output_tokens, extra=None, *, allow_adapt=False,
                       session=None, purpose=None):
    policy_name = client.config.context_output_policy
    if policy_name not in ('strict', 'adaptive'):
        raise ValueError('context_output_policy must be strict or adaptive')
    minimum = client.config.context_min_output_tokens
    if type(minimum) is not int or minimum < 1:
        raise ValueError('context_min_output_tokens must be a positive integer')
    if not client.config.enforce_context_budget:
        if policy_name == 'adaptive':
            raise ValueError('Adaptive output budgeting requires enforce_context_budget=true')
        return output_tokens
    payload = dict(model=client._model, messages=messages, add_generation_prompt=True)
    if extra:
        for key in ('chat_template_kwargs', 'continue_final_message', 'add_generation_prompt'):
            if key in extra:
                payload[key] = extra[key]
    body = await post(client, '/tokenize', payload)
    count = body.get('count', len(body.get('tokens', [])))
    if type(count) is not int or count <= 0:
        raise ValueError('Tokenizer did not return a positive input-token count')
    available = client.config.context_window - count - client.config.context_margin
    if available < output_tokens and allow_adapt and policy_name == 'adaptive':
        floor = min(output_tokens, minimum)
        if available >= floor:
            from spatial_agent.mac.storage import event
            if session and client.config.enable_logging and client.config.compact_traces:
                event(client.config.work_dir, session, dict(event_type='context_output_budget',
                    policy='adaptive', purpose=purpose, input_tokens=count,
                    requested_output_tokens=output_tokens, effective_output_tokens=available,
                    minimum_output_tokens=floor, context_window=client.config.context_window,
                    margin=client.config.context_margin, messages_unchanged=True))
            return available
    if available < output_tokens:
        raise ContextBudgetError(f'Input {count} + output {output_tokens} + margin '
            f'{client.config.context_margin} exceeds configured context {client.config.context_window}')
    return output_tokens


def softmax(values):
    if not values or not all(math.isfinite(x) for x in values):
        raise ValueError('Nonempty finite logits required')
    top = max(values)
    weights = [math.exp(x-top) for x in values]
    return [x/sum(weights) for x in weights]


def policy(logits, evidence, consistency, beta=2.0):
    if not (len(logits)==len(evidence)==len(consistency)) or not math.isfinite(beta):
        raise ValueError('Invalid policy dimensions or beta')
    return softmax([z+beta*(n+g)/2 for z,n,g in zip(logits,evidence,consistency)])


async def score(client, messages, candidates, session):
    """Mean actual action-token logprob; this is a proxy, not native tool-call probability."""
    prefix, logits, details = None, [], []
    context = [*messages, dict(role='user', content=SCORING_PROMPT)]
    endpoint = client._pick_endpoint(session)
    sdk = client._get_client(endpoint)
    image_prefix = None
    for candidate in candidates:
        canonical = json.dumps(candidate['call'], ensure_ascii=True, sort_keys=True,
                               separators=(',', ':'), allow_nan=False)
        ids = (await post(client, '/tokenize', dict(model=client._model, prompt=canonical,
                                                 add_special_tokens=False)))['tokens']
        current = [*context, dict(role='assistant', content=canonical)]
        if client.config.spatial_protocol in ('v3', 'v3-lanes'):
            images = [part['image_url']['url'] for message in current if isinstance(message['content'], list)
                      for part in message['content'] if part.get('type') == 'image_url']
            hashes = [hashlib.sha256(uri.encode()).hexdigest() for uri in images]
            if image_prefix is not None and hashes != image_prefix:
                raise ScoringProtocolError('Ordered image prefix differs across candidates')
            image_prefix = hashes
        extras = dict(continue_final_message=True, add_generation_prompt=False,
            prompt_logprobs=1, return_token_ids=True, detokenize=False,
            chat_template_kwargs={'enable_thinking': False})
        await check_budget(client, current, 1, extras)
        response = await sdk.chat.completions.create(model=client._model, messages=current,
                    max_tokens=1, temperature=0, extra_body=extras)
        client._record_usage(session, response)
        from spatial_agent.mac.storage import api_event
        api_event(client.config, session, current, dict(max_tokens=1, temperature=0, extra_body=extras),
                  response, 'base_sequence_scoring')
        body = response.model_dump()
        tokens, rows = body['prompt_token_ids'], body['prompt_logprobs']
        start = len(tokens)-len(ids)
        if not ids or start < 1 or tokens[start:] != ids or len(rows) != len(tokens):
            raise ValueError('Canonical action token boundary mismatch')
        if prefix is None:
            prefix = tokens[:start]
        elif prefix != tokens[:start]:
            raise ValueError('Candidate likelihood contexts differ')
        probabilities = []
        for offset, token in enumerate(ids):
            row = rows[start+offset]
            entry = row.get(str(token), row.get(token)) if isinstance(row, dict) else None
            if not isinstance(entry, dict) or not math.isfinite(entry.get('logprob', float('nan'))):
                raise ValueError('True action-token logprob missing or nonfinite')
            probabilities.append(entry['logprob'])
        mean = sum(probabilities)/len(probabilities)
        logits.append(mean)
        details.append(dict(candidate_id=candidate['candidate_id'], mean_logprob=mean,
            action_tokens=len(ids), token_logprobs=probabilities,
            context_tokens=start, context_token_sha256=hashlib.sha256(json.dumps(prefix).encode()).hexdigest()))
    if image_prefix is not None:
        digest = hashlib.sha256(json.dumps(image_prefix).encode()).hexdigest()
        for detail in details:
            detail.update(image_count=len(image_prefix), image_prefix_sha256=digest)
    return logits, details
