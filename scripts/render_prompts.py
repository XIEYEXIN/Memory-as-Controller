"""Capture the actual native request construction with synthetic data. Do not contact any real model."""

import argparse
import asyncio
import json
import runpy
import tempfile
from pathlib import Path

from deepagents.middleware.summarization import DEFAULT_SUMMARY_PROMPT

from _base.vlm_objectivity import build_objective_vlm_prompt
from tests.support import Mock, answer, calls, clip, duration, endpoint, extract, play
from tests.test_graph import no, stage1, stage2
from utils.budget_warning_middleware import _FORCE_ANSWER_MESSAGE, DEFAULT_WARNING_THRESHOLDS
from videox.common import GRAPH_LIMIT, MODEL, ROOT
from videox.controller import ERROR_FEEDBACK
from videox.services import services


def pretty(x):
    return json.dumps(x, ensure_ascii=False, indent=2)


def fence(x, kind="text"):
    if not isinstance(x, str):
        x, kind = pretty(x), "json"
    return "\n\n" + chr(96) * 3 + kind + "\n" + x.rstrip() + "\n" + chr(96) * 3 + "\n\n"


def request(body):
    content = []
    if body.get("tools"):
        content.append("工具列表见 [14 个函数的完整 schema](TOOLS.md)。")
    content.append("T={}，最大输出 {} tokens。".format(body["temperature"], body["max_tokens"]))
    for item in body["messages"]:
        label = item["role"]
        if label == "tool":
            label += " • " + item.get("tool_call_id", "")
        content.append("**" + label + "**")
        if isinstance(item.get("content"), list):
            for b in item["content"]:
                content.append(fence(b["text"] if b["type"] == "text" else "<JPEG attachment>"))
        elif item.get("content"):
            raw = item["content"]
            if raw.startswith("{") and "response_format" in body:
                content.append(fence(json.loads(raw)))
            else:
                content.append(fence(raw, "json" if raw.startswith("{") else "text"))
        if item.get("tool_calls"):
            content.append(fence({"tool_calls": item["tool_calls"]}))
    if body.get("response_format"):
        content.append("**response_format**" + fence(body["response_format"]))
    return "\n".join(content)


def section(title, body):
    return "\n\n<details>\n<summary>" + title + "</summary>\n\n" + body.strip() + "\n\n</details>\n"


def inspect_request(image_context):
    module = runpy.run_path(str(ROOT / "tools/vision/inspect-image-mcp/server.py"))
    task = module["_inspect_task_instruction"](image_context)
    prompt = build_objective_vlm_prompt(
        task_instruction=task,
        user_query="<visual query>",
        context="Image was downscaled from 3200x2400 to 1600x1200 before encoding.",
    )
    return fence("<JPEG attachment>") + fence(prompt)


