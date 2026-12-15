# v3-Stop · 终答复核

原生提案 → 纯答案池先选暂定答案 → 视图核验 → 缺口判定 → 提交或补查一次

[本组变化 · 6. 纯答案池复核](#6-纯答案池复核)　工具池和混合池沿用原流程。　[逐项评审](#5-工具和答案评审)　[决策计算](#7-决策与恢复)

## 1. Planner 完整输入

示例为第 3 步首提，T=0。原图 OCR 空返回，随后裁剪得到 img_1。下方每个输入框都是一次独立请求，按 Qwen3.5-9B 的聊天模板展开。固定工具说明和图片用占位符表示。题目、工具返回和评语为演示内容。

每次只在最近两组已选动作的最后一条反馈和图片之后附上执行前评价。恢复组无短评。

```text
<|im_start|>system
{11 fixed tool definitions and native tool-call instructions}

You are a multimodal assistant with tool access.

## Tool Usage Guidelines

Before using tools, analyze and plan:
- Carefully analyze the task requirements and image content
- Think about what information you need to answer the question
- Evaluate which tools are suitable for the current task and plan the usage sequence
- Consider how to combine outputs from multiple tools to derive the answer

When tools are appropriate:
- Need to examine details that are hard to see, such as small text, tiny objects, or subtle textures
- Need precise localization or counting
- Image content is complex and requires step-by-step regional analysis

When tools are not appropriate:
- Cropping or zooming would lose contextual information needed for the task
- Direct observation is already sufficient to answer the question

Best practices when using tools:
- Clear objectives: Know exactly what information you need to obtain, avoid blind operations
- Accurate regions: Ensure the region you're operating on is the one you truly need to analyze
- Analyze outputs: Think critically about tool results, combine them with direct observation to make judgments, don't replace what you actually see with inferential assumptions

If a tool call fails or returns an error, adapt by trying alternative tools or adjusting your approach.

## Image Reference
All images are referenced with unique IDs (img_0, img_1, ...). When calling tools, use these IDs to specify which image to operate on.<|im_end|>
<|im_start|>user
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP

Think step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.{image: img_0}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=ocr>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Extracted text:
</tool_response><|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The original image is available for OCR.","score":1,"suggestion":"Check whether the returned text is readable."},"evidence":{"evaluation":"OCR may recover the word on the panel.","score":1,"suggestion":"Check that the text belongs to the panel."}}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=crop>
<parameter=bbox_2d>
[0.2, 0.2, 0.6, 0.7]
</parameter>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]
</tool_response><|im_end|>
<|im_start|>user
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]{image: img_1}<|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The region is within the original image.","score":1,"suggestion":"Inspect the returned crop."},"evidence":{"evaluation":"A crop may make the letters easier to distinguish.","score":1,"suggestion":"Check whether the entire word is visible."}}<|im_end|>
<|im_start|>user
Action round 3. During the first 8 action steps, prefer checking a visual detail that distinguishes the options. If the evidence already suffices, you may submit the answer in the requested format.<|im_end|>
<|im_start|>assistant
<think>

</think>
```

<details>
<summary>第 1 步首提 · 无历史的完整输入</summary>

```text
<|im_start|>system
{11 fixed tool definitions and native tool-call instructions}

You are a multimodal assistant with tool access.

## Tool Usage Guidelines

Before using tools, analyze and plan:
- Carefully analyze the task requirements and image content
- Think about what information you need to answer the question
- Evaluate which tools are suitable for the current task and plan the usage sequence
- Consider how to combine outputs from multiple tools to derive the answer

When tools are appropriate:
- Need to examine details that are hard to see, such as small text, tiny objects, or subtle textures
- Need precise localization or counting
- Image content is complex and requires step-by-step regional analysis

When tools are not appropriate:
- Cropping or zooming would lose contextual information needed for the task
- Direct observation is already sufficient to answer the question

Best practices when using tools:
- Clear objectives: Know exactly what information you need to obtain, avoid blind operations
- Accurate regions: Ensure the region you're operating on is the one you truly need to analyze
- Analyze outputs: Think critically about tool results, combine them with direct observation to make judgments, don't replace what you actually see with inferential assumptions

If a tool call fails or returns an error, adapt by trying alternative tools or adjusting your approach.

## Image Reference
All images are referenced with unique IDs (img_0, img_1, ...). When calling tools, use these IDs to specify which image to operate on.<|im_end|>
<|im_start|>user
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP

Think step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.{image: img_0}<|im_end|>
<|im_start|>user
Action round 1. During the first 8 action steps, prefer checking a visual detail that distinguishes the options. If the evidence already suffices, you may submit the answer in the requested format.<|im_end|>
<|im_start|>assistant
<think>

</think>
```

</details>

第 9 个工具步起省略整条 Action round 消息。空的 think 标签由模板生成，模型关闭思考模式。

## 2. 五次补提

每次 T=1。最多一次首提、五次补提，收集四个不同合法动作即停。示例中首提为 B，补提一和三放弃，补提二给出更宽的裁剪，补提四给出局部图 OCR，补提五放弃。每个请求的最后一条 user 都列出当时尚未执行的候选。

<details>
<summary>补提 1 · 目标与缺失观察 · 完整输入</summary>

```text
<|im_start|>system
{11 fixed tool definitions and native tool-call instructions}

You are a multimodal assistant with tool access.

## Tool Usage Guidelines

Before using tools, analyze and plan:
- Carefully analyze the task requirements and image content
- Think about what information you need to answer the question
- Evaluate which tools are suitable for the current task and plan the usage sequence
- Consider how to combine outputs from multiple tools to derive the answer

When tools are appropriate:
- Need to examine details that are hard to see, such as small text, tiny objects, or subtle textures
- Need precise localization or counting
- Image content is complex and requires step-by-step regional analysis

When tools are not appropriate:
- Cropping or zooming would lose contextual information needed for the task
- Direct observation is already sufficient to answer the question

Best practices when using tools:
- Clear objectives: Know exactly what information you need to obtain, avoid blind operations
- Accurate regions: Ensure the region you're operating on is the one you truly need to analyze
- Analyze outputs: Think critically about tool results, combine them with direct observation to make judgments, don't replace what you actually see with inferential assumptions

If a tool call fails or returns an error, adapt by trying alternative tools or adjusting your approach.

## Image Reference
All images are referenced with unique IDs (img_0, img_1, ...). When calling tools, use these IDs to specify which image to operate on.<|im_end|>
<|im_start|>user
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP

Think step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.{image: img_0}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=ocr>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Extracted text:
</tool_response><|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The original image is available for OCR.","score":1,"suggestion":"Check whether the returned text is readable."},"evidence":{"evaluation":"OCR may recover the word on the panel.","score":1,"suggestion":"Check that the text belongs to the panel."}}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=crop>
<parameter=bbox_2d>
[0.2, 0.2, 0.6, 0.7]
</parameter>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]
</tool_response><|im_end|>
<|im_start|>user
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]{image: img_1}<|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The region is within the original image.","score":1,"suggestion":"Inspect the returned crop."},"evidence":{"evaluation":"A crop may make the letters easier to distinguish.","score":1,"suggestion":"Check whether the entire word is visible."}}<|im_end|>
<|im_start|>user
Action round 3. During the first 8 action steps, prefer checking a visual detail that distinguishes the options. If the evidence already suffices, you may submit the answer in the requested format.<|im_end|>
<|im_start|>user
Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative. Find an executable check that could correct a mistaken target or reveal a missing observation.
[{"args":{"answer":"B"},"tool":"ReturnAnswer"}]<|im_end|>
<|im_start|>assistant
<think>

</think>
```

</details>

<details>
<summary>补提 2 · 视野与测量 · 完整输入</summary>

```text
<|im_start|>system
{11 fixed tool definitions and native tool-call instructions}

You are a multimodal assistant with tool access.

## Tool Usage Guidelines

Before using tools, analyze and plan:
- Carefully analyze the task requirements and image content
- Think about what information you need to answer the question
- Evaluate which tools are suitable for the current task and plan the usage sequence
- Consider how to combine outputs from multiple tools to derive the answer

When tools are appropriate:
- Need to examine details that are hard to see, such as small text, tiny objects, or subtle textures
- Need precise localization or counting
- Image content is complex and requires step-by-step regional analysis

When tools are not appropriate:
- Cropping or zooming would lose contextual information needed for the task
- Direct observation is already sufficient to answer the question

Best practices when using tools:
- Clear objectives: Know exactly what information you need to obtain, avoid blind operations
- Accurate regions: Ensure the region you're operating on is the one you truly need to analyze
- Analyze outputs: Think critically about tool results, combine them with direct observation to make judgments, don't replace what you actually see with inferential assumptions

If a tool call fails or returns an error, adapt by trying alternative tools or adjusting your approach.

## Image Reference
All images are referenced with unique IDs (img_0, img_1, ...). When calling tools, use these IDs to specify which image to operate on.<|im_end|>
<|im_start|>user
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP

Think step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.{image: img_0}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=ocr>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Extracted text:
</tool_response><|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The original image is available for OCR.","score":1,"suggestion":"Check whether the returned text is readable."},"evidence":{"evaluation":"OCR may recover the word on the panel.","score":1,"suggestion":"Check that the text belongs to the panel."}}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=crop>
<parameter=bbox_2d>
[0.2, 0.2, 0.6, 0.7]
</parameter>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]
</tool_response><|im_end|>
<|im_start|>user
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]{image: img_1}<|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The region is within the original image.","score":1,"suggestion":"Inspect the returned crop."},"evidence":{"evaluation":"A crop may make the letters easier to distinguish.","score":1,"suggestion":"Check whether the entire word is visible."}}<|im_end|>
<|im_start|>user
Action round 3. During the first 8 action steps, prefer checking a visual detail that distinguishes the options. If the evidence already suffices, you may submit the answer in the requested format.<|im_end|>
<|im_start|>user
Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative. Try a different source region, measurement, or reading operation that would resolve a different uncertainty.
[{"args":{"answer":"B"},"tool":"ReturnAnswer"}]<|im_end|>
<|im_start|>assistant
<think>

</think>
```

</details>

<details>
<summary>补提 3 · 是否已有充分证据 · 完整输入</summary>

```text
<|im_start|>system
{11 fixed tool definitions and native tool-call instructions}

You are a multimodal assistant with tool access.

## Tool Usage Guidelines

Before using tools, analyze and plan:
- Carefully analyze the task requirements and image content
- Think about what information you need to answer the question
- Evaluate which tools are suitable for the current task and plan the usage sequence
- Consider how to combine outputs from multiple tools to derive the answer

When tools are appropriate:
- Need to examine details that are hard to see, such as small text, tiny objects, or subtle textures
- Need precise localization or counting
- Image content is complex and requires step-by-step regional analysis

When tools are not appropriate:
- Cropping or zooming would lose contextual information needed for the task
- Direct observation is already sufficient to answer the question

Best practices when using tools:
- Clear objectives: Know exactly what information you need to obtain, avoid blind operations
- Accurate regions: Ensure the region you're operating on is the one you truly need to analyze
- Analyze outputs: Think critically about tool results, combine them with direct observation to make judgments, don't replace what you actually see with inferential assumptions

If a tool call fails or returns an error, adapt by trying alternative tools or adjusting your approach.

## Image Reference
All images are referenced with unique IDs (img_0, img_1, ...). When calling tools, use these IDs to specify which image to operate on.<|im_end|>
<|im_start|>user
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP

Think step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.{image: img_0}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=ocr>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Extracted text:
</tool_response><|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The original image is available for OCR.","score":1,"suggestion":"Check whether the returned text is readable."},"evidence":{"evaluation":"OCR may recover the word on the panel.","score":1,"suggestion":"Check that the text belongs to the panel."}}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=crop>
<parameter=bbox_2d>
[0.2, 0.2, 0.6, 0.7]
</parameter>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]
</tool_response><|im_end|>
<|im_start|>user
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]{image: img_1}<|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The region is within the original image.","score":1,"suggestion":"Inspect the returned crop."},"evidence":{"evaluation":"A crop may make the letters easier to distinguish.","score":1,"suggestion":"Check whether the entire word is visible."}}<|im_end|>
<|im_start|>user
Action round 3. During the first 8 action steps, prefer checking a visual detail that distinguishes the options. If the evidence already suffices, you may submit the answer in the requested format.<|im_end|>
<|im_start|>user
Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative. Consider whether the original or returned image already supports a final answer. Submit only a defensible option; otherwise seek another observation.
[{"args":{"answer":"B"},"tool":"ReturnAnswer"},{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"}]<|im_end|>
<|im_start|>assistant
<think>

</think>
```

</details>

<details>
<summary>补提 4 · 独立复核 · 完整输入</summary>

```text
<|im_start|>system
{11 fixed tool definitions and native tool-call instructions}

You are a multimodal assistant with tool access.

## Tool Usage Guidelines

Before using tools, analyze and plan:
- Carefully analyze the task requirements and image content
- Think about what information you need to answer the question
- Evaluate which tools are suitable for the current task and plan the usage sequence
- Consider how to combine outputs from multiple tools to derive the answer

When tools are appropriate:
- Need to examine details that are hard to see, such as small text, tiny objects, or subtle textures
- Need precise localization or counting
- Image content is complex and requires step-by-step regional analysis

When tools are not appropriate:
- Cropping or zooming would lose contextual information needed for the task
- Direct observation is already sufficient to answer the question

Best practices when using tools:
- Clear objectives: Know exactly what information you need to obtain, avoid blind operations
- Accurate regions: Ensure the region you're operating on is the one you truly need to analyze
- Analyze outputs: Think critically about tool results, combine them with direct observation to make judgments, don't replace what you actually see with inferential assumptions

If a tool call fails or returns an error, adapt by trying alternative tools or adjusting your approach.

## Image Reference
All images are referenced with unique IDs (img_0, img_1, ...). When calling tools, use these IDs to specify which image to operate on.<|im_end|>
<|im_start|>user
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP

Think step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.{image: img_0}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=ocr>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Extracted text:
</tool_response><|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The original image is available for OCR.","score":1,"suggestion":"Check whether the returned text is readable."},"evidence":{"evaluation":"OCR may recover the word on the panel.","score":1,"suggestion":"Check that the text belongs to the panel."}}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=crop>
<parameter=bbox_2d>
[0.2, 0.2, 0.6, 0.7]
</parameter>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]
</tool_response><|im_end|>
<|im_start|>user
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]{image: img_1}<|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The region is within the original image.","score":1,"suggestion":"Inspect the returned crop."},"evidence":{"evaluation":"A crop may make the letters easier to distinguish.","score":1,"suggestion":"Check whether the entire word is visible."}}<|im_end|>
<|im_start|>user
Action round 3. During the first 8 action steps, prefer checking a visual detail that distinguishes the options. If the evidence already suffices, you may submit the answer in the requested format.<|im_end|>
<|im_start|>user
Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative. Try an independent way to check the most consequential visual claim.
[{"args":{"answer":"B"},"tool":"ReturnAnswer"},{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"}]<|im_end|>
<|im_start|>assistant
<think>

</think>
```

</details>

<details>
<summary>补提 5 · 其他路径 · 完整输入</summary>

```text
<|im_start|>system
{11 fixed tool definitions and native tool-call instructions}

You are a multimodal assistant with tool access.

## Tool Usage Guidelines

Before using tools, analyze and plan:
- Carefully analyze the task requirements and image content
- Think about what information you need to answer the question
- Evaluate which tools are suitable for the current task and plan the usage sequence
- Consider how to combine outputs from multiple tools to derive the answer

When tools are appropriate:
- Need to examine details that are hard to see, such as small text, tiny objects, or subtle textures
- Need precise localization or counting
- Image content is complex and requires step-by-step regional analysis

When tools are not appropriate:
- Cropping or zooming would lose contextual information needed for the task
- Direct observation is already sufficient to answer the question

Best practices when using tools:
- Clear objectives: Know exactly what information you need to obtain, avoid blind operations
- Accurate regions: Ensure the region you're operating on is the one you truly need to analyze
- Analyze outputs: Think critically about tool results, combine them with direct observation to make judgments, don't replace what you actually see with inferential assumptions

If a tool call fails or returns an error, adapt by trying alternative tools or adjusting your approach.

## Image Reference
All images are referenced with unique IDs (img_0, img_1, ...). When calling tools, use these IDs to specify which image to operate on.<|im_end|>
<|im_start|>user
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP

Think step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.{image: img_0}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=ocr>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Extracted text:
</tool_response><|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The original image is available for OCR.","score":1,"suggestion":"Check whether the returned text is readable."},"evidence":{"evaluation":"OCR may recover the word on the panel.","score":1,"suggestion":"Check that the text belongs to the panel."}}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=crop>
<parameter=bbox_2d>
[0.2, 0.2, 0.6, 0.7]
</parameter>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]
</tool_response><|im_end|>
<|im_start|>user
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]{image: img_1}<|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The region is within the original image.","score":1,"suggestion":"Inspect the returned crop."},"evidence":{"evaluation":"A crop may make the letters easier to distinguish.","score":1,"suggestion":"Check whether the entire word is visible."}}<|im_end|>
<|im_start|>user
Action round 3. During the first 8 action steps, prefer checking a visual detail that distinguishes the options. If the evidence already suffices, you may submit the answer in the requested format.<|im_end|>
<|im_start|>user
Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative. Use the feedback to propose a useful route still absent from the pool.
[{"args":{"answer":"B"},"tool":"ReturnAnswer"},{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"},{"args":{"image":"img_1"},"tool":"ocr"}]<|im_end|>
<|im_start|>assistant
<think>

</think>
```

</details>

## 3. Planner 输出

### assistant · 三种输出

工具调用。组内每个函数都使用同一种结构，整组是一个候选，每个函数占一步。

```json
{
  "role": "assistant",
  "content": "{optional text}",
  "tool_calls": [
    {
      "id": "{call ID}",
      "type": "function",
      "function": {"name": "ocr", "arguments": "{\"image\":\"img_1\"}"}
    }
  ]
}
```

终答。单独提交，末行为合法选项。

```text
Answer: B
```

放弃当前补提。继续尝试下一方向。

```text
NO_ALTERNATIVE
```

**单工具、工具组和终答的格式示例**。三种写法仅展示解析结构，第 2 节提案顺序见第 5 节。

```json
[
  {"tool": "ocr", "args": {"image": "img_1"}},
  {
    "tool": "ToolGroup",
    "args": {
      "calls": [
        {"tool": "crop", "args": {"image": "img_0", "bbox_2d": [0.2, 0.2, 0.6, 0.7]}},
        {"tool": "ocr", "args": {"image": "img_0"}}
      ]
    }
  },
  {"tool": "ReturnAnswer", "args": {"answer": "B"}}
]
```

图像 ID 必须来自已有输入。工具参数按对应契约解析。组内不能混入终答，组大小不能超过剩余步数。按解析后的完整动作去重，工具组保留顺序。

## 4. 基础打分

所有动作使用相同前缀。示例对局部图 OCR 的规范动作后缀取分，不传本轮补提指令或其他候选。

<details>
<summary>完整输入 · 末行是待打分的 assistant 后缀</summary>

```text
<|im_start|>system
You are a multimodal assistant with tool access.

## Tool Usage Guidelines

Before using tools, analyze and plan:
- Carefully analyze the task requirements and image content
- Think about what information you need to answer the question
- Evaluate which tools are suitable for the current task and plan the usage sequence
- Consider how to combine outputs from multiple tools to derive the answer

When tools are appropriate:
- Need to examine details that are hard to see, such as small text, tiny objects, or subtle textures
- Need precise localization or counting
- Image content is complex and requires step-by-step regional analysis

When tools are not appropriate:
- Cropping or zooming would lose contextual information needed for the task
- Direct observation is already sufficient to answer the question

Best practices when using tools:
- Clear objectives: Know exactly what information you need to obtain, avoid blind operations
- Accurate regions: Ensure the region you're operating on is the one you truly need to analyze
- Analyze outputs: Think critically about tool results, combine them with direct observation to make judgments, don't replace what you actually see with inferential assumptions

If a tool call fails or returns an error, adapt by trying alternative tools or adjusting your approach.

## Image Reference
All images are referenced with unique IDs (img_0, img_1, ...). When calling tools, use these IDs to specify which image to operate on.<|im_end|>
<|im_start|>user
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP

Think step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.{image: img_0}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=ocr>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Extracted text:
</tool_response><|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The original image is available for OCR.","score":1,"suggestion":"Check whether the returned text is readable."},"evidence":{"evaluation":"OCR may recover the word on the panel.","score":1,"suggestion":"Check that the text belongs to the panel."}}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=crop>
<parameter=bbox_2d>
[0.2, 0.2, 0.6, 0.7]
</parameter>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]
</tool_response><|im_end|>
<|im_start|>user
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]{image: img_1}<|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The region is within the original image.","score":1,"suggestion":"Inspect the returned crop."},"evidence":{"evaluation":"A crop may make the letters easier to distinguish.","score":1,"suggestion":"Check whether the entire word is visible."}}<|im_end|>
<|im_start|>user
Propose one next action for the current image question as a JSON object with exactly two fields: "tool" and "args". Use one registered tool name with its execution arguments, or ReturnAnswer with {"answer":"<option letter>"}. Image arguments use the available img_N IDs. For a single proposal output only the JSON object. When a list is requested, use the requested outer delimiters.
Registered functions:
{11 registered function objects as canonical JSON}
Action round 3. During the first 8 action steps, prefer checking a visual detail that distinguishes the options. If the evidence already suffices, you may submit the answer in the requested format.<|im_end|>
<|im_start|>user
Represent the next action as compact canonical JSON with sorted keys, using the original image tool name and execution arguments. For a final answer use ReturnAnswer and its answer argument. Omit explanation.<|im_end|>
<|im_start|>assistant
<think>

</think>

{"args":{"image":"img_1"},"tool":"ocr"}
```

</details>

前八步保留 Action round 这一行。仅计算动作后缀的平均 token 对数概率 $z_i$，只有一个候选时令 $z_i=0$。

## 5. 工具和答案评审

**本轮候选池**沿用第 2 节的提案顺序，编号从 0 开始。以下用同一道演示题展示模拟输出和分数。

```json
[
  {"call":{"args":{"answer":"B"},"tool":"ReturnAnswer"},"candidate_id":"0"},
  {"call":{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"},"candidate_id":"1"},
  {"call":{"args":{"image":"img_1"},"tool":"ocr"},"candidate_id":"2"}
]
```

**#0 提交 B → S 一次。#1 扩大裁剪 → N、G 各一次。#2 对 img_1 做 OCR → N、G 各一次。** 共 5 次独立请求，不计重试。工具组整体占一个 ID，N、G 各给整组一个分。每次请求的 candidates 数组只有一项，返回值由请求的 ID 和评估轴配回该项。

这里演示工具与答案混合的候选池。纯答案池跳过本节，直接走第 6 节。

step 从 1 开始，group 记录组内首个工具的步号。N 评尚未执行的工具能否带来新证据，G 检查可执行性和历史完全重复，S 评已有证据能否支持指定答案。第 1、2 步是历史，编号与候选 ID 无关。第 1 步返回了非空的固定前缀，记录为 success=true，但没有识别出文字。

每个输入框从 system 一直展开到 assistant 开始生成的位置。评审温度 T=0.1。N、S 读取成功调用的文字记录，G 读取全部调用和错误。它们看不到图片像素、Planner 的计划、基础分、其他评语或本轮未来的工具结果。输出 schema 由接口单独约束。

G 的 prior_identical_steps 列出完全相同的历史调用步号。单工具逐条比对，工具组按整组和顺序比对。G 的 system 只附当前候选涉及的工具契约。

### N → #1　扩大原图裁剪范围能补到什么证据？

```text
<|im_start|>system
Score the expected evidence gain of this proposed action for the image question. Read the tool arguments and the successful observations in information. The candidate has not run.
+1: The action can reveal a needed detail or produce an input for a useful next step. Examples include locating an object to crop, reading characters from a sign, or comparing two specified regions by relative depth.
0: The action rechecks a detail without a clear gain. Small changes to an overlapping crop can still be useful if the first crop cut off the target.
-1: The action repeats a resolved check without adding information, examines an unrelated region, or produces an intermediate result that the remaining budget cannot use.
Distinguish tool inputs from observations. A label supplied to visualize_regions is drawn by the caller. A crop returns pixels to the main agent; its image ID and coordinates alone do not tell you what those pixels show.
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.<|im_end|>
<|im_start|>user
{"candidates":[{"call":{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"},"candidate_id":"1"}],"information":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"observation":"Extracted text: ","step":1,"success":true},{"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"observation":"Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]","step":2,"success":true}],"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP\n\nThink step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line: \nAnswer: [single capital letter]\n\nDo not include any text after the answer.","remaining_action_rounds":18,"visual_access":"Planner sees original and returned images. Evaluator sees text and image references."}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**assistant 输出示例**

```json
{
  "score": 0,
  "evaluation": "The wider crop adds context, but the record shows no clear need for more surrounding pixels.",
  "suggestion": "Check whether the previous crop clipped any letters."
}
```

### G → #1　新框是否合法，是否与第 2 步完全相同？

```text
<|im_start|>system
Check whether this action can execute under its MuSE tool contract and whether it exactly repeats an executed call. Apply the first matching rule.
-1: The function or a required field is missing, a value has the wrong type, a bounding box violates the function's coordinate rules, or the action refers to an image ID known to be unavailable. Identify the field.
-1: prior_identical_steps contains an executed match. Cite its step. The same function on a different image, box, query, or argument list is a distinct call.
0: A necessary input cannot be verified from the record. Identify what is uncertain.
+1: The call meets its contract and has no exact match. Judge a crop's coordinates relative to its named source image. Expected gain and contents of unseen pixels are outside this axis.
Tool contract:
[{"description":"Crop a region from an image. Use localize_objects first if bbox is unknown.","name":"crop","parameters":{"properties":{"bbox_2d":{"description":"Bounding box as [left, top, right, bottom], values between 0 and 1","items":{"type":"number"},"maxItems":4,"minItems":4,"type":"array"},"image":{"description":"Image ID (e.g., 'img_0')","type":"string"}},"required":["image","bbox_2d"],"type":"object"}}]
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.<|im_end|>
<|im_start|>user
{"candidates":[{"call":{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"},"candidate_id":"1"}],"history":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"observation":"Extracted text: ","step":1,"success":true},{"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"observation":"Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]","step":2,"success":true}],"prior_identical_steps":[],"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP\n\nThink step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line: \nAnswer: [single capital letter]\n\nDo not include any text after the answer.","visual_access":"Planner sees original and returned images. Evaluator sees text and image references."}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**assistant 输出示例**

```json
{
  "score": 1,
  "evaluation": "The box is valid on img_0 and differs from the box used at step 2.",
  "suggestion": "Keep the coordinates relative to the original image."
}
```

### N → #2　在局部图上识字能补到什么证据？

```text
<|im_start|>system
Score the expected evidence gain of this proposed action for the image question. Read the tool arguments and the successful observations in information. The candidate has not run.
+1: The action can reveal a needed detail or produce an input for a useful next step. Examples include locating an object to crop, reading characters from a sign, or comparing two specified regions by relative depth.
0: The action rechecks a detail without a clear gain. Small changes to an overlapping crop can still be useful if the first crop cut off the target.
-1: The action repeats a resolved check without adding information, examines an unrelated region, or produces an intermediate result that the remaining budget cannot use.
Distinguish tool inputs from observations. A label supplied to visualize_regions is drawn by the caller. A crop returns pixels to the main agent; its image ID and coordinates alone do not tell you what those pixels show.
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.<|im_end|>
<|im_start|>user
{"candidates":[{"call":{"args":{"image":"img_1"},"tool":"ocr"},"candidate_id":"2"}],"information":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"observation":"Extracted text: ","step":1,"success":true},{"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"observation":"Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]","step":2,"success":true}],"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP\n\nThink step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line: \nAnswer: [single capital letter]\n\nDo not include any text after the answer.","remaining_action_rounds":18,"visual_access":"Planner sees original and returned images. Evaluator sees text and image references."}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**assistant 输出示例**

```json
{
  "score": 1,
  "evaluation": "Reading the cropped panel could distinguish the options after OCR returned no text on the original.",
  "suggestion": "Compare the extracted letters with the options."
}
```

### G → #2　局部图是否可用，是否重复第 1 步？

```text
<|im_start|>system
Check whether this action can execute under its MuSE tool contract and whether it exactly repeats an executed call. Apply the first matching rule.
-1: The function or a required field is missing, a value has the wrong type, a bounding box violates the function's coordinate rules, or the action refers to an image ID known to be unavailable. Identify the field.
-1: prior_identical_steps contains an executed match. Cite its step. The same function on a different image, box, query, or argument list is a distinct call.
0: A necessary input cannot be verified from the record. Identify what is uncertain.
+1: The call meets its contract and has no exact match. Judge a crop's coordinates relative to its named source image. Expected gain and contents of unseen pixels are outside this axis.
Tool contract:
[{"description":"Extract text from an image. Returns empty if no text found.","name":"ocr","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"}},"required":["image"],"type":"object"}}]
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.<|im_end|>
<|im_start|>user
{"candidates":[{"call":{"args":{"image":"img_1"},"tool":"ocr"},"candidate_id":"2"}],"history":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"observation":"Extracted text: ","step":1,"success":true},{"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"observation":"Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]","step":2,"success":true}],"prior_identical_steps":[],"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP\n\nThink step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line: \nAnswer: [single capital letter]\n\nDo not include any text after the answer.","visual_access":"Planner sees original and returned images. Evaluator sees text and image references."}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**assistant 输出示例**

