"""End-to-end graph tests. All tools use the original MCP standard-I/O transport."""

import json

import pytest
import pytest_asyncio

from videox import prompts as p
from videox.common import MODEL, SYSTEM, TOOLS, canonical
from videox.services import services
from videox.wire import ServiceFault

from .support import Mock, answer, calls, clip, duration, endpoint, extract, play

pytestmark = pytest.mark.asyncio(loop_scope="module")


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def native(tmp_path_factory):
    mock = Mock()
    base = tmp_path_factory.mktemp("native")
    q = clip(base)
    with endpoint(mock) as url:
        async with services(url, MODEL, base / "out") as tools:
            yield mock, url, tools, q


@pytest.fixture
def rig(native):
    mock, url, tools, q = native
    assert not mock.failures
    mock.__init__()
    yield mock, url, tools, q
    assert not mock.failures


def prior_results(body):
    return [json.loads(m["content"]) for m in body["messages"] if m["role"] == "tool"]


def stage1(q):
    return calls(
        duration(q),
        ("extract_frame", dict(video_path=q.video, time_points=[0.1, 2.3])),
        ("generate_thumbnail_grid", dict(video_path=q.video, max_thumbnails=3)),
        ("scene_change_detect", dict(video_path=q.video, start_time=0.0, end_time=3.8)),
        ("diff_video_timestamps", dict(video_path=q.video, time_a=0.1, time_b=2.3)),
        ("detect_camera_motion_type", dict(video_path=q.video, time_a=0.1, time_b=2.3)),
        ("analyze_camera_motion", dict(video_path=q.video, start_time=0.2, end_time=3.9)),
        ("query_segment_detail", dict(video_path=q.video, query="Describe the square.", num_frames=3)),
    )


def stage2(body):
    results = prior_results(body)
    a, b = results[1]["output_paths"]
    grid = results[2]["output_path"]
    return calls(
        ("spatial_crop", dict(image_path=a, bbox=[10, 10, 120, 90])),
        ("concat_images", dict(image_paths=[a, b], timestamps=[0.1, 2.3])),
        ("diff_two_frames", dict(image_path_a=a, image_path_b=b)),
        ("inspect_image", dict(image_path=grid, image_context="thumbnail_grid", query="What color?")),
    )


async def test_all_original_tools(rig):
    m, url, tools, q = rig
    m.scripts = [stage1(q), stage2, answer()]
    result, t = await play("react", url, tools, q)
    assert (result["calls"], result["groups"], result["turns"]) == (12, 2, 3)
    assert result["answer"] == "A"
    feedback = t.get("tool_result")
    assert sorted(item["name"] for item in feedback) == sorted(TOOLS[:12])
    assert not [(i["name"], i["feedback"].get("error")) for i in feedback if i["status"] != "success"]
    assert len(m.bodies("vlm")) == 2
    grid = feedback[2]["feedback"]
    assert grid["thumbnail_count"] == len(grid["timestamps"]) == 3
    assert feedback[7]["feedback"]["frames_sampled"] == 3
    assert [b["seed"] for b in m.bodies("vlm")] == [q.seed(42, 1, "tool", 7), q.seed(42, 2, "tool", 3)]
    assert [
        len([i for i in b["messages"][0]["content"] if i["type"] == "image_url"]) for b in m.bodies("vlm")
    ] == [3, 1]
    assert "base64" not in canonical(t.events)
    assert m.bodies("planner")[0]["messages"] == [
        dict(role="system", content=SYSTEM),
        dict(role="user", content=q.prompt()),
    ]
    assert all(
        [item["function"]["name"] for item in body["tools"]] == list(TOOLS) for body in m.bodies("planner")
    )
    assert [len(prior_results(b)) for b in m.bodies("planner")] == [0, 8, 12]


def no(n):
    return [dict(content="NO_ALTERNATIVE") for _ in range(n)]


