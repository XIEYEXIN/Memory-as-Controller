"""Run a fixed local cohort. Use one process per method, seed and cohort."""

import argparse
import asyncio
import fcntl
import gzip
import hashlib
import json
import shutil
import time
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from pathlib import Path

import httpx
from langchain_core.utils.function_calling import convert_to_openai_tool

from .common import (
    GRAPH_LIMIT,
    MAX_CONTEXT,
    MODEL,
    MODES,
    ROOT,
    SYSTEM,
    THINK,
    TOOLS,
    Question,
    Trace,
    canonical,
    digest,
)
from .controller import execute
from .notool import PROFILE, direct
from .services import services
from .wire import ServiceFault, Wire, local_endpoint

BENCHMARKS = ("lvbench", "videomme-long", "videomme-v2")


@dataclass(frozen=True)
class Case:
    public: Question
    target: str


def cohort(folder):
    """Labels remain in this module. Validate the archived user prompts byte for byte."""
    manifest = json.loads((folder / "manifest.json").read_text())
    public = json.loads((folder / "cohort.json").read_text())
    rows = manifest["samples"]
    if len(rows) != 100 or len(public) != len(rows) or manifest["benchmark"] != folder.name:
        raise ValueError("Expected a complete frozen 100-question cohort")
    cases, seen = [], set()
    for row, item in zip(rows, public, strict=True):
        q = Question(
            folder.name, str(row["question_id"]), row["video_path"], row["query"], tuple(row["options"])
        )
        if q.qid in seen or q.qid != str(item["question_id"]) or q.prompt() != item["prompt"]:
            raise ValueError(f"Frozen prompt mismatch or duplicate ID: {q.qid}")
        if not Path(q.video).is_file() or not Path(q.video).is_absolute():
            raise FileNotFoundError(q.video)
        answer = row["answer_index"]
        if type(answer) is not int or not 0 <= answer < len(q.letters):
            raise ValueError("Invalid answer key")
        seen.add(q.qid)
        cases.append(Case(q, q.letters[answer]))
    return cases


def source_hash():
    files = [
        ROOT / n
        for n in ("SYSTEM_PROMPT.md", "requirements.lock", "create_deep_agent.py", "tools/catalog.json")
    ]
    for d in ("videox", "_base", "_tool_defs", "utils", "tools", "scripts"):
        files.extend(f for f in (ROOT / d).rglob("*") if f.suffix in (".py", ".yaml", ".sh"))
    return digest(
        [(str(f.relative_to(ROOT)), hashlib.sha256(f.read_bytes()).hexdigest()) for f in sorted(files)]
    )