```json
{
  "score": 1,
  "evaluation": "The crop exists and the previous OCR call used a different image.",
  "suggestion": "Use img_1 as the OCR input."
}
```

### S → #0　现有证据是否足以提交 B（EXIT）？

四组参考问答来自 HR-Bench 的其他图片。S 只给当前的 B 评分，其他选项作为题目的一部分可见。

```text
<|im_start|>system
Judge whether the available observations are sufficient to return the submitted answer to this question.
+1: The available observations support the submitted answer.
0: Sufficiency remains uncertain. The main agent may have seen detail unavailable to you.
-1: The submitted answer lacks necessary support or conflicts with the observations.
Reference questions and correct answers from separate images illustrate the answer format. Judge this candidate using only its own evidence.

What is the color of the pants worn by the person in the image?
(A) Black
(B) No person in the image
(C) Blue
(D) Red
Correct answer: (A) Black

Who is the founder of the company that makes the square white adapter shown in the image?
(A) Steve Jobs
(B) Bill Gates
(C) Jeff Bezos
(D) Wenbin Wang
Correct answer: (A) Steve Jobs

What is the relative position of the small white building compared to the water?
(A) To the right of the water
(B) To the left of the water
(C) Behind the water
(D) In front of the water
Correct answer: (A) To the right of the water

What direction are the chairs facing in the image?
(A) The chairs are facing each other
(B) The chairs are facing towards the staircase
(C) The chairs are facing the window
(D) The chairs are facing away from each other
Correct answer: (A) The chairs are facing each other
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.<|im_end|>
<|im_start|>user
{"candidates":[{"call":{"args":{"answer":"B"},"tool":"ReturnAnswer"},"candidate_id":"0"}],"information":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"observation":"Extracted text: ","step":1,"success":true},{"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"observation":"Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]","step":2,"success":true}],"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP\n\nThink step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line: \nAnswer: [single capital letter]\n\nDo not include any text after the answer.","visual_access":"Planner sees original and returned images. Evaluator sees text and image references."}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**assistant 输出示例**

```json
{
  "score": 0,
  "evaluation": "The crop may show EXIT, but the text record does not confirm the letters.",
  "suggestion": "Read the lettering in the crop before submitting B."
}
```

**逐候选 N、G、S 共用的 输出 schema**

```json
{
  "type": "json_schema",
  "json_schema": {
    "name": "action_review",
    "strict": true,
    "schema": {
      "type": "object",
      "additionalProperties": false,
      "required": [
        "score",
        "evaluation",
        "suggestion"
      ],
      "properties": {
        "score": {
          "type": "integer",
          "enum": [
            -1,
            0,
            1
          ]
        },
        "evaluation": {
          "type": "string",
          "minLength": 1,
          "maxLength": 140
        },
        "suggestion": {
          "type": "string",
          "minLength": 1,
          "maxLength": 140
        }
      }
    }
  }
}
```

每个候选的每个轴最多尝试两次，失败记 null。evaluation 和 suggestion 各用一个英文句子，最多 18 词、140 字符，以句点结尾。

## 6. 纯答案池复核

只有池中全是终答时进入。按基础分选暂定答案，不运行上一节的 S。若本题已用过额外取证或剩余不足两步，直接提交暂定答案。

另举一条分支。沿用同一题和两步历史，假设本轮只提出 B 和 A，基础分分别为 −0.12 和 −0.28。暂定答案为 B。下面两项检查只决定是否补查，均不产生排序分。

### 局部视图核验 → 检查 img_1 能看清什么

仅在已有适用局部图时使用最近一张。不传暂定答案、Planner 理由或旧评价。没有对应图时跳过，视图核验结果记 null。

```text
<|im_start|>system
Inspect only the supplied view for the visual detail requested in the question. Mark visibility as clear, partial, absent, or unknown. Describe only what is directly visible in one short English sentence. If the question requires context outside this view, mark it partial or unknown. Do not choose an option. Return JSON with visibility and observation.<|im_end|>
<|im_start|>user
Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP{image: img_1}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**assistant 输出示例**