@pytest.mark.parametrize("mode", ["v3-lanes", "v3-fixed"])
async def test_proposals_and_selected_history_only(mode, rig):
    m, url, tools, q = rig
    group = calls(duration(q), extract(q), content="PRIVATE PLANNER")
    motion = calls(("diff_video_timestamps", dict(video_path=q.video, time_a=0.5, time_b=1.7)))
    read = calls(
        ("query_segment_detail", dict(video_path=q.video, num_frames=3, query="Describe the label."))
    )
    m.scripts = (
        [group] + (no(2) if mode == "v3-lanes" else []) + [answer("B"), motion, read] + [answer()] + no(5)
    )
    result, t = await play(mode, url, tools, q)
    assert (result["turns"], result["calls"], result["answer"]) == (2, 2, "A")
    assert [i["name"] for i in t.get("tool_result")] == [duration(q)[0], extract(q)[0]]
    for role in ("planner", "base", "G"):
        for body in m.bodies(role):
            assert all(
                msg.get("content") is None or isinstance(msg["content"], str) for msg in body["messages"]
            )
            assert "base64," not in canonical(body)
    assert "base64," not in canonical(m.bodies("S")[0])
    assert "base64," in canonical(m.bodies("S")[-1])
    assert "base64," not in canonical(t.events)
    assert len(m.bodies("base")) == 4 and len(m.bodies("S")) == 2
    assert len(m.bodies("N")) == len(m.bodies("G")) == 3
    assert len(set(b["prefix_sha256"] for b in t.get("base"))) == 1
    assert all("PRIVATE PLANNER" not in canonical(m.bodies(k)) for k in ("N", "G", "S", "base"))
    assert all("Unexecuted proposals" not in canonical(b) for b in m.bodies("base"))
    assert len(json.loads(m.bodies("S")[-1]["messages"][-1]["content"])["information"]) == 2
    assert not m.bodies("vlm")
    assert t.get("decision")[1]["route"] == "singleton"
    planners = m.bodies("planner")
    assert planners[0]["temperature"] == 0 and planners[0]["messages"][-1]["content"] == q.prompt()
    assert all(b["temperature"] in (0, 1) for b in planners)
    second = next(b for b in planners if b["temperature"] == 0 and b is not planners[0])
    assert [r["role"] for r in second["messages"]] == ["system", "user", "assistant", "tool", "tool", "user"]
    assert second["messages"][-1]["content"].startswith(p.FEEDBACK)
    assert "Review S." not in canonical(second)
    assert "Unexecuted proposals:" not in canonical(second)
    assert len(second["messages"][2]["tool_calls"]) == 2
    if mode == "v3-fixed":
        assert [x["status"] for x in t.get("decision")[0]["attempts"]][1:3] == ["covered", "covered"]
        assert planners[1]["seed"] == q.seed(42, 1, "planner", 3)


async def test_input_errors_and_same_turn_dependency(rig):
    m, url, tools, q = rig
    m.scripts = [
        calls(
            ("get_video_duration", {}),
            ("get_video_duration", {"file_path": "/bad.mp4"}),
            ("inspect_image", {"image_path": "/bad.jpg", "query": "Read."}),
            extract(q),
            ("extract_frame", dict(video_path=q.video, time_sec=1, output_name="../bad.jpg")),
        ),
        answer(),
    ]
    result, t = await play("react", url, tools, q)
    assert result["answer"] == "A" and not m.bodies("vlm")
    data = prior_results(m.bodies("planner")[1])
    assert len(data) == 5 and data[3]["success"]
    assert all(data[n].get("error") for n in (0, 1, 2, 4))


