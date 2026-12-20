"""Native graph wrapper. Only the selected assistant message reaches the tool node."""

import asyncio
import tempfile
import time
from collections import deque
from pathlib import Path

from deepagents.backends.filesystem import FilesystemBackend
from jsonschema import Draft202012Validator
from langchain.agents.middleware.types import AgentMiddleware, ExtendedModelResponse, ModelResponse
from langchain_core.exceptions import ContextOverflowError
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.utils.function_calling import convert_to_openai_tool
from langgraph.types import Command

from create_deep_agent import create_deep_agent

from . import prompts as p
from .common import BUILTINS, GRAPH_LIMIT, MODES, SYSTEM, TOOLS, canonical, digest
from .evidence import prepare
from .notool import direct
from .protocol import History, parse, response_message, reviewed, text, unpack
from .services import invocation
from .wire import LengthLimit, Planner

BETA = 2.0
MAX_SLOTS = 6
POOL_SIZE = 4
ERROR_FEEDBACK = (
    "[SYSTEM FEEDBACK] No tool was executed. {error}. "
    "Use the original tool interface with required inputs, or end with Answer: X."
)


def directory(question, seed):
    return digest([question.benchmark, question.qid, seed])[:20]


def axes(action):
    return ("N", "G") if "tool_calls" in action else ("S",)


def choose(records, bases):
    """Missing reviews are absent, not zero and not negative."""
    if not records:
        return None, "empty"
    all_negative = True
    for item, base in zip(records, bases, strict=True):
        values = [
            item["grades"][axis]["score"] for axis in axes(item["action"]) if item["grades"][axis] is not None
        ]
        if len(values) != len(axes(item["action"])) or not all(f == -1 for f in values):
            all_negative = False
        avg = sum(values) / len(values) if values else None
        item.update(
            z=base, F=avg, logit=(None if base is None else base if avg is None else base + BETA * avg)
        )
    if all_negative:
        return None, "all_answers_negative" if all(
            "final_answer" in i["action"] for i in records
        ) else "all_negative"
    if len(records) == 1:
        return 0, "singleton"
    return max(range(len(records)), key=lambda i: records[i]["logit"]), "argmax"


def validate_inputs(call, question, history, specs):
    """Keep file access inside one video and this question's completed tool outputs."""
    name, args = call["name"], call["args"]
    if name not in specs:
        raise ValueError(f"Unknown function {name}")
    validator = Draft202012Validator(dict(specs[name], additionalProperties=False))
    error = next(validator.iter_errors(args), None)
    if error:
        raise ValueError(error.message)
    for field in ("video_path", "file_path"):
        if field in args and args[field] != question.video:
            raise ValueError(f"{field} must exactly match the supplied video path")
    files = [args[k] for k in ("image_path", "image_path_a", "image_path_b") if k in args]
    files += list(args.get("image_paths", []))
    if any(f not in history.files for f in files):
        raise ValueError("Image path unavailable. Use an output_path from a completed earlier turn")
    output = args.get("output_name", "")
    if output and (Path(output).name != output or output in (".", "..") or "\\" in output):
        raise ValueError("output_name must be a plain filename")