```json
{
  "visibility": "partial",
  "observation": "Only the beginning of the printed word is clear."
}
```

**视图核验 输出 schema**

```json
{
  "type": "object",
  "required": [
    "visibility",
    "observation"
  ],
  "properties": {
    "visibility": {
      "type": "string",
      "enum": [
        "clear",
        "partial",
        "absent",
        "unknown"
      ]
    },
    "observation": {
      "type": "string"
    }
  },
  "additionalProperties": false
}
```

### 证据缺口判定 → 是否值得为暂定答案 B 再查一次？

```text
<|im_start|>system
Check whether a specific missing fact can still be tested with one available tool. The main agent has seen the original and returned images. Missing text alone cannot establish missing visual evidence. A partial view alone cannot invalidate an observation from another view.
Request a check only when the missing fact could change the answer and a specific feasible tool can test it. Otherwise allow submission. Never suggest a different option.
Return JSON with check (boolean), gap (one short English sentence or null), and tool (one registered name or null).<|im_end|>
<|im_start|>user
{"available_images":["img_0","img_1"],"available_tools":["ocr","localize_objects","zoom_in","calculator","crop","visualize_regions","estimate_region_depth","estimate_object_depth","get_image2images_similarity","get_image2texts_similarity","get_text2images_similarity"],"history":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"observation":"Extracted text: ","step":1,"success":true},{"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"observation":"Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]","step":2,"success":true}],"provisional_answer":"B","question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP","remaining_action_rounds":18,"view_review":{"observation":"Only the beginning of the printed word is clear.","visibility":"partial"}}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**assistant 输出示例**

```json
{
  "check": true,
  "gap": "Read the complete word on the cropped panel.",
  "tool": "ocr"
}
```

**缺口判定 输出 schema**

```json
{
  "type": "object",
  "required": [
    "check",
    "gap",
    "tool"
  ],
  "properties": {
    "check": {
      "type": "boolean"
    },
    "gap": {
      "type": [
        "string",
        "null"
      ]
    },
    "tool": {
      "enum": [
        null,
        "ocr",
        "localize_objects",
        "zoom_in",
        "calculator",
        "crop",
        "visualize_regions",
        "estimate_region_depth",
        "estimate_object_depth",
        "get_image2images_similarity",
        "get_image2texts_similarity",
        "get_text2images_similarity"
      ]
    }
  },
  "additionalProperties": false
}
```

check 为 false 时 gap、tool 均为 null，提交暂定答案。只有 check 为 true 且给出具体缺口和可用工具时才补提。

### Planner · 仅补查一次

仅在需要补查时发出，T=0.5。

```text
<|im_start|>system
{11 fixed tool definitions and native tool-call instructions}