def write_json(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(canonical(obj) + "\n")
    tmp.replace(path)


@contextmanager
def lock(folder):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / ".lock").open("a") as fp:
        fcntl.flock(fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


async def preflight(url, tools):
    """Check API readiness and auto-function support without starting a generation."""
    url = local_endpoint(url)
    schemas = [convert_to_openai_tool(t) for t in tools or ()]
    if tools is not None and tuple(s["function"]["name"] for s in schemas) != TOOLS:
        raise ServiceFault("Native tool set mismatch")
    async with httpx.AsyncClient(trust_env=False, timeout=60) as client:
        version = (await client.get(url.removesuffix("/v1") + "/version")).raise_for_status().json()
        models = (await client.get(url + "/models")).raise_for_status().json()["data"]
        if version.get("version") != "0.18.1" or not any(
            m["id"] == MODEL and m.get("max_model_len") == MAX_CONTEXT for m in models
        ):
            raise ServiceFault("Expected vLLM 0.18.1, Qwen3.5-9B and context 65536")
        if tools is None:
            return dict(vllm=version["version"], model=MODEL, notool=PROFILE)
        body = dict(
            model=MODEL,
            max_tokens=1,
            tool_choice="auto",
            tools=schemas,
            chat_template_kwargs=THINK,
            messages=[dict(role="system", content=SYSTEM), dict(role="user", content="Check duration.")],
        )
        response = await client.post(url + "/chat/completions/render", json=body)
        if response.status_code != 200:
            raise ServiceFault(f"Auto tool support failed at render preflight: {response.text[:300]}")
        return dict(vllm=version["version"], model=MODEL, tools_sha256=digest(schemas))


def recover_fallback(folder, index, case, signature):
    """A crash after fallback_start must never cause a second generation."""
    path = max((folder / "traces").glob(f"{index:03d}-*.jsonl.gz"), default=None)
    if path is None:
        return None
    start = result = None
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        first = next(stream, None)
        if first is None:
            return None
        begin = last = json.loads(first)
        if begin.get("qid") != case.public.qid or begin.get("protocol") != signature:
            raise RuntimeError("Uncommitted trace does not match protocol")
        for line in stream:
            last = json.loads(line)
            if last["event"] == "fallback_start":
                start = last
            elif start and last["event"] in ("direct", "fallback_end"):
                result = last
    if start is None:
        return None
    answer = result["answer"] if result else None
    error = result.get("error") if result else "Interrupted during no-tool fallback"
    if last["event"] != "ended":
        Trace(path).emit("ended", answer=answer, forced=start["counts"]["forced"], recovered=True)
    return dict(
        **start["counts"],
        qid=case.public.qid,
        protocol=signature,
        answer=answer,
        correct=answer == case.target,
        fallback="notool",
        fallback_reason=start["reason"],
        fallback_error=error,
        recovered=True,
        elapsed=last["time"] - begin["time"],
        trace=str(path.relative_to(folder)),
    )


async def run(args):
    cases = cohort(ROOT / "data" / "crossbench" / args.benchmark)
    if args.check:
        print(
            f"{args.benchmark}: {len(cases)} matching prompts and videos, {len(set(c.public.video for c in cases))} unique videos."
        )
        return
    url = local_endpoint(args.url)
    folder = ROOT / "results" / MODEL / args.benchmark / args.mode / f"seed-{args.seed}"
    scratch = ROOT / "runtime" / "media" / digest([MODEL, args.benchmark, args.mode, args.seed])[:16]
    with lock(folder):
        async with nullcontext() if args.mode == "notool" else services(url, MODEL, scratch) as tools:
            live = await preflight(url, tools)
            meta = dict(
                **live,
                source_sha256=source_hash(),
                mode=args.mode,
                seed=args.seed,
                graph_limit=0 if tools is None else GRAPH_LIMIT,
                cohort_sha256=digest([(c.public.qid, c.public.prompt(), c.target) for c in cases]),
            )
            protocol = folder / "protocol.json"
            if protocol.exists() and json.loads(protocol.read_text()) != meta:
                raise RuntimeError("Protocol changed. Isolate results before resuming")
            write_json(protocol, meta)
            records = []
            completed = 0
            for i, case in enumerate(cases):
                q = case.public
                output = folder / f"{i:03d}.json"
                if output.is_file():
                    record = json.loads(output.read_text())
                    if record["qid"] != q.qid or record["protocol"] != digest(meta):
                        raise RuntimeError("Stored sample does not match protocol")
                    records.append(record)
                    continue
                if args.limit and completed >= args.limit:
                    continue
                if tools is not None:
                    recovered = recover_fallback(folder, i, case, digest(meta))
                    if recovered is not None:
                        write_json(output, recovered)
                        records.append(recovered)
                        completed += 1
                        continue
                trace = Trace(folder / "traces" / f"{i:03d}-{time.time_ns()}.jsonl.gz")
                trace.emit("begin", qid=q.qid, protocol=digest(meta))
                service = Wire(url, trace, q, args.seed)
                started = time.monotonic()
                try:
                    result = (
                        await direct(service) if tools is None else await execute(args.mode, service, tools)
                    )
                except Exception as exc:
                    trace.emit("infrastructure_error", error=f"{type(exc).__name__}: {str(exc)[:500]}")
                    raise
                finally:
                    await service.client.aclose()
                    if scratch.exists():
                        shutil.rmtree(scratch)
                record = dict(
                    qid=q.qid,
                    protocol=digest(meta),
                    **result,
                    correct=result["answer"] == case.target,
                    elapsed=time.monotonic() - started,
                    trace=str(trace.path.relative_to(folder)),
                )
                trace.emit("ended", answer=result["answer"], forced=result["forced"])
                write_json(output, record)
                records.append(record)
                completed += 1
                print(
                    f"{args.mode} {args.benchmark} {args.seed} {len(records)}/{len(cases)} {q.qid} "
                    f"correct={record['correct']} turns={result['turns']} calls={result['calls']}",
                    flush=True,
                )
            totals = {
                field: sum(r[field] for r in records)
                for field in ("correct", "turns", "groups", "calls", "forced", "repairs", "invalids")
            }
            summary = dict(
                **totals,
                n=len(records),
                target=len(cases),
                missing_answers=sum(r["answer"] is None for r in records),
                length_fallbacks=sum(r.get("fallback") == "notool" for r in records),
                length_fallback_correct=sum(r["correct"] for r in records if r.get("fallback") == "notool"),
            )
            write_json(folder / "summary.json", summary)
            print(canonical(summary))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--benchmark", required=True, choices=BENCHMARKS)
    ap.add_argument("--mode", choices=("notool", *MODES), default="react")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--url", default="http://127.0.0.1:19860/v1")
    ap.add_argument("--limit", type=int, help="Maximum NEW cases, in frozen order")
    ap.add_argument("--check", action="store_true", help="Check files, IDs and prompt equality only")
    args = ap.parse_args()
    if args.limit is not None and args.limit < 1:
        ap.error("--limit must be positive")
    if not 0 <= args.seed < 2**32:
        ap.error("--seed must be an unsigned 32-bit integer")
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