async def test_history_filter_and_visual_failure(rig):
    m, url, tools, q = rig
    m.vision = [(dict(content="INCOMPLETE VISION"), "length"), (dict(content=""), "stop")]
    c = ("query_segment_detail", dict(video_path=q.video, query="Describe.", num_frames=2))
    m.scripts = [calls(c)] + no(5) + [calls(c)] + no(5) + [calls(duration(q))] + no(5) + [answer()] + no(5)
    r, t = await play("v3-lanes", url, tools, q)
    assert r["turns"] == 4 and len(m.bodies("vlm")) == 2
    assert t.get("tool_result")[0]["feedback"]["response_truncated"]
    assert t.get("tool_result")[1]["feedback"]["empty_response"]
    s = json.loads(m.bodies("S")[0]["messages"][-1]["content"])
    n = json.loads(m.bodies("N")[2]["messages"][-1]["content"])
    g = json.loads(m.bodies("G")[2]["messages"][1]["content"])
    assert len(s["information"]) == 1 and "duration" in s["information"][0]["feedback"]
    assert n["information"] == []
    assert len(g["history"]) == 2 and g["history"][0]["system"]["finish_reason"] == "length"
    assert "INCOMPLETE VISION" not in canonical(g)
    assert canonical(m.bodies("planner")[-1]).count(p.FEEDBACK) == 2
    assert all(p.FEEDBACK not in canonical(m.bodies(k)) for k in ("N", "G", "S"))


async def test_all_negative_repair_direct_no_rescore(rig):
    m, url, tools, q = rig
    m.review = lambda a, d: -1
    m.scripts = [calls(duration(q))] + no(5) + [calls(duration(q))] + [answer("B")] + no(5) + [answer("A")]
    r, t = await play("v3-lanes", url, tools, q)
    assert r["answer"] == "A" and r["repairs"] == 2 and r["calls"] == 1
    assert len(m.bodies("N")) == len(m.bodies("G")) == len(m.bodies("S")) == 1
    assert not m.bodies("base")
    repl = [b for b in m.bodies("planner") if b["temperature"] == 0.5]
    assert len(repl) == 2 and p.REPAIR in canonical(repl[0]).replace("\\n", "\n")
    assert "Check a useful detail." in canonical(repl[0])
    assert "Review N." not in canonical(m.bodies("planner")[7])
    assert t.get("decision")[-1]["route"] == "all_answers_negative"


async def test_invalid_repair_continues(rig):
    m, url, tools, q = rig
    m.review = lambda a, d: 0
    m.scripts = [dict(content="Absent action")] + no(5) + [(answer(), "length")] + [answer()] + no(5)
    r, t = await play("v3-lanes", url, tools, q)
    assert r["invalids"] == r["repairs"] == 1 and r["turns"] == 2
    assert "finish_reason=length" in canonical(m.bodies("planner")[7])
    assert t.get("decision")[0]["route"] == "empty" and r["answer"] == "A"


@pytest.mark.parametrize("mode", ["react", "v3-lanes", "v3-fixed"])
async def test_budget(mode, rig):
    m, url, tools, q = rig

    def always(body):
        if not body.get("tools"):
            return answer("B")
        if body["temperature"] == 1:
            return no(1)[0]
        return calls(duration(q))

    m.custom = always
    res, t = await play(mode, url, tools, q, 12)
    assert res["answer"] == "B" and res["forced"] and res["turns"] == 4
    assert sum(not d.get("tools") for d in m.bodies("planner")) == 1
    assert "LAST model call" in canonical(m.bodies("planner")[-1])
    assert not m.bodies("S")


async def test_missing_axis_retained_and_null(rig):
    m, url, tools, q = rig
    m.review = lambda a, d: None if a == "N" else (1 if a == "G" else 0)
    m.scripts = [calls(duration(q)), answer("B")] + no(4) + [answer()] + no(5)
    result, t = await play("v3-lanes", url, tools, q)
    row = t.get("decision")[0]["candidates"][0]
    assert result["answer"] == "A" and row["grades"]["N"] is None
    assert len(m.bodies("N")) == len(m.bodies("G")) == 1 and row["F"] == 1
    assert "Review G." in canonical(m.bodies("planner")[-1])


@pytest.mark.parametrize("fault", ["row", "tail", "prefix"])
async def test_base_faults_do_not_execute(fault, rig):
    m, url, tools, q = rig
    m.corrupt = fault
    m.scripts = [calls(duration(q)), answer()] + no(4)
    with pytest.raises(ServiceFault):
        await play("v3-lanes", url, tools, q)
    assert not m.bodies("G") and not m.bodies("N")