class VideoController(AgentMiddleware):
    """One instance per question. History and media scopes are never shared across graphs."""

    def __init__(self, mode, wire, tools):
        if mode not in MODES or tuple(t.name for t in tools) != TOOLS:
            raise ValueError("Wrong variant or incomplete native toolkit")
        self.mode, self.wire = mode, wire
        self.question, self.master, self.trace = wire.question, wire.master, wire.trace
        self.schemas = [convert_to_openai_tool(t) for t in tools]
        self.specs = {s["function"]["name"]: s["function"]["parameters"] for s in self.schemas}
        self.reviews = deque(maxlen=2)
        self.turns = self.groups = self.calls = self.repairs = self.invalids = 0
        self.answer = None
        self.forced = False
        self.current = None
        self.completed_tools = {}

    def seed(self, *parts):
        return self.question.seed(self.master, self.turns + 1, *parts)

    async def awrap_tool_call(self, request, handler):
        call = request.tool_call
        index, history, step = self.current
        rank = index[call["id"]]
        seed = self.question.seed(self.master, step, "tool", rank)
        meta = dict(seed=seed, directory=f"{directory(self.question, self.master)}/{step}-{rank}")
        token = invocation.set(meta)
        started = time.monotonic()
        try:
            validate_inputs(call, self.question, history, self.specs)
            msg = await asyncio.wait_for(handler(request), timeout=1020)
            if not isinstance(msg, ToolMessage):
                raise ValueError("Unexpected MCP response")
            data = unpack(msg)
            if data.get("error") or data.get("success") is False:
                msg = msg.model_copy(update={"status": "error"})
        except Exception as exc:
            reason = f"{type(exc).__name__}: {str(exc)[:500]}"
            msg = ToolMessage(
                content=canonical(dict(success=False, error=reason)),
                status="error",
                tool_call_id=call["id"],
                name=call["name"],
            )
        finally:
            invocation.reset(token)
            self.trace.emit(
                "tool_timing",
                step=step,
                index=rank,
                name=call["name"],
                seed=seed,
                elapsed=time.monotonic() - started,
            )

        self.completed_tools[step, rank] = msg
        return msg

    def counts(self):
        return dict(
            turns=self.turns,
            groups=self.groups,
            calls=self.calls,
            invalids=self.invalids,
            repairs=self.repairs,
            forced=self.forced,
        )

    def commit(self, candidate, history, grades, route, selected=None):
        message = response_message(candidate.response)
        self.turns += 1
        ids = tuple(c["id"] for c in message.tool_calls)
        if ids:
            self.current = ({cid: i for i, cid in enumerate(ids)}, history, self.turns)
            self.groups += 1
            self.calls += len(ids)
            self.reviews.append((ids, {k: g for k, g in grades.items() if g is not None}))
        else:
            self.answer = candidate.action["final_answer"]
        self.trace.emit(
            "selected",
            step=self.turns,
            route=route,
            candidate=selected,
            content=text(message),
            calls=message.tool_calls,
            answer=self.answer,
        )
        return candidate.response

    def invalid(self, response, error):
        self.turns += 1
        self.invalids += 1
        message = response_message(response)
        feedback = ERROR_FEEDBACK.format(error=error)
        self.trace.emit("invalid", step=self.turns, error=error, forced=self.forced, content=text(message))
        # Never submit partial calls or manufacture ToolMessages for unexecuted actions.
        result = ModelResponse(result=[AIMessage(content=text(message) or "[Incomplete reply]")])
        if self.forced:
            return result
        return ExtendedModelResponse(
            model_response=result,
            command=Command(update={"messages": [HumanMessage(content=feedback)], "jump_to": "model"}),
        )

    async def grade(self, candidates, history, remaining):
        records = []
        images = []
        if candidates:
            images, meta = await asyncio.to_thread(prepare, history)
            self.trace.emit("review_media", step=self.turns + 1, **meta)
        for i, c in enumerate(candidates):
            grades, errors = {}, {}
            for axis in axes(c.action):
                messages = p.review_messages(
                    axis, self.question, c.action, history, remaining, self.schemas, images
                )
                try:
                    grades[axis] = await self.wire.review(axis, messages, self.seed("review", i, axis))
                except Exception as exc:
                    grades[axis] = None
                    errors[axis] = f"{type(exc).__name__}: {str(exc)[:280]}"
            records.append(dict(id=i, action=c.action, grades=grades, errors=errors))
        return records

    async def awrap_model_call(self, request, handler):
        history = History(request.state["messages"], self.specs)
        remaining = request.state["remaining_steps"]
        self.forced = not request.tools and request.tool_choice == "none"
        if self.forced != (remaining <= 4):
            raise RuntimeError("The native graph budget and exposed tools disagree")
        if not self.forced and tuple(t.name for t in request.tools) != TOOLS:
            raise RuntimeError("Unexpected tool set")
        ctx = reviewed(request.messages, self.reviews)
        # The native history backup exists, but this profile has no filesystem tool.
        for i, m in enumerate(ctx):
            if isinstance(m, HumanMessage) and m.additional_kwargs.get("lc_source") == "summarization":
                note = "The full conversation history has been saved to "
                ctx[i] = m.model_copy(
                    update={
                        "content": "\n".join(
                            line for line in text(m).splitlines() if not line.startswith(note)
                        )
                    }
                )
        # Native summaries can replace early exchanges. Keep the original question identifiable.
        if not any(isinstance(m, HumanMessage) and text(m) == self.question.prompt() for m in ctx):
            ctx.insert(0, HumanMessage(content=self.question.prompt()))

        async def generate(role, temperature, suffix=None, slot=0):
            msgs = ctx + ([HumanMessage(content=suffix)] if suffix else [])
            seed = self.seed("planner", slot)
            return await handler(
                request.override(
                    messages=msgs,
                    model_settings={
                        **request.model_settings,
                        "temperature": temperature,
                        "video_role": role,
                        "seed": seed,
                    },
                )
            )

        if self.mode == "react" or self.forced:
            response = await generate("forced" if self.forced else "planner", 0.1)
            try:
                chosen = parse(response, self.question, self.specs, forced=self.forced)
            except ValueError as exc:
                return self.invalid(response, str(exc))
            return self.commit(chosen, history, {}, "forced" if self.forced else "react")

        candidates, keys, attempts = [], set(), []
        for slot in range(MAX_SLOTS):
            if len(candidates) == POOL_SIZE:
                break
            restriction = None
            if self.mode == "v3-fixed" and slot in p.FAMILIES:
                restriction = p.FAMILIES[slot][0]
                if any(t["name"] in restriction for c in candidates for t in c.action.get("tool_calls", [])):
                    attempts.append(dict(slot=slot, status="covered"))
                    continue
            suffix = p.proposal(self.mode, slot, [c.action for c in candidates])
            attempt = dict(slot=slot)
            attempts.append(attempt)
            response = await generate("alternative" if slot else "anchor", 1.0 if slot else 0.0, suffix, slot)
            try:
                c = parse(response, self.question, self.specs, restricted=restriction, allow_abstain=slot > 0)
            except ValueError as exc:
                m = response_message(response)
                attempt.update(
                    status="invalid",
                    error=str(exc),
                    calls=m.tool_calls,
                    invalid_calls=m.invalid_tool_calls,
                    content=text(m)[-320:],
                )
                continue
            if c is None:
                attempt.update(status="abstained")
            elif c.key in keys:
                attempt.update(
                    status="duplicate", id=next(i for i, x in enumerate(candidates) if x.key == c.key)
                )
            else:
                attempt.update(status="accepted", id=len(candidates))
                keys.add(c.key)
                candidates.append(c)
        step = self.turns + 1
        bases = (
            await self.wire.score(request, ctx, candidates, self.schemas, step)
            if len(candidates) > 1
            else [None] * len(candidates)
        )
        records = await self.grade(candidates, history, remaining)
        index, reason = choose(records, bases)
        self.trace.emit(
            "decision",
            step=step,
            remaining=remaining,
            attempts=attempts,
            candidates=records,
            selected=index,
            route=reason,
        )
        if index is not None:
            return self.commit(candidates[index], history, records[index]["grades"], reason, index)

        self.repairs += 1
        packet = dict(
            reason=reason,
            candidates=[{k: r[k] for k in ("id", "action", "grades")} for r in records],
            attempts=[
                {k: v for k, v in a.items() if k in ("slot", "status", "id", "calls", "error")}
                for a in attempts
            ],
        )
        response = await generate("repair", 0.5, p.REPAIR + "\n" + canonical(packet), MAX_SLOTS)
        try:
            repaired = parse(response, self.question, self.specs)
        except ValueError as exc:
            return self.invalid(response, str(exc))
        return self.commit(repaired, history, {}, "repair")


