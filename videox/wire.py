"""OpenAI-compatible, local-only vLLM requests for the native LangChain graph."""

import json
import math
import time
from urllib.parse import urlsplit

import httpx
from jsonschema import validate
from langchain_core.exceptions import ContextOverflowError
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_openai import ChatOpenAI
from pydantic import Field

from . import prompts
from .common import MARGIN, MAX_CONTEXT, MODEL, PLANNER_OUTPUT, REVIEW_OUTPUT, SUMMARY_OUTPUT, THINK, digest
from .protocol import text


class ServiceFault(RuntimeError):
    """Model or scoring infrastructure failed. Never convert this to a guess."""


class LengthLimit(ServiceFault):
    """A verified token limit blocked a required request or truncated the summary."""


def local_endpoint(url):
    parts = urlsplit(url)
    if (
        parts.scheme != "http"
        or parts.hostname not in ("localhost", "127.0.0.1", "::1")
        or parts.path != "/v1"
        or parts.query
        or parts.fragment
        or parts.username
        or not parts.port
    ):
        raise ValueError("Expected a local http://127.0.0.1:PORT/v1 endpoint")
    return url


def flatten(messages):
    return [m.model_copy(update={"content": text(m)}) if isinstance(m, ToolMessage) else m for m in messages]


def budget_tokens(body):
    fields = (
        "model",
        "messages",
        "tools",
        "chat_template_kwargs",
        "add_generation_prompt",
        "continue_final_message",
    )
    return {key: body[key] for key in fields if key in body}


class Wire:
    def __init__(self, url, trace, question, master):
        self.url = local_endpoint(url)
        self.trace, self.question, self.master = trace, question, master
        self.client = httpx.AsyncClient(timeout=httpx.Timeout(900, connect=10), trust_env=False)
        self.summary_count = 0

    async def post(self, path, data):
        try:
            r = await self.client.post(self.url.removesuffix("/v1") + path, json=data)
            r.raise_for_status()
            return r.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ServiceFault(f"{path} {type(exc).__name__}: {str(exc)[:240]}") from exc

    async def complete(self, body, role):
        body = dict(body, chat_template_kwargs=THINK, stream=False)
        body.pop("stream_options", None)
        if "max_completion_tokens" in body:
            body["max_tokens"] = body.pop("max_completion_tokens")
        start = time.monotonic()
        record = dict(
            role=role,
            temperature=body["temperature"],
            max_tokens=body["max_tokens"],
            seed=body["seed"],
            request_sha256=digest(body),
        )
        try:
            tokens = await self.post("/tokenize", budget_tokens(body))
            if (
                role in ("N", "S")
                and tokens["count"] + body["max_tokens"] + MARGIN > MAX_CONTEXT
                and len(body["messages"]) == 3
                and isinstance(body["messages"][1]["content"], list)
            ):
                record["image_context_overflow"] = tokens["count"]
                body = dict(body, messages=[body["messages"][0], body["messages"][-1]])
                record["request_sha256"] = digest(body)
                tokens = await self.post("/tokenize", budget_tokens(body))
            if role in ("N", "G", "S"):
                record["image_count"] = sum(
                    part["type"] == "image_url"
                    for m in body["messages"]
                    if isinstance(m["content"], list)
                    for part in m["content"]
                )
            record["prompt_tokens"] = tokens["count"]
            if tokens["count"] + body["max_tokens"] + MARGIN > MAX_CONTEXT:
                # Only an unsampled first proposal can ask the native middleware to summarize.
                fault = ContextOverflowError if role in ("planner", "anchor", "forced") else LengthLimit
                raise fault(f"{role}: {tokens['count']} + {body['max_tokens']} + {MARGIN} > {MAX_CONTEXT}")
            output = await self.post("/v1/chat/completions", body)
            record["usage"] = output.get("usage", {})
            record["finish_reason"] = output["choices"][0].get("finish_reason")
            if role == "base" and output.get("prompt_token_ids") != tokens.get("tokens"):
                raise ServiceFault("Score tokens disagree with /tokenize rendering")
            return output
        except Exception as exc:
            record["error"] = str(exc)[:380]
            raise
        finally:
            self.trace.emit("model", **record, elapsed=time.monotonic() - start)

    async def review(self, axis, messages, seed):
        out = await self.complete(
            dict(
                model=MODEL,
                messages=messages,
                temperature=0.1,
                seed=seed,
                max_tokens=REVIEW_OUTPUT,
                response_format=prompts.RESPONSE,
            ),
            axis,
        )
        c = out["choices"][0]
        if c["finish_reason"] != "stop":
            raise ValueError(f"Incomplete review: {c['finish_reason']}")
        obj = json.loads(c["message"]["content"])
        validate(obj, prompts.SCHEMA)
        if type(obj["score"]) is not int or any(
            not obj[k].strip() or len(obj[k].strip().splitlines()) != 1 for k in ("evaluation", "suggestion")
        ):
            raise ValueError("Expected an integer score and two nonempty single-line fields")
        return obj

    async def score(self, request, history, candidates, schemas, step):
        """Teacher-force the complete canonical action, checking every token and the full prefix."""
        context = ([request.system_message] if request.system_message else []) + list(history)
        context.append(HumanMessage(content=prompts.SCORE))
        expected = None
        scores = []
        for i, candidate in enumerate(candidates):
            ids = (
                await self.post(
                    "/tokenize", dict(model=MODEL, prompt=candidate.key, add_special_tokens=False)
                )
            )["tokens"]
            body = request.model._get_request_payload(
                flatten(context + [AIMessage(content=candidate.key)]), tools=schemas, tool_choice="none"
            )
            body.pop("max_completion_tokens", None)
            body.update(
                temperature=0,
                seed=self.question.seed(self.master, step, "base", i),
                continue_final_message=True,
                add_generation_prompt=False,
                max_tokens=1,
                prompt_logprobs=1,
                return_token_ids=True,
                detokenize=False,
            )
            out = await self.complete(body, "base")
            full, rows = out["prompt_token_ids"], out["prompt_logprobs"]
            start = len(full) - len(ids)
            if not ids or start < 1 or full[start:] != ids or len(rows) != len(full):
                raise ServiceFault("Incomplete or misaligned canonical action")
            if expected is None:
                expected = full[:start]
            elif full[:start] != expected:
                raise ServiceFault("Unequal base-scoring prefixes")
            values = []
            for j, t in enumerate(ids, start):
                val = (rows[j] or {}).get(str(t), {}).get("logprob")
                if type(val) not in (float, int) or not math.isfinite(val) or val > 1e-5:
                    raise ServiceFault(f"Missing or invalid prompt logprob at {j} for {t}")
                values.append(val)
            z = math.fsum(values) / len(values)
            scores.append(z)
            self.trace.emit(
                "base",
                step=step,
                candidate=i,
                token_ids=ids,
                logprobs=values,
                z=z,
                prefix_tokens=start,
                prefix_sha256=digest(expected),
            )
        return scores


