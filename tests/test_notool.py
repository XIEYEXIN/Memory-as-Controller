import pytest

from tests.support import Events, clip
from videox.common import canonical
from videox.notool import direct


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "finish,text,expected", [("stop", "C", "C"), ("stop", "F", None), ("length", "A", None)]
)
async def test_direct(tmp_path, finish, text, expected):
    q = clip(tmp_path)

    class Stub:
        master = 42
        trace = Events()
        question = q

        async def complete(self, body, role):
            assert role == "notool" and body["tool_choice"] == "none" and "tools" not in body
            assert body["temperature"] == 0.1 and body["seed"] == q.seed(42, 1, "planner", 0)
            assert len(body["messages"]) == 1
            items = body["messages"][0]["content"]
            assert sum(i["type"] == "image_url" for i in items) == 4
            assert items[3]["text"] == "Frame 2, time 1.000 seconds:"
            assert q.question in items[-1]["text"] and all(o in items[-1]["text"] for o in q.options)
            return {"choices": [{"finish_reason": finish, "message": {"content": text}}]}

    w = Stub()
    r = await direct(w)
    assert r["answer"] == expected and r["turns"] == r["calls"] == 0
    assert r["invalids"] == int(expected is None)
    assert "base64" not in canonical(w.trace.events)