def log_tools(trace, results):
    for m in results:
        trace.emit("tool_result", call_id=m.tool_call_id, name=m.name, status=m.status, feedback=unpack(m))


async def length_fallback(controller, exc):
    """Only reached when the graph cannot continue after native context handling."""
    wire = controller.wire
    reason = f"{type(exc).__name__}: {str(exc)[:380]}"
    counts = controller.counts()
    wire.trace.emit("fallback_start", reason=reason, counts=counts)
    error = None
    try:
        # direct builds a single fresh user message and uses the standalone no-tool seed.
        answer = (await direct(wire))["answer"]
        if answer is None:
            error = "No valid no-tool answer"
    except Exception as failure:
        answer = None
        error = f"{type(failure).__name__}: {str(failure)[:380]}"
    wire.trace.emit("fallback_end", answer=answer, error=error)
    return dict(**counts, answer=answer, fallback="notool", fallback_reason=reason, fallback_error=error)


async def execute(mode, wire, tools, limit=GRAPH_LIMIT):
    controller = VideoController(mode, wire, tools)
    with tempfile.TemporaryDirectory(prefix="videox-summary-") as store:
        graph = create_deep_agent(
            model=Planner.local(wire),
            tools=tools,
            system_prompt=SYSTEM,
            disabled_builtin_tools=BUILTINS,
            recursion_limit=limit,
            enable_budget_warning=True,
            middleware=[controller],
            backend=FilesystemBackend(root_dir=store, virtual_mode=True),
        )
        q = wire.question
        config = {"recursion_limit": limit, "configurable": {"thread_id": directory(q, wire.master)}}
        try:
            state = await graph.ainvoke({"messages": [HumanMessage(content=q.prompt())]}, config=config)
        except (ContextOverflowError, LengthLimit) as exc:
            log_tools(wire.trace, (controller.completed_tools[k] for k in sorted(controller.completed_tools)))
            return await length_fallback(controller, exc)
    results = [m for m in state["messages"] if isinstance(m, ToolMessage)]
    if len(results) != controller.calls:
        raise RuntimeError("Missing or unexpected tool results in graph history")
    log_tools(wire.trace, results)
    if not controller.answer and not controller.forced:
        raise RuntimeError("Unexpected native graph termination")
    return dict(answer=controller.answer, **controller.counts())