You are a multimodal assistant with tool access.

## Tool Usage Guidelines

Before using tools, analyze and plan:
- Carefully analyze the task requirements and image content
- Think about what information you need to answer the question
- Evaluate which tools are suitable for the current task and plan the usage sequence
- Consider how to combine outputs from multiple tools to derive the answer

When tools are appropriate:
- Need to examine details that are hard to see, such as small text, tiny objects, or subtle textures
- Need precise localization or counting
- Image content is complex and requires step-by-step regional analysis

When tools are not appropriate:
- Cropping or zooming would lose contextual information needed for the task
- Direct observation is already sufficient to answer the question

Best practices when using tools:
- Clear objectives: Know exactly what information you need to obtain, avoid blind operations
- Accurate regions: Ensure the region you're operating on is the one you truly need to analyze
- Analyze outputs: Think critically about tool results, combine them with direct observation to make judgments, don't replace what you actually see with inferential assumptions

If a tool call fails or returns an error, adapt by trying alternative tools or adjusting your approach.

## Image Reference
All images are referenced with unique IDs (img_0, img_1, ...). When calling tools, use these IDs to specify which image to operate on.<|im_end|>
<|im_start|>user
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP

Think step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.{image: img_0}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=ocr>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Extracted text:
</tool_response><|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The original image is available for OCR.","score":1,"suggestion":"Check whether the returned text is readable."},"evidence":{"evaluation":"OCR may recover the word on the panel.","score":1,"suggestion":"Check that the text belongs to the panel."}}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=crop>
<parameter=bbox_2d>
[0.2, 0.2, 0.6, 0.7]
</parameter>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]
</tool_response><|im_end|>
<|im_start|>user
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]{image: img_1}<|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The region is within the original image.","score":1,"suggestion":"Inspect the returned crop."},"evidence":{"evaluation":"A crop may make the letters easier to distinguish.","score":1,"suggestion":"Check whether the entire word is visible."}}<|im_end|>
<|im_start|>user
Action round 3. During the first 8 action steps, prefer checking a visual detail that distinguishes the options. If the evidence already suffices, you may submit the answer in the requested format.<|im_end|>
<|im_start|>user
Test the unresolved fact below using one native tool call. Use only available inputs. If no useful check is possible, return NO_ALTERNATIVE alone. Do not submit an answer.
Unresolved fact: Read the complete word on the cropped panel.
Suggested tool: ocr<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**assistant · 单个工具或放弃**

