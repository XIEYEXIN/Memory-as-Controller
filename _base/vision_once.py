"""Same native visual content; one local vLLM call, explicit output and budget checks."""

import httpx

from _base.call_scope import call_seed
from videox.common import MARGIN, MAX_CONTEXT, THINK, VLM_OUTPUT


async def inspect_frames(endpoint, model, content, *, schema=None):
    result = dict(
        response="",
        finish_reason=None,
        error=None,
        model=model,
        attempted_models=[model],
        input_tokens=0,
        output_tokens=0,
    )
    fields = dict(model=model, messages=[dict(role="user", content=content)], chat_template_kwargs=THINK)
    try:
        async with httpx.AsyncClient(timeout=900, trust_env=False) as client:
            check = await client.post(
                endpoint.removesuffix("/v1/chat/completions") + "/tokenize",
                json=dict(**fields, add_generation_prompt=True),
            )
            check.raise_for_status()
            count = check.json()["count"]
            if count + VLM_OUTPUT + MARGIN > MAX_CONTEXT:
                raise ValueError(f"Vision context overflow: {count} input + {VLM_OUTPUT} output + {MARGIN}")
            if schema is not None:
                fields["response_format"] = dict(
                    type="json_schema", json_schema=dict(name="localize", strict=True, schema=schema)
                )
            response = await client.post(
                endpoint,
                json=dict(**fields, temperature=0.2, seed=call_seed(), max_tokens=VLM_OUTPUT, stream=False),
            )
            response.raise_for_status()
            data = response.json()
            choice = data["choices"][0]
            usage = data.get("usage") or {}
            result.update(
                finish_reason=choice.get("finish_reason"),
                input_tokens=usage.get("prompt_tokens", count),
                output_tokens=usage.get("completion_tokens", 0),
            )
            text = choice["message"].get("content")
            if choice.get("finish_reason") != "stop" or not isinstance(text, str) or not text.strip():
                # Record partial output only as a failed observation.
                result["response"] = text if isinstance(text, str) else ""
                raise ValueError(f"Incomplete vision response, finish_reason={choice.get('finish_reason')}")
            result["response"] = text
    except (httpx.HTTPError, ValueError, IndexError, KeyError, TypeError) as e:
        result["error"] = f"{type(e).__name__}: {str(e)[:200]}"
    return result