async def test_native_full_limit_and_warnings(rig):
    m, url, tools, q = rig
    m.custom = lambda body: calls(duration(q)) if body.get("tools") else answer()
    r, t = await play("react", url, tools, q)
    assert r["forced"] and r["answer"] == "A" and r["turns"] == r["calls"] + 1
    assert r["turns"] == 61, r
    planner = m.bodies("planner")
    assert any("Be mindful of your budget" in canonical(d) for d in planner)
    assert any("MUST start wrapping up" in canonical(d) for d in planner)
    assert any("CRITICAL" in canonical(d) for d in planner)
    assert "LAST model call" in canonical(planner[-1]) and not planner[-1].get("tools")


async def test_invalid_forced_exhausts_single_chance(rig):
    m, url, tools, q = rig
    m.custom = lambda body: calls(duration(q)) if body.get("tools") else (answer(), "length")
    r, t = await play("react", url, tools, q, 12)
    assert not r["answer"] and r["forced"] and r["invalids"] == 1
    assert sum(not b.get("tools") for b in m.bodies("planner")) == 1


async def test_native_summary(monkeypatch, rig):
    from deepagents.middleware.summarization import SummarizationMiddleware

    import create_deep_agent as module

    def short(model, backend):
        return SummarizationMiddleware(
            model=model,
            backend=backend,
            trigger=("messages", 5),
            keep=("messages", 2),
            trim_tokens_to_summarize=None,
        )

    monkeypatch.setattr(module, "create_summarization_middleware", short)
    m, url, tools, q = rig
    m.scripts = [calls(duration(q))] + no(5) + [calls(extract(q))] + no(5) + [answer()] + no(5)
    result, t = await play("v3-lanes", url, tools, q)
    summary = m.bodies("summary")
    assert result["answer"] == "A" and len(summary) == 1
    assert p.FEEDBACK not in canonical(summary)
    assert len(json.loads(m.bodies("S")[0]["messages"][-1]["content"])["information"]) == 2
    msg = m.bodies("planner")[12]["messages"]
    assert q.prompt() in [b["content"] for b in msg]
    assert "There was a red square." in canonical(msg) and canonical(msg).count(p.FEEDBACK) == 1
    assert len([b for b in msg if b["role"] == "tool"]) == 1


async def test_fixed_restrictions_and_choice_by_logprob(rig):
    m, url, tools, q = rig
    m.review = lambda axis, data: 0
    m.z = lambda act: -0.05 if act.get("final_answer") == "B" else -0.8
    m.scripts = [answer(), answer("B"), calls(duration(q)), answer("B"), no(1)[0], no(1)[0]]
    r, t = await play("v3-fixed", url, tools, q)
    choice = t.get("decision")[0]
    assert [i["status"] for i in choice["attempts"]] == [
        "accepted",
        "invalid",
        "invalid",
        "accepted",
        "abstained",
        "abstained",
    ]
    assert r["answer"] == "B" and r["calls"] == 0 and len(m.bodies("S")) == 2


async def test_react_truncation_and_invalid_letter(rig):
    m, url, tools, q = rig
    m.scripts = [(calls(duration(q)), "length"), answer("H"), answer()]
    r, t = await play("react", url, tools, q)
    assert r["invalids"] == 2 and r["calls"] == 0 and r["turns"] == 3 and r["answer"] == "A"
    assert "finish_reason=length" in canonical(m.bodies("planner")[1])
    assert not m.bodies("planner")[1]["messages"][2].get("tool_calls")


async def test_unknown_and_missing_param_return_to_agent(rig):
    m, url, tools, q = rig
    m.scripts = [calls(("no_such_function", {}), ("get_video_duration", {})), answer()]
    r, t = await play("react", url, tools, q)
    assert r["turns"] == 2 and len(prior_results(m.bodies("planner")[1])) == 2
    assert all(e["error"] for e in prior_results(m.bodies("planner")[1]))


