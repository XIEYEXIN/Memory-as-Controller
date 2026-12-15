# v3-Proposal · 候选提出

自由首提 → 按工具类别补提或补一个裁剪 → N/G/S 评审 → 选择动作

[本组变化 · 2. 五次补提](#2-五次补提)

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

受限补提只允许本类工具或放弃。已有动作覆盖该类就跳过。首提和补提三均可答可查，不要求每轮给出答案。

<details>
<summary>补提 1 · 定位 · 完整输入</summary>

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
Propose one useful next check in the assigned family. Every function in a group must belong to that family. Use native function calls. Choose a check that can resolve a specific missing observation using inputs already available. If this family cannot help, return NO_ALTERNATIVE alone. Do not submit an answer.
Assigned family: Locate or re-query the target with localize_objects. After an empty detection, try a different visible description only if it can still identify the requested target.
Earlier proposals are unexecuted:
[{"args":{"answer":"B"},"tool":"ReturnAnswer"}]<|im_end|>
<|im_start|>assistant
<think>

</think>
```

</details>

<details>
<summary>补提 2 · 局部查看 · 完整输入</summary>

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
Propose one useful next check in the assigned family. Every function in a group must belong to that family. Use native function calls. Choose a check that can resolve a specific missing observation using inputs already available. If this family cannot help, return NO_ALTERNATIVE alone. Do not submit an answer.
Assigned family: Inspect the region or its context with crop, zoom_in, or visualize_regions. A new drawing alone does not reveal detail.
Earlier proposals are unexecuted:
[{"args":{"answer":"B"},"tool":"ReturnAnswer"}]<|im_end|>
<|im_start|>assistant
<think>

</think>
```

</details>

上轮定位成功、唯一目标框可追溯且估计线性细节增益大于 1.3 时，程序用原图坐标生成一个裁剪，替代这次请求。宽高各扩大 20%，边界裁到 [0,1]。重复或无法映射时仍用上面的提示。程序候选同样占一个名额并接受评审。

```json
{
  "input": {"source": "img_0", "bbox_2d": [0.3, 0.2, 0.5, 0.6]},
  "candidate": {"tool": "crop", "args": {"image": "img_0", "bbox_2d": [0.28, 0.16, 0.52, 0.64]}}
}
```

<details>
<summary>补提 3 · 自由补充 · 完整输入</summary>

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
Propose one distinct next action. Use native tool calls to check a useful unresolved detail, or use the requested Answer: format if the evidence is sufficient. Return NO_ALTERNATIVE alone if there is no useful alternative.
Earlier proposals are unexecuted:
[{"args":{"answer":"B"},"tool":"ReturnAnswer"},{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"}]<|im_end|>
<|im_start|>assistant
<think>

</think>
```

</details>

<details>
<summary>补提 4 · 读取与测量 · 完整输入</summary>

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
Propose one useful next check in the assigned family. Every function in a group must belong to that family. Use native function calls. Choose a check that can resolve a specific missing observation using inputs already available. If this family cannot help, return NO_ALTERNATIVE alone. Do not submit an answer.
Assigned family: Read, measure, or compute with ocr, estimate_region_depth, estimate_object_depth, or calculator. Use only existing inputs.
Earlier proposals are unexecuted:
[{"args":{"answer":"B"},"tool":"ReturnAnswer"},{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"}]<|im_end|>
<|im_start|>assistant
<think>

</think>
```

</details>

<details>
<summary>补提 5 · 比较 · 完整输入</summary>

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
Propose one useful next check in the assigned family. Every function in a group must belong to that family. Use native function calls. Choose a check that can resolve a specific missing observation using inputs already available. If this family cannot help, return NO_ALTERNATIVE alone. Do not submit an answer.
Assigned family: Compare available inputs with get_image2images_similarity, get_image2texts_similarity, or get_text2images_similarity. Specify the comparison that matters to the question through the arguments.
Earlier proposals are unexecuted:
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

**解析后的动作格式**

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

文字评审 T=0.1。以下各轴使用第 3 步的历史。information 展示成功调用，history 保留全部调用及错误。step 从 1 开始，group 为组首步号。候选 ID 从 0 开始。

### N · 每个工具或工具组单独评一次

**system**

```text
Score the expected evidence gain of this proposed action for the image question. Read the tool arguments and the successful observations in information. The candidate has not run.
+1: The action can reveal a needed detail or produce an input for a useful next step. Examples include locating an object to crop, reading characters from a sign, or comparing two specified regions by relative depth.
0: The action rechecks a detail without a clear gain. Small changes to an overlapping crop can still be useful if the first crop cut off the target.
-1: The action repeats a resolved check without adding information, examines an unrelated region, or produces an intermediate result that the remaining budget cannot use.
Distinguish tool inputs from observations. A label supplied to visualize_regions is drawn by the caller. A crop returns pixels to the main agent; its image ID and coordinates alone do not tell you what those pixels show.
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.
```

**user**

```json
{
  "question": "Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP\n\nThink step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line:\nAnswer: [single capital letter]\n\nDo not include any text after the answer.",
  "visual_access": "Planner sees original and returned images. Evaluator sees text and image references.",
  "information": [
    {
      "step": 1,
      "group": 1,
      "call": {"tool": "ocr", "args": {"image": "img_0"}},
      "observation": "Extracted text: ",
      "success": true
    },
    {
      "step": 2,
      "group": 2,
      "call": {"tool": "crop", "args": {"bbox_2d": [0.2, 0.2, 0.6, 0.7], "image": "img_0"}},
      "observation": "Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]",
      "success": true
    }
  ],
  "remaining_action_rounds": 18,
  "candidates": [{"candidate_id": "2", "call": {"tool": "ocr", "args": {"image": "img_1"}}}]
}
```

### G · 每个工具或工具组单独评一次

**system**

以下示例评审 OCR。工具契约按实际动作替换，工具组按调用顺序放入各自的契约。

```text
Check whether this action can execute under its MuSE tool contract and whether it exactly repeats an executed call. Apply the first matching rule.
-1: The function or a required field is missing, a value has the wrong type, a bounding box violates the function's coordinate rules, or the action refers to an image ID known to be unavailable. Identify the field.
-1: prior_identical_steps contains an executed match. Cite its step. The same function on a different image, box, query, or argument list is a distinct call.
0: A necessary input cannot be verified from the record. Identify what is uncertain.
+1: The call meets its contract and has no exact match. Judge a crop's coordinates relative to its named source image. Expected gain and contents of unseen pixels are outside this axis.
Tool contract:
[{"description":"Extract text from an image. Returns empty if no text found.","name":"ocr","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"}},"required":["image"],"type":"object"}}]
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.
```

**user**

```json
{
  "question": "Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP\n\nThink step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line:\nAnswer: [single capital letter]\n\nDo not include any text after the answer.",
  "visual_access": "Planner sees original and returned images. Evaluator sees text and image references.",
  "history": [
    {
      "step": 1,
      "group": 1,
      "call": {"tool": "ocr", "args": {"image": "img_0"}},
      "observation": "Extracted text: ",
      "success": true
    },
    {
      "step": 2,
      "group": 2,
      "call": {"tool": "crop", "args": {"bbox_2d": [0.2, 0.2, 0.6, 0.7], "image": "img_0"}},
      "observation": "Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]",
      "success": true
    }
  ],
  "prior_identical_steps": [],
  "candidates": [{"candidate_id": "2", "call": {"tool": "ocr", "args": {"image": "img_1"}}}]
}
```

### S · 每个终答候选单独评一次

**system · 含 HR-Bench 的四组独立示例**

```text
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
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.
```

**user**

```json
{
  "question": "Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP\n\nThink step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line:\nAnswer: [single capital letter]\n\nDo not include any text after the answer.",
  "visual_access": "Planner sees original and returned images. Evaluator sees text and image references.",
  "information": [
    {
      "step": 1,
      "group": 1,
      "call": {"tool": "ocr", "args": {"image": "img_0"}},
      "observation": "Extracted text: ",
      "success": true
    },
    {
      "step": 2,
      "group": 2,
      "call": {"tool": "crop", "args": {"bbox_2d": [0.2, 0.2, 0.6, 0.7], "image": "img_0"}},
      "observation": "Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]",
      "success": true
    }
  ],
  "candidates": [{"candidate_id": "0", "call": {"tool": "ReturnAnswer", "args": {"answer": "B"}}}]
}
```

### N、G、S 输出 schema

```json
{
  "type": "json_schema",
  "json_schema": {
    "name": "action_review",
    "strict": true,
    "schema": {
      "type": "object",
      "additionalProperties": false,
      "required": ["score", "evaluation", "suggestion"],
      "properties": {
        "score": {"type": "integer", "enum": [-1, 0, 1]},
        "evaluation": {"type": "string", "minLength": 1, "maxLength": 140},
        "suggestion": {"type": "string", "minLength": 1, "maxLength": 140}
      }
    }
  }
}
```

每轴独立重试一次，仍失败就记 null。每条评价和建议各为一个英文句子，最多 18 词、140 字符，以句点结尾。

## 6. 决策与恢复

工具取可用 N、G 的算术平均作为 $F_i$。终答取 $F_i=S_i$。所有适用分数都缺失时排序贡献为 0，记录仍为 null。选择 $z_i+2F_i$ 最大的一项，同分保留先提出的候选。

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
{"candidates":[{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"}],"grades":[{"consistency":{"evaluation":"The crop exactly repeats step 2.","score":-1,"suggestion":"Use a different bounding box."},"evidence":{"evaluation":"This crop repeats an earlier view.","score":-1,"suggestion":"Check a different region."}}],"trigger":"all_applicable_negative","validation":["No alternative for this approach","No alternative for this approach","No alternative for this approach","No alternative for this approach"]}<|im_end|>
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

## 7. 执行与预算兜底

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
