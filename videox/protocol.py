"""One candidate = one native assistant response, including every call in its group."""

import copy
import json
import re
from dataclasses import dataclass
from pathlib import Path

from langchain.agents.middleware.types import ExtendedModelResponse
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from . import prompts as p
from .common import canonical


def text(message):
    if isinstance(message.content, str):
        return message.content
    return "\n".join(b if isinstance(b, str) else b.get("text", "") for b in message.content)


def unpack(message):
    raw = text(message)
    try:
        obj = json.loads(raw)
    except ValueError:
        return dict(success=False, error=raw or "Empty tool result")
    return obj if isinstance(obj, dict) else dict(success=False, error="Unexpected tool result")


def output_paths(data):
    if isinstance(data, dict):
        for k, v in data.items():
            if k == "output_path" and isinstance(v, str):
                yield v
            elif k == "output_paths" and isinstance(v, list):
                yield from (s for s in v if isinstance(s, str))
            else:
                yield from output_paths(v)
    elif isinstance(data, list):
        for item in data:
            yield from output_paths(item)


def normalized(call, specs):
    args = copy.deepcopy(call["args"])
    schema = specs.get(call["name"], {})
    for k, v in schema.get("properties", {}).items():
        if "default" in v:
            args.setdefault(k, v["default"])

    def normalize_numbers(value):
        if isinstance(value, dict):
            return {k: normalize_numbers(v) for k, v in value.items()}
        if isinstance(value, list):
            return [normalize_numbers(v) for v in value]
        if type(value) is float and value.is_integer():
            return int(value)
        return value

    return dict(name=call["name"], arguments=normalize_numbers(args))


def response_message(response):
    base = response.model_response if isinstance(response, ExtendedModelResponse) else response
    if len(base.result) != 1 or not isinstance(base.result[0], AIMessage):
        raise ValueError("One native assistant message expected")
    return base.result[0]


@dataclass
class Candidate:
    response: object
    action: dict

    @property
    def key(self):
        return canonical(self.action)


def parse(response, question, specs, *, restricted=None, allow_abstain=False, forced=False):
    message = response_message(response)
    end = message.response_metadata.get("finish_reason")
    if message.invalid_tool_calls or end not in ("tool_calls", "stop"):
        raise ValueError(f"Incomplete response or invalid tool JSON (finish_reason={end})")
    body = text(message).strip()
    if message.tool_calls:
        if forced:
            raise ValueError("Tool call after tools disabled")
        ids = [c.get("id") for c in message.tool_calls]
        if not all(ids) or len(set(ids)) != len(ids):
            raise ValueError("Missing or duplicate call IDs")
        if restricted and re.search(r"(?im)^\s*\**Answer\s*:", body):
            raise ValueError("Answer in a tool-only direction")
        calls = []
        for c in message.tool_calls:
            if not isinstance(c["args"], dict) or not c["name"]:
                raise ValueError("Expected tool name and argument object")
            if restricted and c["name"] not in restricted:
                raise ValueError("Tool outside the proposed family: " + c["name"])
            calls.append(normalized(c, specs))
        action = dict(tool_calls=calls)
    else:
        if end != "stop":
            raise ValueError("Empty tool group")
        if allow_abstain and body == "NO_ALTERNATIVE":
            return None
        if restricted:
            raise ValueError("Expected a tool-only group")
        # Both the ordinary and final-only prompt can yield a single option letter.
        last = body.splitlines()[-1].replace("*", "").strip() if body else ""
        match = re.fullmatch(
            r"(?:(?:Final )?Answer\s*[:：]\s*(?:Option\s*)?)?\(?([A-H])\)?[.\s]*", last, re.I
        )
        if not match or match[1].upper() not in question.letters:
            raise ValueError("End the reply with Answer: X using an available option")
        action = dict(final_answer=match[1].upper())
    canonical(action)
    return Candidate(response, action)


class History:
    """Derive just the applicable public fields from actual LangGraph exchanges."""

    def __init__(self, messages, specs):
        self.successes, self.diagnostics, self.files = [], [], set()
        self.index = {}
        step = 0
        for m in messages:
            if isinstance(m, AIMessage):
                step += 1
                for i, c in enumerate(m.tool_calls):
                    self.index[c["id"]] = (step, i, c)
            elif isinstance(m, ToolMessage):
                if m.tool_call_id not in self.index:
                    raise ValueError("Orphaned tool result")
                turn, i, c = self.index[m.tool_call_id]
                data = unpack(m)
                success = (
                    m.status != "error"
                    and not data.get("error")
                    and data.get("success") is not False
                    and not data.get("empty_response")
                    and not data.get("response_truncated")
                )
                base = dict(turn=turn, call_index=i, call=dict(name=c["name"], arguments=c["args"]))
                diag = {
                    k: data[k]
                    for k in (
                        "error",
                        "errors",
                        "warnings",
                        "warning",
                        "empty_response",
                        "response_truncated",
                        "finish_reason",
                    )
                    if k in data
                }
                status = "success" if success else "error"
                if success and data.get("errors"):
                    status = "partial"
                self.diagnostics.append(dict(**base, status=status, system=diag))
                if success:
                    self.files.update(output_paths(data))
                    self.successes.append(
                        dict(**base, feedback={k: v for k, v in data.items() if k != "vlm_usage"})
                    )
        self.specs = specs
        self.files = {s for s in self.files if Path(s).is_file()}

    def matches(self, action):
        matches = []
        for i, call in enumerate(action["tool_calls"]):
            for item in self.diagnostics:
                old = item["call"]
                if call == normalized(dict(name=old["name"], args=old["arguments"]), self.specs):
                    matches.append(dict(candidate_index=i, turn=item["turn"], call_index=item["call_index"]))
        return matches


def reviewed(messages, reviews):
    """Insert exactly once, only after all real results, only for surviving groups."""
    out = list(messages)
    for ids, grades in reviews:
        if not grades:
            continue
        for pos, msg in enumerate(out):
            if not isinstance(msg, AIMessage) or tuple(c["id"] for c in msg.tool_calls) != ids:
                continue
            results = out[pos + 1 : pos + 1 + len(ids)]
            if (
                len(results) == len(ids)
                and all(isinstance(t, ToolMessage) for t in results)
                and {t.tool_call_id for t in results} == set(ids)
            ):
                out.insert(pos + 1 + len(ids), HumanMessage(content=p.FEEDBACK + "\n" + canonical(grades)))
            break
    return out