async def test_runner_uses_fixed_prompts_no_label_and_resumes(monkeypatch, tmp_path, rig):
    from contextlib import asynccontextmanager
    from types import SimpleNamespace

    from videox import run as app

    m, url, tools, q = rig
    folder = tmp_path / "data" / "crossbench" / "lvbench"
    folder.mkdir(parents=True)
    rows = [
        dict(
            question_id=str(i), video_path=q.video, query=q.question, options=list(q.options), answer_index=0
        )
        for i in range(100)
    ]
    (folder / "manifest.json").write_text(json.dumps(dict(benchmark="lvbench", samples=rows)))
    (folder / "cohort.json").write_text(
        json.dumps([dict(question_id=r["question_id"], prompt=q.prompt()) for r in rows])
    )

    @asynccontextmanager
    async def reuse(*args):
        yield tools

    monkeypatch.setattr(app, "ROOT", tmp_path)
    monkeypatch.setattr(app, "services", reuse)
    monkeypatch.setattr(app, "source_hash", lambda: "frozen")
    args = SimpleNamespace(url=url, benchmark="lvbench", mode="react", check=False, seed=42, limit=1)
    m.scripts = [answer(), answer("B")]
    await app.run(args)
    await app.run(args)
    dest = tmp_path / "results" / MODEL / "lvbench" / "react" / "seed-42"
    assert len(list(dest.glob("*.jsonl.gz"))) == 0 and len(list((dest / "traces").glob("*.gz"))) == 2
    assert json.loads((dest / "000.json").read_text())["qid"] == "0"
    assert json.loads((dest / "001.json").read_text())["qid"] == "1"
    report = json.loads((dest / "summary.json").read_text())
    assert report["correct"] == 1 and report["n"] == 2
    assert "answer_index" not in canonical(m.requests)
    monkeypatch.setattr(app, "source_hash", lambda: "unrelated")
    with pytest.raises(RuntimeError, match="Protocol changed"):
        await app.run(args)
    assert len(m.bodies("planner")) == 2


async def test_real_error_does_not_become_evidence(rig):
    m, url, tools, q = rig
    m.scripts = (
        [calls(("get_video_duration", {}))] + no(5) + [calls(duration(q))] + no(5) + [answer()] + no(5)
    )
    result, t = await play("v3-lanes", url, tools, q)
    assert result["answer"] == "A"
    assert t.get("tool_result")[0]["status"] == "error"
    g = json.loads(m.bodies("G")[1]["messages"][-1]["content"])
    assert q.video in g["available_files"] and "error" in g["history"][0]["system"]
    assert not json.loads(m.bodies("N")[1]["messages"][-1]["content"])["information"]
    assert len(json.loads(m.bodies("S")[0]["messages"][-1]["content"])["information"]) == 1


async def test_no_retry_on_summary_failure(monkeypatch, rig):
    from deepagents.middleware.summarization import SummarizationMiddleware

    import create_deep_agent as module
    from videox.wire import Wire

    def short(model, backend):
        return SummarizationMiddleware(
            model=model,
            backend=backend,
            trigger=("messages", 5),
            keep=("messages", 2),
            trim_tokens_to_summarize=None,
        )

    monkeypatch.setattr(module, "create_summarization_middleware", short)
    m, url, tools, q = rig
    m.scripts = [calls(duration(q)), calls(extract(q)), answer()]
    count = 0
    original = Wire.complete

    async def service(wire, body, role):
        nonlocal count
        if role == "summary":
            count += 1
            raise ServiceFault("No summary")
        return await original(wire, body, role)

    monkeypatch.setattr(Wire, "complete", service)
    with pytest.raises(ServiceFault):
        await play("react", url, tools, q)
    assert count == 1


