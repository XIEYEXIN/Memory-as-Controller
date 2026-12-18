"""CPU-only compatibility check using the deployment's actual vLLM parser and local tokenizer."""

import hashlib
import json
import sys
from pathlib import Path

from transformers import AutoTokenizer
from vllm.entrypoints.openai.chat_completion.protocol import ChatCompletionRequest
from vllm.tool_parsers.qwen3coder_tool_parser import Qwen3CoderToolParser


def run(model, schema_file):
    tokenizer = AutoTokenizer.from_pretrained(model, local_files_only=True)
    schemas = json.loads(Path(schema_file).read_text())
    root = Path(__file__).resolve().parents[1]
    system = (root / "SYSTEM_PROMPT.md").read_text()
    conv = [
        {"role": "system", "content": system},
        {
            "role": "user",
            "content": "Given a video: /video.mp4\nQuestion: What color is the square?\nOptions:\nA. Red\nB. Blue\nPlease answer the question based on the video and options. Give an analysis and a final answer with format: \nAnswer: X",
        },
    ]
    req = ChatCompletionRequest(
        model="Qwen3.5-9B",
        messages=conv,
        tools=schemas,
        tool_choice="auto",
        chat_template_kwargs={"enable_thinking": False},
    )
    schemas = [s.model_dump() for s in req.tools]
    xml = """I will inspect two moments.
<tool_call>
<function=get_video_duration>
<parameter=file_path>
/video.mp4
</parameter>
</function>
</tool_call>
<tool_call>
<function=extract_frame>
<parameter=video_path>
/video.mp4
</parameter>
<parameter=time_points>
[0.5,1.0]
</parameter>
</function>
</tool_call>"""
    parsed = Qwen3CoderToolParser(tokenizer).extract_tool_calls(xml, req)
    assert len(parsed.tool_calls) == 2 and parsed.tools_called
    assert json.loads(parsed.tool_calls[1].function.arguments)["time_points"] == [0.5, 1.0]
    assert len(set(t.id for t in parsed.tool_calls)) == 2
    print("Parser", [t.function.name for t in parsed.tool_calls], str(parsed.content).strip())
    rendered = tokenizer.apply_chat_template(
        conv, tools=schemas, tokenize=False, add_generation_prompt=True, enable_thinking=False
    )
    assert rendered.endswith("<think>\n\n</think>\n\n") and "get_video_duration" in rendered
    if "--export" in sys.argv or "--check" in sys.argv:
        path = root / "docs/QWEN.md"
        mark = chr(96) * 3
        body = (
            "# Qwen3.5-9B 的完整首轮模板\n\n"
            "以下由本地 tokenizer 使用 vLLM 的 ChatCompletionRequest 工具定义、"
            "主控的原系统提示及一道示意题渲染。首项和 ReAct 的输入相同。"
            "开头是模型模板自动添加的工具区。末尾空的思考区由 enable_thinking=false 生成。\n\n"
            + mark
            + "text\n"
            + rendered
            + mark
            + "\n\n"
            "## 两个独立调用的模型原始输出示例\n\n" + mark + "text\n" + xml + "\n" + mark + "\n\n"
            "该示例经 vLLM 的 Qwen3CoderToolParser 验证，得到两个不同 ID 的 tool_calls。"
            "ID 由解析器产生，主控无须自填。\n"
        )
        if "--export" in sys.argv:
            path.write_text(body)
        else:
            assert path.read_text() == body
    group = [
        dict(name=t.function.name, arguments=json.loads(t.function.arguments)) for t in parsed.tool_calls
    ]
    prev = [
        {
            "role": "assistant",
            "content": "Plan",
            "tool_calls": [dict(type="function", function=g) for g in group],
        },
        {"role": "tool", "content": '{"duration":2}'},
        {"role": "tool", "content": '{"success":true}'},
    ]

    def encode(seq, **kwargs):
        result = tokenizer.apply_chat_template(
            seq, tools=schemas, tokenize=True, enable_thinking=False, **kwargs
        )
        return result["input_ids"] if hasattr(result, "keys") else result

    for context in (conv, conv + prev):
        history = context + [dict(role="user", content="Return compact JSON.")]
        prefix = encode(history, add_generation_prompt=True)
        lengths = []
        for obj in [
            dict(tool_calls=group),
            dict(tool_calls=group[:1]),
            dict(final_answer="A"),
            dict(final_answer="B"),
        ]:
            act = json.dumps(obj, sort_keys=True, separators=(",", ":"))
            toks = tokenizer.encode(act, add_special_tokens=False)
            full = encode(
                history + [dict(role="assistant", content=act)],
                add_generation_prompt=False,
                continue_final_message=True,
            )
            assert full == prefix + toks, (full[-10:], toks[-10:], len(full), len(prefix))
            lengths.append(len(toks))
            ChatCompletionRequest(
                model="Qwen3.5-9B",
                messages=history + [dict(role="assistant", content=act)],
                temperature=0,
                tools=schemas,
                tool_choice="none",
                prompt_logprobs=1,
                continue_final_message=True,
                add_generation_prompt=False,
                return_token_ids=True,
                detokenize=False,
                max_tokens=1,
            )
        print(
            "Exact prefix and suffix",
            len(prefix),
            lengths,
            hashlib.sha256(str(prefix).encode()).hexdigest()[:12],
        )


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2])