class Planner(ChatOpenAI):
    wire: object = Field(exclude=True)

    def with_retry(self, **kwargs):
        # LangChain would otherwise wrap the native automatic summarizer in three attempts.
        # The protocol allows a single generation for every independent request.
        return self

    @classmethod
    def local(cls, wire):
        return cls(
            wire=wire,
            model=MODEL,
            base_url=wire.url,
            api_key="local-unauthenticated",
            streaming=False,
            use_responses_api=False,
            max_retries=0,
            temperature=0.1,
            max_tokens=PLANNER_OUTPUT,
            profile={
                "max_input_tokens": MAX_CONTEXT - PLANNER_OUTPUT - MARGIN,
                "max_output_tokens": PLANNER_OUTPUT,
                "tool_calling": True,
            },
        )

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        role = kwargs.pop("video_role", "summary")
        if role == "summary":
            self.wire.summary_count += 1
            kwargs.update(
                temperature=0.1,
                seed=self.wire.question.seed(self.wire.master, self.wire.summary_count, "summary"),
            )
        body = self._get_request_payload(flatten(messages), stop=stop, **kwargs)
        if role == "summary":
            body.pop("max_completion_tokens", None)
            body["max_tokens"] = SUMMARY_OUTPUT
        result = await self.wire.complete(body, role)
        if role == "summary":
            c = result["choices"][0]
            if c.get("finish_reason") == "length":
                raise LengthLimit(f"summary: finish_reason=length at {SUMMARY_OUTPUT} tokens")
            if c.get("finish_reason") != "stop" or not (c["message"].get("content") or "").strip():
                raise ServiceFault("Summary failed or truncated")
            self.wire.trace.emit("summary", content=c["message"]["content"])
        return self._create_chat_result(result)