async def render():
    front = """# VideoXAgent 的完整输入输出

这些消息来自本分支原生执行图。离线导出使用合成视频、脚本回复及示意分数。文件根目录替换成 /example，评审内容仅用于展示字段位置。未使用测试集标签。每节按 HTTP messages 顺序列出，保留临时消息、工具调用 ID 及真实反馈。

主控请求通过 tools 字段携带 [14 个函数的完整参数定义](TOOLS.md)。主控回复示例中的 arguments 是 JSON 字符串。工具调用经 Qwen 模板和原生解析器转换，模型不需要书写调用 ID。文字中的 Answer: X 是正常终答。评审输出和基础分 JSON 均不发送给工具执行器。

## 1. ReAct 与两个 MaC 共用的主控

第一条系统消息沿用原有轻量视觉配置。没有单独的开头规划器。ReAct 和 MaC 的第一项都由这里的完整输入开始。T 分别为 0.1 与 0。每个候选是一整条 assistant 回复。
"""
    mock = Mock()
    with tempfile.TemporaryDirectory() as tmp, endpoint(mock) as url:
        q = clip(tmp)
        async with services(url, MODEL, Path(tmp) / "out") as tools:

            def follow(body):
                res = [json.loads(i["content"]) for i in body["messages"] if i["role"] == "tool"]
                return calls(
                    (
                        "inspect_image",
                        dict(
                            image_path=res[1]["output_path"],
                            image_context="single_image",
                            query="What is the color of the square?",
                        ),
                    ),
                    (
                        "query_segment_detail",
                        dict(video_path=q.video, query="Does its color change?", num_frames=2),
                    ),
                )

            mock.scripts = [calls(duration(q), extract(q)), follow, answer()]
            await play("react", url, tools, q)
            first, second, last = mock.bodies("planner")
            front += section("01 · ReAct 首轮", request(first))
            front += section("02 · 一组两个工具执行完毕后的 ReAct", request(second))
            front += section("03 · ReAct 收到图片描述与区间反馈后的完整上下文", request(last))
            front += """\n**终答输出示例**""" + fence(answer()["content"])
            schemas = first["tools"]
            tool_doc = """# 工具与视觉模型

12 个原生函数和两个本地视觉扩展共用 MCP 接口，下面展示实际绑定给主控的全部 tools 参数及每个工具的一次输入输出。调用示例来自 4.2 秒合成视频。图像与视频均由对应 MCP 真正读取，视觉语言模型的回答由脚本构造。每节的示例输出只展示一次成功调用，错误时返回 success=false、error 及可用诊断。

"""
            tool_doc += section("主控和基础分共用的 14 个 tools", fence(schemas))
            mock.__init__()
            mock.scripts = [stage1(q), stage2, answer()]
            result, events = await play("react", url, tools, q)
            assert result["calls"] == 12
            arguments = {c["id"]: c["args"] for row in events.get("selected") for c in row["calls"]}
            tool_doc += "\n## 工具输入与返回\n"
            for row in events.get("tool_result"):
                assert row["status"] == "success"
                tool_doc += section(
                    row["name"],
                    "**arguments**" + fence(arguments[row["call_id"]]) + "**tool**" + fence(row["feedback"]),
                )
            tool_doc += """\n## 视觉模型收到的消息

两个函数均只发送一条 user 消息。图像为实际的 JPEG 附件。模型按 VISUAL_EVIDENCE、ANSWER、UNCERTAINTY 三个标题生成文字，这些标题由提示词约定。执行器检查 HTTP 状态、finish_reason 和空响应，不把标题当成强制 JSON schema。没有附带主控计划、评审或原题之外的隐式信息。主控自行决定在 query 中写入哪些选项。
"""
            for body in mock.bodies("vlm"):
                firstpart = body["messages"][0]["content"][0]
                tool_doc += section(
                    "query_segment_detail"
                    if firstpart["type"] == "text"
                    else "inspect_image · thumbnail_grid",
                    request(body),
                )
            tool_doc += "\n以下展示 inspect_image 另外三种上下文的完整文字。仅触发降采样时添加尺寸变化这一行，数值为占位示例。\n"
            for mode in ("single_image", "composite_grid", "unknown"):
                tool_doc += section("inspect_image · " + mode, inspect_request(mode))
            tool_doc += (
                "\n指定时间列表实际采样窗口与请求区间不同时，query_segment_detail 在总时长后额外加入以下一句。"
                + fence("Frame sampling window: <start> - <end>.")
            )
            mock.__init__()
            mock.vision = [
                (dict(content='{"matches":[2],"evidence":"A red square is visible."}'), "stop"),
                (dict(content="NO_TEXT"), "stop"),
            ]
            mock.scripts = [
                calls(("moment_retrieve", dict(video_path=q.video, query="a red square", num_frames=3))),
                calls(("ocr_frame_text", dict(video_path=q.video, time_sec=2.1))),
                answer(),
            ]
            _, events = await play("react", url, tools, q)
            arguments = {c["id"]: c["args"] for row in events.get("selected") for c in row["calls"]}
            tool_doc += (
                "\n## 按需定位与读字扩展\n两项均只将文字结果交回主控。定位样本编号由程序映射到秒数。\n"
            )
            for row, body in zip(events.get("tool_result"), mock.bodies("vlm"), strict=True):
                assert row["status"] == "success"
                tool_doc += section(
                    row["name"],
                    "**arguments**"
                    + fence(arguments[row["call_id"]])
                    + "**tool**"
                    + fence(row["feedback"])
                    + "**VLM**"
                    + request(body),
                )
            front += """\n## 2. MaC 的主控与补采

每个展开项都含共同前缀。最近两组已选工具的评价只临时插入实际工具反馈之后。示例里两轮工具均已执行。每个备选提示只包含同一轮尚未执行的候选动作。T=1 的补采允许单独回复 NO_ALTERNATIVE。
"""
            n = 4
            for mode in ("v3-lanes", "v3-fixed"):
                mock.__init__()
                # The first two anchor groups cover two different tool families and then one family.
                mock.scripts = [calls(duration(q), extract(q))] + no(5 if mode == "v3-lanes" else 3)
                mock.scripts += [follow] + no(5 if mode == "v3-lanes" else 4)
                mock.scripts += [answer(), calls(duration(q))] + no(4)
                r, t = await play(mode, url, tools, q)
                assert r["answer"] == "A" and not r["forced"] and not mock.scripts
                bodies = mock.bodies("planner")
                if mode == "v3-lanes":
                    front += section("04 · 两版 MaC 首轮首项", request(bodies[0]))
                    front += section("05 · 带两组已选评价的主控首项", request(bodies[-6]))
                    n = 6
                    reviews = {a: mock.bodies(a)[-1] for a in "NGS"}
                    bases = mock.bodies("base")
                    example = t.get("decision")[-1]["candidates"]
                for i, body in enumerate(bodies[-5:], 1):
                    front += section(f"{n:02d} · {mode} 补采位置 {i}", request(body))
                    n += 1
            front += """\n## 3. N、G、S 逐候选评审

N、G 针对同一个工具候选。N、S 的附件来自已执行成功的工具，图片用占位符表示。S 针对已有真实返回之后的单个答案。下方展示送给模型的完整 system、user 和 response_format。每轴单独一次，没有其他候选和其他评审的意见。仅将 user 中紧凑的 JSON 换行缩进。
"""
            for axis, body in reviews.items():
                front += section(f"{n:02d} · {axis} 的完整输入及输出 schema", request(body))
                n += 1
            front += "\n**每次只返回一个对象**" + fence(example[0]["grades"]["S"])
            front += """\n## 4. 基础分

以下两次请求只有最后一条 assistant 的动作不同。续写模式固定为 continue_final_message=true、add_generation_prompt=false、tool_choice=none，取 prompt_logprobs=1 和实际 token ID。最后生成的 1 个 token 不计分。
"""
            for b in bases:
                front += section(f"{n:02d} · 规范动作后缀", request(b))
                n += 1
            front += "\n## 5. 恢复重提和失败反馈\n"
            for name, start in (
                ("空候选池", dict(content="No action.")),
                ("全负分工具组", calls(duration(q), extract(q))),
                ("全负分答案", answer()),
            ):
                mock.__init__()
                mock.review = lambda a, d: -1
                mock.scripts = [start] + no(5) + [answer()]
                r, t = await play("v3-lanes", url, tools, q)
                assert r["repairs"] == 1
                front += section(f"{n:02d} · {name}后的一次重提", request(mock.bodies("planner")[-1]))
                n += 1
            front += "\n**ReAct 普通回复或恢复回复解析失败后的提示**" + fence(ERROR_FEEDBACK)
            front += """\n## 6. 预算提示、强制收尾与摘要

图步上限 125。以下剩余调用估计沿用上游。图步骤数与主控轮数、工具数不同。
"""
            for fraction, severity, template in DEFAULT_WARNING_THRESHOLDS:
                threshold = int(GRAPH_LIMIT * (1 - fraction))
                front += section(f"{severity} · 剩余图步不超过 {threshold}", fence(template))
            front += section("剩余图步不超过 4 · 最后的 user 消息", fence(_FORCE_ANSWER_MESSAGE))
            mock.__init__()
            mock.custom = lambda body: calls(duration(q)) if body.get("tools") else answer()
            await play("react", url, tools, q, limit=12)
            front += section(
                "强制收尾的完整请求 · 使用缩短的测试预算展示", request(mock.bodies("planner")[-1])
            )
            front += section(
                "DeepAgents 自动摘要 · 一条 user 消息",
                fence(DEFAULT_SUMMARY_PROMPT.replace("{messages}", "<older messages serialized as XML>")),
            )
            front += "\n摘要由 DeepAgents 作为 user 消息置回上下文。主控保留原题、摘要、近期交互。已压缩掉的工具组不再附加单独评价。\n"
    docs = ROOT / "docs"
    docs.mkdir(exist_ok=True)

    def clean(s):
        return s.replace(str(Path(tmp).absolute()), "/example").replace("  \n", "\n")

    output = {docs / "PROMPTS.md": clean(front), docs / "TOOLS.md": clean(tool_doc).rstrip() + "\n"}
    assert all("base64," not in s and str(ROOT) not in s for s in output.values())
    return output, schemas


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    docs, schemas = await render()
    for path, body in docs.items():
        if args.check:
            if path.read_text() != body:
                raise ValueError(f"Stale export: {path}")
        else:
            path.write_text(body)
        print(path, len(body))
    (ROOT / "runtime").mkdir(exist_ok=True)
    (ROOT / "runtime/schemas.json").write_text(pretty(schemas))


if __name__ == "__main__":
    asyncio.run(main())