```json
{
  "role": "assistant",
  "content": "",
  "tool_calls": [
    {
      "id": "{call ID}",
      "type": "function",
      "function": {"name": "ocr", "arguments": "{\"image\":\"img_1\"}"}
    }
  ]
}
```

```text
NO_ALTERNATIVE
```

补查只产生一个新工具候选，单独编号 #0。它与前文混合池的 #2 调用相同。N、G 只接收该工具、原题和执行历史，不接收暂定答案、视图核验或缺口判定。这里没有与 B 竞争的加权排序。

### N → 补查 #0　对 img_1 做 OCR

```text
<|im_start|>system
Score the expected evidence gain of this proposed action for the image question. Read the tool arguments and the successful observations in information. The candidate has not run.
+1: The action can reveal a needed detail or produce an input for a useful next step. Examples include locating an object to crop, reading characters from a sign, or comparing two specified regions by relative depth.
0: The action rechecks a detail without a clear gain. Small changes to an overlapping crop can still be useful if the first crop cut off the target.
-1: The action repeats a resolved check without adding information, examines an unrelated region, or produces an intermediate result that the remaining budget cannot use.
Distinguish tool inputs from observations. A label supplied to visualize_regions is drawn by the caller. A crop returns pixels to the main agent; its image ID and coordinates alone do not tell you what those pixels show.
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.<|im_end|>
<|im_start|>user
{"candidates":[{"call":{"args":{"image":"img_1"},"tool":"ocr"},"candidate_id":"0"}],"information":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"observation":"Extracted text: ","step":1,"success":true},{"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"observation":"Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]","step":2,"success":true}],"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP\n\nThink step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line: \nAnswer: [single capital letter]\n\nDo not include any text after the answer.","remaining_action_rounds":18,"visual_access":"Planner sees original and returned images. Evaluator sees text and image references."}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**assistant 输出示例**

```json
{
  "score": 1,
  "evaluation": "Reading the cropped panel could distinguish the options after OCR returned no text on the original.",
  "suggestion": "Compare the extracted letters with the options."
}
```

### G → 补查 #0　对 img_1 做 OCR

```text
<|im_start|>system
Check whether this action can execute under its MuSE tool contract and whether it exactly repeats an executed call. Apply the first matching rule.
-1: The function or a required field is missing, a value has the wrong type, a bounding box violates the function's coordinate rules, or the action refers to an image ID known to be unavailable. Identify the field.
-1: prior_identical_steps contains an executed match. Cite its step. The same function on a different image, box, query, or argument list is a distinct call.
0: A necessary input cannot be verified from the record. Identify what is uncertain.
+1: The call meets its contract and has no exact match. Judge a crop's coordinates relative to its named source image. Expected gain and contents of unseen pixels are outside this axis.
Tool contract:
[{"description":"Extract text from an image. Returns empty if no text found.","name":"ocr","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"}},"required":["image"],"type":"object"}}]
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.<|im_end|>
<|im_start|>user
{"candidates":[{"call":{"args":{"image":"img_1"},"tool":"ocr"},"candidate_id":"0"}],"history":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"observation":"Extracted text: ","step":1,"success":true},{"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"observation":"Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]","step":2,"success":true}],"prior_identical_steps":[],"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP\n\nThink step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line: \nAnswer: [single capital letter]\n\nDo not include any text after the answer.","visual_access":"Planner sees original and returned images. Evaluator sees text and image references."}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**assistant 输出示例**