async def test_partial_extract_only_actual_frames_and_report_all_errors(rig):
    m, url, tools, q = rig
    first = calls(("extract_frame", dict(video_path=q.video, time_points=[0.0, 15, 99])))
    m.scripts = [first] + no(5) + [calls(duration(q))] + no(5) + [answer()] + no(5)
    r, t = await play("v3-lanes", url, tools, q)
    assert r["answer"] == "A"
    n = json.loads(m.bodies("N")[1]["messages"][-1]["content"])
    s = json.loads(m.bodies("S")[0]["messages"][-1]["content"])
    g = json.loads(m.bodies("G")[1]["messages"][1]["content"])
    assert list(n)[-1] == "candidate" and n["candidate"]["tool_calls"][0]["name"] == "get_video_duration"
    assert g["history"][0]["status"] == "partial" and len(g["history"][0]["system"]["errors"]) == 2
    assert len(g["available_files"]) == 2 and q.video in g["available_files"]
    assert m.bodies("N")[1]["messages"][1] == m.bodies("S")[0]["messages"][1]
    assert m.bodies("N")[1]["messages"][1]["content"][1]["type"] == "image_url"
    assert "base64" not in canonical(m.bodies("G"))
    assert n["information"][0] == s["information"][0]
    assert n["information"][0]["feedback"]["timestamps"] == [0.0]
    assert n["information"][0]["feedback"]["extracted_count"] == 1


async def test_locate_and_read_text_only(rig):
    m, url, tools, q = rig
    m.scripts = [
        calls(("moment_retrieve", dict(video_path=q.video, query="a red square", num_frames=3))),
        lambda body: calls(
            (
                "ocr_frame_text",
                dict(
                    video_path=q.video,
                    time_sec=prior_results(body)[0]["suggested_windows"][0]["time_sec"],
                    bbox=[0, 0, 100, 100],
                ),
            )
        ),
        answer(),
    ]
    r, t = await play("react", url, tools, q)
    rows = t.get("tool_result")
    assert r["answer"] == "A" and [v["status"] for v in rows] == ["success", "success"]
    assert rows[0]["feedback"]["suggested_windows"] == [
        dict(sample_id=2, time_sec=2.1, start_time=0.7, end_time=3.5)
    ]
    assert rows[1]["feedback"]["frame_timestamps"] == [2.1]
    assert all(isinstance(msg["content"], str) for b in m.bodies("planner") for msg in b["messages"])
    assert "base64" not in canonical(t.events)


async def test_bad_locate_and_crop(rig):
    m, url, tools, q = rig
    m.vision = [(dict(content='{"matches":[55],"evidence":"bad"}'), "stop")]
    m.scripts = [
        calls(
            ("moment_retrieve", dict(video_path=q.video, query="red", num_frames=2)),
            ("ocr_frame_text", dict(video_path=q.video, time_sec=0, bbox=[0, 0, 999, 999])),
        ),
        answer(),
    ]
    r, t = await play("react", url, tools, q)
    assert r["answer"] == "A" and len(m.bodies("vlm")) == 1
    assert all(row["status"] == "error" for row in t.get("tool_result"))


async def test_many_images_keep_all_text(rig):
    m, url, tools, q = rig
    first = calls(("extract_frame", dict(video_path=q.video, time_points=[0.1, 0.4, 2.3])))
    m.scripts = [first] + no(5) + [calls(duration(q))] + no(5) + [answer()] + no(5)
    _, t = await play("v3-lanes", url, tools, q)
    for role in ("N", "S"):
        message = m.bodies(role)[-1]["messages"]
        assert "base64," not in canonical(message)
        assert len(json.loads(message[-1]["content"])["information"][0]["feedback"]["output_paths"]) == 3
    assert t.get("review_media")[-1]["reason"] == "image_limit"
    assert json.loads(m.bodies("G")[-1]["messages"][-1]["content"])["history"][0]["status"] == "success"


async def test_review_overflow_only_removes_media_before_inference(rig, monkeypatch):
    from videox.wire import Wire

    m, url, tools, q = rig
    original = Wire.post

    async def counted(self, path, data):
        if path == "/tokenize" and "base64," in canonical(data):
            return {"count": 65500}
        return await original(self, path, data)

    monkeypatch.setattr(Wire, "post", counted)
    m.scripts = [calls(extract(q))] + no(5) + [answer()] + no(5)
    _, t = await play("v3-lanes", url, tools, q)
    assert len(m.bodies("S")) == 1
    body = m.bodies("S")[0]
    assert "base64," not in canonical(body) and body["max_tokens"] == 4096
    assert json.loads(body["messages"][-1]["content"])["information"][0]["feedback"]["output_path"]
    event = next(e for e in t.get("model") if e["role"] == "S")
    assert event["image_count"] == 0 and event["image_context_overflow"] == 65500


