import pytest
from langchain.agents.middleware.types import ModelResponse
from langchain_core.messages import AIMessage, ToolMessage

from videox.common import TOOLS, Question, Trace, canonical
from videox.controller import choose
from videox.prompts import FAMILIES, review_messages
from videox.protocol import History, parse, reviewed
from videox.wire import local_endpoint

Q = Question("fixture", "a", "/input.mp4", "Which?", ("A. Red", "B. Green"))
SPECS = {"tool": {"properties": {"arg": {"type": "number", "default": 1.0}}}}


def native(calls=(), body="", finish="stop"):
    return ModelResponse(
        result=[
            AIMessage(
                content=body,
                tool_calls=[{"name": "tool", "args": a, "id": f"a-{i}"} for i, a in enumerate(calls)],
                response_metadata={"finish_reason": finish},
            )
        ]
    )


def test_canonical_equality():
    a = parse(native([{}], "Plan A"), Q, SPECS)
    b = parse(native([{"arg": 1}], "Plan B"), Q, SPECS)
    assert a.key == b.key and "Plan" not in a.key
    assert a.key != parse(native([{}, {"arg": 2}]), Q, SPECS).key
    assert parse(native([{}, {"arg": 2}]), Q, SPECS).key != parse(native([{"arg": 2}, {}]), Q, SPECS).key
    assert parse(native(body="Answer: A"), Q, SPECS).key == '{"final_answer":"A"}'
    with pytest.raises(ValueError):
        parse(native(body="Answer: C"), Q, SPECS)
    with pytest.raises(ValueError):
        parse(native(body="Answer: B", finish="length"), Q, SPECS)


def test_frame_contracts_and_no_orphan_review():
    assert sorted(k for keys, _ in FAMILIES.values() for k in keys) == sorted(TOOLS)
    m = native([{}]).result[0]
    t = ToolMessage(content=canonical(dict(success=True, duration=13.7)), tool_call_id="a-0")
    history = History([m, t], SPECS)
    reviews = [(("a-0",), {"N": {"score": 1}})]
    assert len(reviewed([m, t], reviews)) == 3
    assert reviewed([t], reviews) == [t] and reviewed([m], reviews) == [m]
    for axis in "NGS":
        request = review_messages(
            axis,
            Q,
            {"tool_calls": [{"name": "tool", "arguments": {"arg": 1}}]},
            history,
            80,
            [{"function": {"name": "tool"}}],
        )
        assert ("13.7" in canonical(request)) == (axis != "G")
    assert Q.seed(42, 2, "planner", 0) != Q.seed(43, 2, "planner", 0)


def test_decision():
    def rec(**grades):
        return dict(
            action={"final_answer": "B"} if "S" in grades else {"tool_calls": []},
            grades={k: None if v is None else dict(score=v) for k, v in grades.items()},
        )

    items = [rec(N=1, G=-1), rec(S=None)]
    assert choose(items, [-1, -0.4]) == (1, "argmax")
    assert items[0]["F"] == 0 and items[1]["F"] is None
    assert choose([rec(N=-1, G=-1), rec(S=-1)], [-0.1, -0.2]) == (None, "all_negative")
    assert choose([rec(N=-1, G=None)], [None]) == (0, "singleton")
    assert choose([rec(S=-1)], [None]) == (None, "all_answers_negative")
    assert choose([rec(S=1), rec(S=1)], [-1, -1]) == (0, "argmax")
    assert choose([rec(S=-1), rec(N=0, G=1)], [-0.01, -1.0]) == (1, "argmax")
    assert choose([], []) == (None, "empty")


def test_no_media_and_local_endpoints(tmp_path):
    with pytest.raises(ValueError):
        Trace(tmp_path / "no.gz").emit("test", data="data:image/jpeg;base64,abcd")
    for url in ("https://example.org/v1", "http://127.0.0.1/v1", "http://user:pwd@localhost:6986/v1"):
        with pytest.raises(ValueError):
            local_endpoint(url)


@pytest.mark.parametrize("s", ["A", "**Answer:** A", "Final Answer: Option A", "Answer: (A)."])
def test_single_final_option(s):
    assert parse(native(body=s), Q, SPECS).action == dict(final_answer="A")
    assert parse(native(body=s), Q, SPECS, forced=True).action == dict(final_answer="A")


def test_grid_respects_auto_limit():
    import runpy

    from videox.common import ROOT

    module = runpy.run_path(str(ROOT / "tools/media/thumbnail-navigator-mcp/thumbnail_utils.py"))
    sample = module["calculate_timestamps"]
    for duration, limit in [(2540.05, 16), (4.2, 3), (120, 1), (0.12, 8), (3600, 64)]:
        ticks, _ = sample(0, duration, interval=None, max_thumbnails=limit)
        assert 1 <= len(ticks) <= limit
        assert sorted(set(ticks)) == ticks and 0 <= ticks[0] <= ticks[-1] < duration