```json
{
  "score": 1,
  "evaluation": "The crop exists and the previous OCR call used a different image.",
  "suggestion": "Use img_1 as the OCR input."
}
```

本例 N=+1 且 G=+1，通过补查条件，执行 OCR，暂不提交 B。两轴复用第 5 节的输出 schema。

合法且 N=+1、G=+1 才执行。执行后回到下一轮。放弃、无效、缺分或不满足评分条件均提交原暂定答案。不允许复核模型更换字母。每题至多一次额外取证。

## 7. 决策与恢复

### 同一轮怎样选出一个动作（工具池或混合池）

**① 基础分。** $P(x)$ 是第 4 节所有候选共用的图文前缀。$t_{i,1:L_i}$ 是候选 $i$ 规范 JSON 的 token 序列。工具、工具组和终答都只计算自身后缀的平均对数概率。单候选令 $z_i=0$。

$$
z_i=\frac{1}{L_i}\sum_{\ell=1}^{L_i}\log p_\theta(t_{i,\ell}\mid P(x),t_{i,<\ell}).
$$

**② 评估分。** 同一个工具候选取 N 和 G 的平均。答案直接取 S。

$$
F_i=\begin{cases}
(N_i+G_i)/2 & \text{tool or tool group},\\
S_i & \text{answer}.
\end{cases}
$$

