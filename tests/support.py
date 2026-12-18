"""Test-only loopback server. Real LangChain, LangGraph and stdio MCP, synthetic model outputs."""

import json
import traceback
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import cv2
import numpy as np

from videox.common import MODEL, Question, canonical
from videox.controller import execute
from videox.wire import Wire


def clip(folder):
    path = Path(folder).absolute() / "clip.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (192, 128))
    assert writer.isOpened()
    for i in range(42):
        img = np.full((128, 192, 3), 30 if i < 20 else 210, np.uint8)
        cv2.rectangle(img, (10 + i, 15), (72 + i, 70), (0, 0, 255), -1)
        writer.write(img)
    writer.release()
    return Question(
        "fixture",
        "q1",
        str(path),
        "What color is the square?",
        ("A. Red", "B. Blue", "C. Green", "D. Yellow"),
    )


def calls(*pairs, content="I will inspect the evidence."):
    return dict(
        content=content,
        tool_calls=[dict(type="function", function=dict(name=n, arguments=json.dumps(a))) for n, a in pairs],
    )


def answer(letter="A"):
    return dict(content="The observation supports this option.\nAnswer: " + letter)


def duration(q):
    return "get_video_duration", {"file_path": q.video}


def extract(q, sec=0.4):
    return "extract_frame", {"video_path": q.video, "time_sec": sec}


class Events:
    def __init__(self):
        self.events = []

    def emit(self, name_of_event, **kwargs):
        self.events.append(dict(event=name_of_event, **kwargs))

    def get(self, name):
        return [e for e in self.events if e["event"] == name]


class Mock:
    def __init__(self):
        self.requests = []
        self.scripts = []
        self.vision = []
        self.review = lambda axis, data: -1 if axis == "S" and not data["information"] else 1
        self.failures = []
        self.corrupt = None
        self.tokens = lambda s: [ord(x) for x in s]
        self.custom = None
        self.z = lambda action: -0.1
        self.serial = 0

    def respond(self, path, data):
        if path == "/version":
            return {"version": "0.18.1"}
        if path == "/v1/chat/completions/render":
            assert data["tool_choice"] == "auto" and len(data["tools"]) == 14
            return {"token_ids": [1, 2]}
        if path == "/v1/models":
            return dict(data=[dict(id=MODEL, max_model_len=65536)])
        if path == "/tokenize" and "prompt" in data:
            ids = self.tokens(data["prompt"])
            return {"tokens": ids, "count": len(ids)}
        assert data["chat_template_kwargs"] == {"enable_thinking": False}
        msgs = data["messages"]
        last = msgs[-1]["content"]
        ids = [443, 3, 5]
        if data.get("continue_final_message"):
            if self.corrupt == "prefix" and "final_answer" in last:
                ids[0] = 33
            ids += self.tokens(last)
            if self.corrupt == "tail":
                ids[-1] = 12345
        if path == "/tokenize":
            return {"tokens": ids, "count": len(ids)}
        assert path == "/v1/chat/completions"
        assert data.get("stream") is False and type(data["seed"]) is int
        self.serial += 1
        output, finish, extra = {}, None, {}
        if "prompt_logprobs" in data:
            role = "base"
            assert data["max_tokens"] == 1 and data["tool_choice"] == "none"
            output = dict(content="")
            score = self.z(json.loads(last))
            rows = [None] + [{str(t): dict(logprob=score)} for t in ids[1:]]
            if self.corrupt == "row":
                rows[-1] = {}
            extra = dict(prompt_logprobs=rows, prompt_token_ids=ids)
        elif "response_format" in data and isinstance(last, list):
            role = "vlm"
            output, finish = (
                self.vision.pop(0)
                if self.vision
                else (dict(content='{"matches":[2],"evidence":"A red square is visible."}'), "stop")
            )
        elif "response_format" in data:
            from videox.prompts import RUBRICS

            role = next(k for k, v in RUBRICS.items() if msgs[0]["content"].startswith(v))
            grade = self.review(role, json.loads(last))
            if grade is None:
                output, finish = dict(content='{"score":'), "length"
            else:
                output = dict(
                    content=canonical(
                        dict(
                            score=grade,
                            evaluation="Review " + role + ".",
                            suggestion="Check a useful detail.",
                        )
                    )
                )
        elif isinstance(last, list):
            role = "vlm"
            assert any(b["type"] == "image_url" for b in last)
            output, finish = (
                self.vision.pop(0) if self.vision else (dict(content="The square is red."), "stop")
            )
        elif data["max_tokens"] == 2048:
            role = "summary"
            output = dict(content="There was a red square.")
        else:
            role = "planner"
            assert self.scripts or self.custom, str([x.get("role") for x in msgs])
            script = self.custom if self.custom else self.scripts.pop(0)
            output = script(data) if callable(script) else script
            if isinstance(output, tuple):
                output, finish = output
            for i, c in enumerate(output.get("tool_calls", [])):
                c["id"] = f"call-{self.serial}-{i}"
        self.requests.append((role, data))
        return dict(
            id=f"chatcmpl-{self.serial}",
            object="chat.completion",
            model=MODEL,
            created=124,
            choices=[
                dict(
                    index=0,
                    message={"role": "assistant", **output},
                    finish_reason=finish or ("tool_calls" if output.get("tool_calls") else "stop"),
                )
            ],
            usage=dict(prompt_tokens=len(ids), completion_tokens=3, total_tokens=len(ids) + 3),
            **extra,
        )

    def bodies(self, role):
        return [d for r, d in self.requests if r == role]


@contextmanager
def endpoint(mock):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            try:
                data = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))) or b"{}")
                info = json.dumps(mock.respond(self.path, data)).encode()
            except Exception:
                mock.failures.append(traceback.format_exc())
                self.send_error(500)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(info)))
            self.end_headers()
            self.wfile.write(info)

        do_GET = do_POST

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    t = Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()
        server.server_close()
        t.join()
        if mock.failures:
            raise AssertionError("\n".join(mock.failures[:3]))


async def play(mode, url, tools, question, limit=125, seed=42):
    trace = Events()
    wire = Wire(url, trace, question, seed)
    try:
        result = await execute(mode, wire, tools, limit)
        return result, trace
    finally:
        await wire.client.aclose()