async def test_evidence_limits_by_action_turn(rig):
    m, url, tools, q = rig
    first = calls(extract(q, 0.1), extract(q, 0.3))
    second = calls(extract(q, 0.5), ("extract_frame", dict(video_path=q.video, time_points=[0.7, 0.9])))
    third = calls(extract(q, 1.1))
    for action in (first, second, third, calls(duration(q)), answer()):
        m.scripts.extend([action] + no(5))
    _, trace = await play("v3-lanes", url, tools, q)
    assert [e["attached"] for e in trace.get("review_media")] == [0, 2, 2, 3, 3]
    assert trace.get("review_media")[-1]["skipped_turns"] == {"2": "image_limit"}
    for axis in ("N", "S"):
        msgs = m.bodies(axis)[-1]["messages"]
        parts = msgs[1]["content"]
        assert [part["text"].split("turn ")[1][0] for part in parts if part["type"] == "text"] == [
            "1",
            "1",
            "3",
        ]
        assert sum(part["type"] == "image_url" for part in parts) == 3
        assert [row["turn"] for row in json.loads(msgs[-1]["content"])["information"]][:5] == [1, 1, 2, 2, 3]
    assert "base64," not in canonical(trace.events)


@pytest.mark.parametrize("mode", ["react", "v3-lanes", "v3-fixed"])
async def test_context_limit_uses_one_fresh_notool(mode, rig, monkeypatch):
    from videox.wire import Wire

    m, url, tools, q = rig
    original = Wire.post

    async def over(self, path, body):
        if path == "/tokenize" and body.get("tools"):
            return {"count": 71027}
        return await original(self, path, body)

    monkeypatch.setattr(Wire, "post", over)
    m.vision = [(dict(content="Answer: B"), "stop")]
    r, t = await play(mode, url, tools, q, seed=43)
    assert r["answer"] == "B" and r["fallback"] == "notool" and not r["forced"]
    assert "71027 + 10000 + 256 > 65536" in r["fallback_reason"]
    assert len(t.get("fallback_start")) == len(t.get("fallback_end")) == 1
    [body] = m.bodies("vlm")
    assert body["seed"] == q.seed(43, 1, "planner", 0) and body["temperature"] == 0.1
    assert not body.get("tools") and body["max_tokens"] == 10000
    [user] = body["messages"]
    assert user["role"] == "user" and sum(x["type"] == "image_url" for x in user["content"]) == 4


@pytest.mark.parametrize("failure", ["summary_input", "summary_output", "after_summary"])
async def test_limit_after_tools_preserves_effort_and_feedback(rig, monkeypatch, failure):
    from deepagents.middleware.summarization import SummarizationMiddleware

    import create_deep_agent as module
    from videox.wire import Wire

    def short(model, backend):
        return SummarizationMiddleware(
            model=model,
            backend=backend,
            trigger=("messages", 5),
            keep=("messages", 2),
            trim_tokens_to_summarize=None,
        )

    monkeypatch.setattr(module, "create_summarization_middleware", short)
    m, url, tools, q = rig
    original = Wire.post

    async def limited(self, path, body):
        if (
            path == "/tokenize"
            and self.summary_count
            and not isinstance(body["messages"][-1]["content"], list)
        ):
            if failure == "summary_input" or (failure == "after_summary" and body.get("tools")):
                return {"count": 82605}
        result = await original(self, path, body)
        if path == "/v1/chat/completions" and failure == "summary_output" and body["max_tokens"] == 2048:
            result["choices"][0]["finish_reason"] = "length"
        return result

    monkeypatch.setattr(Wire, "post", limited)
    m.scripts = [calls(duration(q)), calls(extract(q))]
    m.vision = [(dict(content="Answer: C"), "stop")]
    r, t = await play("react", url, tools, q)
    assert r["answer"] == "C" and r["fallback"] == "notool"
    assert r["turns"] == r["calls"] == r["groups"] == len(t.get("tool_result")) == 2
    assert len(t.get("summary")) == int(failure == "after_summary")
    [body] = m.bodies("vlm")
    assert len(body["messages"]) == 1 and "extract_frame" not in canonical(body)