工具只有一轴有效时直接用该轴，不除以二。某项所有适用评分都缺失时，排序暂取 $F_i=0$，原始记录保留 null。评价和建议文本不参与加分。

**③ 全池比较。** 取 $\beta=2$，基础权重 $e^{z_i}$ 乘以评审倍率 $e^{2F_i}$。等价的归一化概率和实际初选规则为

$$
d_i=z_i+2F_i,\qquad
\pi_i=\frac{\exp(d_i)}{\sum_{j=0}^{K-1}\exp(d_j)},\qquad
i^\star=\arg\max_i d_i.
$$

程序直接比较 $d_i$，同分保留先入池项。下列 $z_i$ 为演算假设，评审值取自第 5 节的输出示例。

- **#0 提交 B**　$S=0$，$d_0=-0.12+2(0)=-0.12$，对应 10.2%。
- **#1 扩大裁剪**　$N=0,G=1$，$d_1=-0.32+2(0+1)/2=0.68$，对应 22.8%。
- **#2 局部图 OCR**　$N=1,G=1$，$d_2=-0.24+2(1+1)/2=1.76$，对应 67.0%。

仅看基础分会提交 B。加入评审后 #2 最高，本轮未触发恢复，只执行 `ocr(img_1)`。本轮为混合池，不触发纯答案复核。

### 何时跳过初选，直接采用恢复动作

单个工具候选也照常评审。工具若只有 N 为 −1，G 为 0 或缺失，不触发全负恢复。本节只处理空池、工具池和混合池。

空池或全池每个适用评分都有效且为最低档时，恢复一次。最低档为 −1。缺分不当作最低档。恢复温度 T=0.5。下面分别展示补提结束后，全负和空池两种情况下的恢复请求。

<details>
<summary>全负工具池 · 恢复的完整输入</summary>

