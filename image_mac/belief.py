"""Read a multiple-choice preference without proposing an executable answer."""
import math
from . import prompts

QUERY = """Based on the original images and actual observations so far, which option is most likely correct? Use the question's option letters. A planned action or a reviewer comment is not an observation. Give only the single best option letter after Answer:"""


def messages(context):
    # Do not feed temporary tool reviews back into the option distribution.
    history = [m for m in context if not (
        m['role']=='user' and isinstance(m.get('content'),str)
        and m['content'].startswith(prompts.REVIEW))]
    return [*history,dict(role='user',content=QUERY),dict(role='assistant',content='Answer:')]


def probabilities(logs):
    if len(logs)<2 or not all(math.isfinite(x) for x in logs.values()):
        raise ValueError('Expected at least two finite option logprobs')
    largest = max(logs.values())
    weights = {k:math.exp(v-largest) for k,v in logs.items()}
    total = sum(weights.values())
    return {k:w/total for k,w in weights.items()}


async def read(wire,context,letters):
    """Read top-20 at Answer:, then teacher-force any absent letters at the exact prefix."""
    if len(set(letters))!=len(letters) or len(letters)<2:
        raise ValueError('Expected distinct option letters')
    ids = {}
    for letter in letters:
        suffix = (await wire.post('/tokenize',dict(prompt=' '+letter,add_special_tokens=False)))['tokens']
        if len(suffix)!=1 or suffix[0] in ids.values():
            raise ValueError(f'Expected a unique single token for option {letter}')
        ids[letter] = suffix[0]
    args = dict(continue_final_message=True,add_generation_prompt=False,return_token_ids=True,
                chat_template_kwargs={'enable_thinking':False},temperature=0,max_tokens=1)
    prefix = messages(context)
    reply = await wire.post('/v1/chat/completions',dict(args,messages=prefix,logprobs=True,
                            top_logprobs=20,return_tokens_as_token_ids=True))
    tokens = reply['prompt_token_ids']
    rows = reply['choices'][0]['logprobs']['content']
    if len(rows)!=1 or not tokens:
        raise ValueError('Missing next-token distribution')
    top = {row['token']:row['logprob'] for row in rows[0]['top_logprobs']}
    logs,missing = {},[]
    for k,tid in ids.items():
        key = f'token_id:{tid}'
        if key in top:
            logs[k] = top[key]
            continue
        missing.append(k)
        full = [*prefix[:-1],dict(role='assistant',content='Answer: '+k)]
        scored = await wire.post('/v1/chat/completions',dict(args,messages=full,prompt_logprobs=1,
                                                              detokenize=False))
        if (scored['prompt_token_ids'] != tokens+[tid] or
                len(scored['prompt_logprobs'])!=len(tokens)+1):
            raise ValueError('Option token boundary or prefix mismatch')
        logs[k] = scored['prompt_logprobs'][-1][str(tid)]['logprob']
    q = probabilities(logs)
    wire.emit('belief',logprobs=logs,probabilities=q,teacher_forced=missing)
    return q