@pytest.mark.parametrize("failure", ["limit", "unavailable", "invalid"])
async def test_failed_fallback_is_terminal(rig, monkeypatch, failure):
    from videox.wire import LengthLimit, Wire

    m, url, tools, q = rig
    requests = []
    original = Wire.complete

    async def fail(self, body, role):
        requests.append(role)
        if role != "notool" or failure == "limit":
            raise LengthLimit("oversize")
        if failure == "unavailable":
            raise ServiceFault("offline")
        return await original(self, body, role)

    monkeypatch.setattr(Wire, "complete", fail)
    r, t = await play("v3-fixed", url, tools, q)
    assert r["answer"] is None and r["fallback"] == "notool"
    assert requests.count("notool") == len(t.get("fallback_end")) == 1


@pytest.mark.parametrize("saved", [None, "A"])
async def test_resume_after_fallback_started(tmp_path, rig, saved):
    from videox.common import Trace
    from videox.run import Case, recover_fallback

    _, _, _, q = rig
    trace = Trace(tmp_path / "traces" / "000-1.jsonl.gz")
    trace.emit("begin", qid=q.qid, protocol="sig")
    counts = dict(turns=29, groups=29, calls=31, repairs=1, invalids=0, forced=False)
    trace.emit("fallback_start", counts=counts, reason="context overflow")
    if saved:
        trace.emit("direct", answer=saved, content="A")
    case = Case(q, "A")
    with pytest.raises(RuntimeError, match="protocol"):
        recover_fallback(tmp_path, 0, case, "wrong")
    result = recover_fallback(tmp_path, 0, case, "sig")
    assert result["answer"] == saved and result["correct"] == bool(saved)
    assert result["turns"] == 29 and result["calls"] == 31
    assert result["fallback"] == "notool" and bool(result["fallback_error"]) == (not saved)


async def test_failed_fallback_records_zero_and_advances(monkeypatch, tmp_path, rig):
    from contextlib import asynccontextmanager
    from dataclasses import replace
    from types import SimpleNamespace

    from videox import run as app
    from videox.wire import LengthLimit, Wire

    m, url, tools, q = rig
    first = app.Case(q, "A")
    second = app.Case(replace(q, qid="q2"), "A")
    original = Wire.complete

    @asynccontextmanager
    async def reuse(*args):
        yield tools

    async def overflow(self, body, role):
        if self.question.qid == q.qid and role == "planner":
            raise LengthLimit("context exhausted")
        return await original(self, body, role)

    m.scripts = [answer()]
    m.vision = [(dict(content="Answer: A"), "length")]
    monkeypatch.setattr(Wire, "complete", overflow)
    monkeypatch.setattr(app, "ROOT", tmp_path)
    monkeypatch.setattr(app, "source_hash", lambda: "test")
    monkeypatch.setattr(app, "cohort", lambda _: [first, second])
    monkeypatch.setattr(app, "services", reuse)
    args = SimpleNamespace(url=url, benchmark="lvbench", mode="react", check=False, seed=44, limit=None)
    await app.run(args)
    await app.run(args)
    dest = tmp_path / "results" / MODEL / "lvbench" / "react" / "seed-44"
    summary = json.loads((dest / "summary.json").read_text())
    assert summary["n"] == 2 and summary["correct"] == 1
    assert summary["length_fallbacks"] == 1 and summary["length_fallback_correct"] == 0
    assert json.loads((dest / "000.json").read_text())["answer"] is None
    assert json.loads((dest / "001.json").read_text())["answer"] == "A"
    assert len(m.bodies("vlm")) == len(m.bodies("planner")) == 1