```text
<|im_start|>system
{11 fixed tool definitions and native tool-call instructions}

You are a multimodal assistant with tool access.

## Tool Usage Guidelines

Before using tools, analyze and plan:
- Carefully analyze the task requirements and image content
- Think about what information you need to answer the question
- Evaluate which tools are suitable for the current task and plan the usage sequence
- Consider how to combine outputs from multiple tools to derive the answer

When tools are appropriate:
- Need to examine details that are hard to see, such as small text, tiny objects, or subtle textures
- Need precise localization or counting
- Image content is complex and requires step-by-step regional analysis

When tools are not appropriate:
- Cropping or zooming would lose contextual information needed for the task
- Direct observation is already sufficient to answer the question

Best practices when using tools:
- Clear objectives: Know exactly what information you need to obtain, avoid blind operations
- Accurate regions: Ensure the region you're operating on is the one you truly need to analyze
- Analyze outputs: Think critically about tool results, combine them with direct observation to make judgments, don't replace what you actually see with inferential assumptions

If a tool call fails or returns an error, adapt by trying alternative tools or adjusting your approach.

## Image Reference
All images are referenced with unique IDs (img_0, img_1, ...). When calling tools, use these IDs to specify which image to operate on.<|im_end|>
<|im_start|>user
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP

Think step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.{image: img_0}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=ocr>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Extracted text:
</tool_response><|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The original image is available for OCR.","score":1,"suggestion":"Check whether the returned text is readable."},"evidence":{"evaluation":"OCR may recover the word on the panel.","score":1,"suggestion":"Check that the text belongs to the panel."}}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=crop>
<parameter=bbox_2d>
[0.2, 0.2, 0.6, 0.7]
</parameter>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]
</tool_response><|im_end|>
<|im_start|>user
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]{image: img_1}<|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The region is within the original image.","score":1,"suggestion":"Inspect the returned crop."},"evidence":{"evaluation":"A crop may make the letters easier to distinguish.","score":1,"suggestion":"Check whether the entire word is visible."}}<|im_end|>
<|im_start|>user
Action round 3. During the first 8 action steps, prefer checking a visual detail that distinguishes the options. If the evidence already suffices, you may submit the answer in the requested format.<|im_end|>
<|im_start|>user
Review the unexecuted proposals, fallible evaluations and validation errors below. Give one original MuSE reply: issue a native tool call or submit your answer in the requested Answer: format. Use only actual observations.
{"candidates":[{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"}],"grades":[{"consistency":{"evaluation":"The crop exactly repeats step 2.","score":-1,"suggestion":"Use a different bounding box."},"evidence":{"evaluation":"This crop repeats an earlier view.","score":-1,"suggestion":"Check a different region."}}],"trigger":"all_applicable_negative","validation":["duplicate","duplicate","duplicate","duplicate","duplicate"]}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

</details>

<details>
<summary>空池 · 恢复的完整输入</summary>

```text
<|im_start|>system
{11 fixed tool definitions and native tool-call instructions}

You are a multimodal assistant with tool access.

## Tool Usage Guidelines

Before using tools, analyze and plan:
- Carefully analyze the task requirements and image content
- Think about what information you need to answer the question
- Evaluate which tools are suitable for the current task and plan the usage sequence
- Consider how to combine outputs from multiple tools to derive the answer

When tools are appropriate:
- Need to examine details that are hard to see, such as small text, tiny objects, or subtle textures
- Need precise localization or counting
- Image content is complex and requires step-by-step regional analysis

When tools are not appropriate:
- Cropping or zooming would lose contextual information needed for the task
- Direct observation is already sufficient to answer the question

Best practices when using tools:
- Clear objectives: Know exactly what information you need to obtain, avoid blind operations
- Accurate regions: Ensure the region you're operating on is the one you truly need to analyze
- Analyze outputs: Think critically about tool results, combine them with direct observation to make judgments, don't replace what you actually see with inferential assumptions

If a tool call fails or returns an error, adapt by trying alternative tools or adjusting your approach.

## Image Reference
All images are referenced with unique IDs (img_0, img_1, ...). When calling tools, use these IDs to specify which image to operate on.<|im_end|>
<|im_start|>user
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP

Think step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.{image: img_0}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=ocr>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Extracted text:
</tool_response><|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The original image is available for OCR.","score":1,"suggestion":"Check whether the returned text is readable."},"evidence":{"evaluation":"OCR may recover the word on the panel.","score":1,"suggestion":"Check that the text belongs to the panel."}}<|im_end|>
<|im_start|>assistant
<tool_call>
<function=crop>
<parameter=bbox_2d>
[0.2, 0.2, 0.6, 0.7]
</parameter>
<parameter=image>
img_0
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]
</tool_response><|im_end|>
<|im_start|>user
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]{image: img_1}<|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The region is within the original image.","score":1,"suggestion":"Inspect the returned crop."},"evidence":{"evaluation":"A crop may make the letters easier to distinguish.","score":1,"suggestion":"Check whether the entire word is visible."}}<|im_end|>
<|im_start|>user
Action round 3. During the first 8 action steps, prefer checking a visual detail that distinguishes the options. If the evidence already suffices, you may submit the answer in the requested format.<|im_end|>
<|im_start|>user
Review the unexecuted proposals, fallible evaluations and validation errors below. Give one original MuSE reply: issue a native tool call or submit your answer in the requested Answer: format. Use only actual observations.
{"candidates":[],"grades":[],"trigger":"no_legal_candidates","validation":["Incomplete native proposal: length","Incomplete native proposal: length","Incomplete native proposal: length","Incomplete native proposal: length","Incomplete native proposal: length","Incomplete native proposal: length"]}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

</details>

候选和评价按位置对齐，答案的评价键为 sufficiency。恢复输出是第 3 节的原生工具调用、工具组或独立终答。合法回复直接采用，不重评、不递归。无有效恢复动作时记失败。

## 8. 执行与预算兜底

只执行选中项。选中答案直接提交，使用工具则把实际结果写入下一轮。达到 20 步后单独使用原图和原题，不传历史、评审或工具。

```text
<|im_start|>system
Answer the image question using the supplied original images. Follow the response format in the question.<|im_end|>
<|im_start|>user
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP

Think step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.{image: img_0}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**assistant · 末行**

```text
Answer: B
```

<details>
<summary>工具反馈格式与 OCR 提示词</summary>

纯文字结果直接作为 tool 消息。带图片时先记录生成的 ID 和描述，再附图片。无附加数据时省略描述后的句点与数据。

```text
Generated {output_id}: {description}. {formatted_data}
{Key}: {value}
Error: {error}
An error occurred when calling tool `{tool_name}`:
{exception_type}: {exception_message}
Traceback:
{traceback_info}
```

图像描述按实际工具选用。

```text
Zoomed in {img} at bbox_2d {bbox_2d} by {factor}x
Cropped {img} at bbox_2d {bbox_2d}
Localized {objects_str} in {img}
Visualized {num_regions} regions on {img}
```

OCR 子模型的输入为待识别图片和以下提示。

```text
OCR:
```

</details>
