# 消融 1 · v3-fixed 固定方向多采样

[首提](#1-首提) · [五次补提](#0-五次补提) · [逐项评审](#3-逐项评审) · [决策与下一轮](#4-决策与下一轮) · [恢复重答](#5-恢复重答)

原生工具与使用原则 → 原图、题目和选项 → 全部已执行历史，最近两次在真实反馈后附执行前评价 → 本次提案要求与输出格式 → 一个候选。

相对 [v3-lanes](../../v3-lanes/README.md)，只有补提方向和相应的入池校验改变。首提和补提 3 可以提工具或独立终答。补提 1、2、4、5 依次限定为定位、局部查看、读取与测量、相似度比较。程序不生成候选。所有候选都由 Planner 提出。

题目、图像、工具反馈、模型回复与分数用于演示。输入由控制器与 Qwen3.5 模板生成。图片以视觉占位符展示，固定工具定义在下方完整展开。四组参考问答取自 HR-Bench 独立图片。

<details>
<summary>展开固定的 11 个工具定义</summary>

```text
<tools>
{"type": "function", "function": {"name": "ocr", "description": "Extract text from an image. Returns empty if no text found.", "parameters": {"type": "object", "properties": {"image": {"type": "string", "description": "Image ID (e.g., 'img_0')"}}, "required": ["image"]}}}
{"type": "function", "function": {"name": "localize_objects", "description": "Localize objects and return their bounding boxes. Use this to get bbox for other region-based tools. Note: Cannot detect text labels or annotation markers (e.g., 'A', 'B', 'point 1') drawn on images.", "parameters": {"type": "object", "properties": {"image": {"type": "string", "description": "Image ID (e.g., 'img_0')"}, "objects": {"type": "array", "items": {"type": "string"}, "description": "A list of object names to localize. e.g. ['dog', 'cat', 'person']."}}, "required": ["image", "objects"]}}}
{"type": "function", "function": {"name": "zoom_in", "description": "Zoom in on a region by cropping and upscaling. Use localize_objects first if bbox is unknown.", "parameters": {"type": "object", "properties": {"image": {"type": "string", "description": "Image ID (e.g., 'img_0')"}, "bbox_2d": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4, "description": "Bounding box [left, top, right, bottom], values between 0 and 1"}, "zoom_factor": {"type": "number", "description": "Zoom factor (must be > 1)", "exclusiveMinimum": 1.0}}, "required": ["image", "bbox_2d", "zoom_factor"]}}}
{"type": "function", "function": {"name": "calculator", "description": "Calculate mathematical expressions. Supports basic arithmetic (+, -, *, /), exponentiation (**), and parentheses.", "parameters": {"type": "object", "properties": {"expression": {"type": "string", "description": "The mathematical expression to calculate"}}, "required": ["expression"]}}}
{"type": "function", "function": {"name": "crop", "description": "Crop a region from an image. Use localize_objects first if bbox is unknown.", "parameters": {"type": "object", "properties": {"image": {"type": "string", "description": "Image ID (e.g., 'img_0')"}, "bbox_2d": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4, "description": "Bounding box as [left, top, right, bottom], values between 0 and 1"}}, "required": ["image", "bbox_2d"]}}}
{"type": "function", "function": {"name": "visualize_regions", "description": "Draw bounding boxes and labels on an image. Each region is defined by normalized coordinates [x1, y1, x2, y2] where values are between 0 and 1. Use localize_objects first if bbox is unknown.", "parameters": {"type": "object", "properties": {"image": {"type": "string", "description": "Image ID (e.g., 'img_0')"}, "regions": {"type": "array", "description": "List of regions to label, each with 'bbox_2d' and optional 'label'", "items": {"type": "object", "properties": {"bbox_2d": {"type": "array", "description": "Normalized bounding box [x1, y1, x2, y2] where values are between 0 and 1", "items": {"type": "number"}, "minItems": 4, "maxItems": 4}, "label": {"type": "string", "description": "Optional label text for the region"}}, "required": ["bbox_2d"]}}, "color": {"type": "string", "description": "Color of the bounding boxes (default: 'yellow')"}, "width": {"type": "integer", "description": "Width of the bounding box lines (default: 4)"}}, "required": ["image", "regions"]}}}
{"type": "function", "function": {"name": "estimate_region_depth", "description": "Estimate depth of a region. Smaller value = closer. Use localize_objects first if bbox is unknown.", "parameters": {"type": "object", "properties": {"image": {"type": "string", "description": "Image ID (e.g., 'img_0')"}, "bbox_2d": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4, "description": "Bounding box [x1, y1, x2, y2] in normalized coordinates (0-1)"}, "mode": {"type": "string", "enum": ["mean", "min", "max"], "description": "Mode to compute depth: mean (average), min (closest), or max (farthest)", "default": "mean"}}, "required": ["image", "bbox_2d"]}}}
{"type": "function", "function": {"name": "estimate_object_depth", "description": "Estimate depth of an object by text description. Smaller value = closer.", "parameters": {"type": "object", "properties": {"image": {"type": "string", "description": "Image ID (e.g., 'img_0')"}, "object": {"type": "string", "description": "A short description of the object to get the depth from"}, "mode": {"type": "string", "enum": ["mean", "min", "max"], "description": "Mode to compute depth: mean (average), min (closest), or max (farthest)", "default": "mean"}}, "required": ["image", "object"]}}}
{"type": "function", "function": {"name": "get_image2images_similarity", "description": "Compute similarity between one image and multiple images (image → images).", "parameters": {"type": "object", "properties": {"image": {"type": "string", "description": "Image ID (e.g., 'img_0')"}, "other_images": {"type": "array", "items": {"type": "string"}, "description": "The other images to compare to the reference image"}}, "required": ["image", "other_images"]}}}
{"type": "function", "function": {"name": "get_image2texts_similarity", "description": "Compute similarity between one image and multiple texts (image → texts).", "parameters": {"type": "object", "properties": {"image": {"type": "string", "description": "Image ID (e.g., 'img_0')"}, "texts": {"type": "array", "items": {"type": "string"}, "description": "A list of texts to compare to the reference image"}}, "required": ["image", "texts"]}}}
{"type": "function", "function": {"name": "get_text2images_similarity", "description": "Compute similarity between one text and multiple images (text → images).", "parameters": {"type": "object", "properties": {"text": {"type": "string", "description": "The reference text"}, "images": {"type": "array", "items": {"type": "string"}, "description": "A list of images to compare to the reference text"}}, "required": ["text", "images"]}}}
</tools>
```

</details>

## 1. 首提

T=0。下面展示第 3 步的完整请求。图一 OCR 返回空文字，随后裁剪生成第二张图。两次已选调用在真实反馈之后各附一次评价。第一条短评产生于 OCR 之前，不能把它当作识字结果。

```text
<|im_start|>system
# Tools

You have access to the following functions:

<tools>
[11 unchanged tool definitions]
</tools>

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
<|vision_start|><|image_pad|><|vision_end|>
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP<|im_end|>
<|im_start|>assistant
I will read the text on the original image.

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
{"consistency":{"evaluation":"The original image is available and OCR has not been tried.","score":1,"suggestion":"Use the original image ID."},"evidence":{"evaluation":"Reading the panel could distinguish the four words.","score":1,"suggestion":"Check whether the text belongs to the panel."}}<|im_end|>
<|im_start|>assistant
I will isolate the panel to inspect its lettering.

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
<|vision_start|><|image_pad|><|vision_end|>
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]<|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The box is valid and has not been used before.","score":1,"suggestion":"Inspect the returned crop."},"evidence":{"evaluation":"A crop could make the panel legible after OCR returned no text.","score":1,"suggestion":"Check whether the full word fits inside the crop."}}<|im_end|>
<|im_start|>user
Action round 3.

## First candidate

Propose one next action for this question.

## Response format

Think step-by-step to analyze the question. Return one candidate: a single tool call or a single answer.

1. Use tools
You may briefly state what you want to check before the first call.
Call exactly one function in one tool block. Wait for its result before calling another tool. Use a registered function name, include all required parameters, and use only available image IDs.

<tool_call>
<function=FUNCTION_NAME>
<parameter=PARAMETER_NAME>
PARAMETER_VALUE
</parameter>
</function>
</tool_call>

Repeat the parameter block for each argument. Do not include a second call, a final answer or any text after the tool block.

2. Give the final answer
When you have enough evidence, do not call a tool. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```text
Answer: B
```

<details>
<summary>第 1 步首提 · 无历史</summary>

```text
<|im_start|>system
# Tools

You have access to the following functions:

<tools>
[11 unchanged tool definitions]
</tools>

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
<|vision_start|><|image_pad|><|vision_end|>
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP<|im_end|>
<|im_start|>user
Action round 1.

## First candidate

Propose one next action for this question.

## Response format

Think step-by-step to analyze the question. Return one candidate: a single tool call or a single answer.

1. Use tools
You may briefly state what you want to check before the first call.
Call exactly one function in one tool block. Wait for its result before calling another tool. Use a registered function name, include all required parameters, and use only available image IDs.

<tool_call>
<function=FUNCTION_NAME>
<parameter=PARAMETER_NAME>
PARAMETER_VALUE
</parameter>
</function>
</tool_call>

Repeat the parameter block for each argument. Do not include a second call, a final answer or any text after the tool block.

2. Give the final answer
When you have enough evidence, do not call a tool. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```text
I will read the text on the original image.

<tool_call>
<function=ocr>
<parameter=image>
img_0
</parameter>
</function>
</tool_call>
```

</details>

## 2. 五次补提

每次 T=1，执行历史保持不变。本轮已入池的任一函数覆盖某个工具类别时，跳过该类的补提，不占用模型请求，也不把该名额转给其他类别。历史调用不触发跳过。受限提案中出现答案或任一越类函数时，丢弃整项并保留错误。自由补提可以省略，不强制提出答案。后续方向的随机种子按原槽位派生。

最多共六次采样，凑齐四项不同合法候选立即停。每轮仅标明当前步号，不再按前八步设置取证偏好。每个工具候选只能调用一次函数，执行后计一步。每个输入末尾都列出当时已提出的未执行动作。NO_ALTERNATIVE 只跳过当前方向。

<details>
<summary>补提 1 · 定位 → 放弃</summary>

```text
<|im_start|>system
# Tools

You have access to the following functions:

<tools>
[11 unchanged tool definitions]
</tools>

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
<|vision_start|><|image_pad|><|vision_end|>
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP<|im_end|>
<|im_start|>assistant
I will read the text on the original image.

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
{"consistency":{"evaluation":"The original image is available and OCR has not been tried.","score":1,"suggestion":"Use the original image ID."},"evidence":{"evaluation":"Reading the panel could distinguish the four words.","score":1,"suggestion":"Check whether the text belongs to the panel."}}<|im_end|>
<|im_start|>assistant
I will isolate the panel to inspect its lettering.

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
<|vision_start|><|image_pad|><|vision_end|>
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]<|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The box is valid and has not been used before.","score":1,"suggestion":"Inspect the returned crop."},"evidence":{"evaluation":"A crop could make the panel legible after OCR returned no text.","score":1,"suggestion":"Check whether the full word fits inside the crop."}}<|im_end|>
<|im_start|>user
Action round 3.

## Alternative candidate

Propose one useful next check in the assigned tool family.

Choose a check that can resolve a specific missing observation using inputs already available.

Use exactly one function from the assigned family.

Earlier proposals are unexecuted. Do not assume their results.

If this family cannot provide useful additional evidence, return NO_ALTERNATIVE alone.

Do not submit an answer.

Assigned family: Object localization.

Use localize_objects to locate or re-identify the target.

After an empty detection, try a different visible description only if it can still identify the requested target.

Unexecuted candidates for this turn:
[{"args":{"answer":"B"},"tool":"ReturnAnswer"}]

## Response format

Think step-by-step to analyze the question. Return one candidate: a single tool call.

1. Use tools
You may briefly state what you want to check before the first call.
Call exactly one function in one tool block. Wait for its result before calling another tool. Use a registered function name, include all required parameters, and use only available image IDs.

<tool_call>
<function=FUNCTION_NAME>
<parameter=PARAMETER_NAME>
PARAMETER_VALUE
</parameter>
</function>
</tool_call>

Repeat the parameter block for each argument. Do not include a second call, a final answer or any text after the tool block.

2. Decline this approach
If this approach adds no useful alternative, output only:
NO_ALTERNATIVE<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```text
NO_ALTERNATIVE
```

</details>

<details>
<summary>补提 2 · 局部查看 → 扩大裁剪</summary>

```text
<|im_start|>system
# Tools

You have access to the following functions:

<tools>
[11 unchanged tool definitions]
</tools>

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
<|vision_start|><|image_pad|><|vision_end|>
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP<|im_end|>
<|im_start|>assistant
I will read the text on the original image.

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
{"consistency":{"evaluation":"The original image is available and OCR has not been tried.","score":1,"suggestion":"Use the original image ID."},"evidence":{"evaluation":"Reading the panel could distinguish the four words.","score":1,"suggestion":"Check whether the text belongs to the panel."}}<|im_end|>
<|im_start|>assistant
I will isolate the panel to inspect its lettering.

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
<|vision_start|><|image_pad|><|vision_end|>
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]<|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The box is valid and has not been used before.","score":1,"suggestion":"Inspect the returned crop."},"evidence":{"evaluation":"A crop could make the panel legible after OCR returned no text.","score":1,"suggestion":"Check whether the full word fits inside the crop."}}<|im_end|>
<|im_start|>user
Action round 3.

## Alternative candidate

Propose one useful next check in the assigned tool family.

Choose a check that can resolve a specific missing observation using inputs already available.

Use exactly one function from the assigned family.

Earlier proposals are unexecuted. Do not assume their results.

If this family cannot provide useful additional evidence, return NO_ALTERNATIVE alone.

Do not submit an answer.

Assigned family: Regional inspection.

Use crop, zoom_in, or visualize_regions to inspect a relevant region or its surrounding context.

A new drawing alone does not reveal additional visual detail.

Unexecuted candidates for this turn:
[{"args":{"answer":"B"},"tool":"ReturnAnswer"}]

## Response format

Think step-by-step to analyze the question. Return one candidate: a single tool call.

1. Use tools
You may briefly state what you want to check before the first call.
Call exactly one function in one tool block. Wait for its result before calling another tool. Use a registered function name, include all required parameters, and use only available image IDs.

<tool_call>
<function=FUNCTION_NAME>
<parameter=PARAMETER_NAME>
PARAMETER_VALUE
</parameter>
</function>
</tool_call>

Repeat the parameter block for each argument. Do not include a second call, a final answer or any text after the tool block.

2. Decline this approach
If this approach adds no useful alternative, output only:
NO_ALTERNATIVE<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```text
I will check the edges of the panel in a wider view.

<tool_call>
<function=crop>
<parameter=bbox_2d>
[0.15, 0.15, 0.65, 0.75]
</parameter>
<parameter=image>
img_0
</parameter>
</function>
</tool_call>
```

</details>

<details>
<summary>补提 3 · 自由补充 → 放弃</summary>

```text
<|im_start|>system
# Tools

You have access to the following functions:

<tools>
[11 unchanged tool definitions]
</tools>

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
<|vision_start|><|image_pad|><|vision_end|>
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP<|im_end|>
<|im_start|>assistant
I will read the text on the original image.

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
{"consistency":{"evaluation":"The original image is available and OCR has not been tried.","score":1,"suggestion":"Use the original image ID."},"evidence":{"evaluation":"Reading the panel could distinguish the four words.","score":1,"suggestion":"Check whether the text belongs to the panel."}}<|im_end|>
<|im_start|>assistant
I will isolate the panel to inspect its lettering.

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
<|vision_start|><|image_pad|><|vision_end|>
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]<|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The box is valid and has not been used before.","score":1,"suggestion":"Inspect the returned crop."},"evidence":{"evaluation":"A crop could make the panel legible after OCR returned no text.","score":1,"suggestion":"Check whether the full word fits inside the crop."}}<|im_end|>
<|im_start|>user
Action round 3.

## Alternative candidate

Propose one distinct next action.

Use one native tool call to check a useful unresolved detail, or submit an answer if the available evidence is sufficient.

Earlier proposals are unexecuted. Do not assume their results.

Return NO_ALTERNATIVE alone if there is no useful alternative.

Unexecuted candidates for this turn:
[{"args":{"answer":"B"},"tool":"ReturnAnswer"},{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"}]

## Response format

Think step-by-step to analyze the question. Return one candidate: a single tool call or a single answer.

1. Use tools
You may briefly state what you want to check before the first call.
Call exactly one function in one tool block. Wait for its result before calling another tool. Use a registered function name, include all required parameters, and use only available image IDs.

<tool_call>
<function=FUNCTION_NAME>
<parameter=PARAMETER_NAME>
PARAMETER_VALUE
</parameter>
</function>
</tool_call>

Repeat the parameter block for each argument. Do not include a second call, a final answer or any text after the tool block.

2. Give the final answer
When you have enough evidence, do not call a tool. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.

3. Decline this approach
If this approach adds no useful alternative, output only:
NO_ALTERNATIVE<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```text
NO_ALTERNATIVE
```

</details>

<details>
<summary>补提 4 · 读取与测量 → 对局部图做 OCR</summary>

```text
<|im_start|>system
# Tools

You have access to the following functions:

<tools>
[11 unchanged tool definitions]
</tools>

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
<|vision_start|><|image_pad|><|vision_end|>
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP<|im_end|>
<|im_start|>assistant
I will read the text on the original image.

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
{"consistency":{"evaluation":"The original image is available and OCR has not been tried.","score":1,"suggestion":"Use the original image ID."},"evidence":{"evaluation":"Reading the panel could distinguish the four words.","score":1,"suggestion":"Check whether the text belongs to the panel."}}<|im_end|>
<|im_start|>assistant
I will isolate the panel to inspect its lettering.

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
<|vision_start|><|image_pad|><|vision_end|>
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]<|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The box is valid and has not been used before.","score":1,"suggestion":"Inspect the returned crop."},"evidence":{"evaluation":"A crop could make the panel legible after OCR returned no text.","score":1,"suggestion":"Check whether the full word fits inside the crop."}}<|im_end|>
<|im_start|>user
Action round 3.

## Alternative candidate

Propose one useful next check in the assigned tool family.

Choose a check that can resolve a specific missing observation using inputs already available.

Use exactly one function from the assigned family.

Earlier proposals are unexecuted. Do not assume their results.

If this family cannot provide useful additional evidence, return NO_ALTERNATIVE alone.

Do not submit an answer.

Assigned family: Reading, measurement, and computation.

Use ocr, estimate_region_depth, estimate_object_depth, or calculator.

Choose an operation that can provide a useful observation or intermediate result using existing inputs.

Unexecuted candidates for this turn:
[{"args":{"answer":"B"},"tool":"ReturnAnswer"},{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"}]

## Response format

Think step-by-step to analyze the question. Return one candidate: a single tool call.

1. Use tools
You may briefly state what you want to check before the first call.
Call exactly one function in one tool block. Wait for its result before calling another tool. Use a registered function name, include all required parameters, and use only available image IDs.

<tool_call>
<function=FUNCTION_NAME>
<parameter=PARAMETER_NAME>
PARAMETER_VALUE
</parameter>
</function>
</tool_call>

Repeat the parameter block for each argument. Do not include a second call, a final answer or any text after the tool block.

2. Decline this approach
If this approach adds no useful alternative, output only:
NO_ALTERNATIVE<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```text
I will read the cropped panel.

<tool_call>
<function=ocr>
<parameter=image>
img_1
</parameter>
</function>
</tool_call>
```

</details>

<details>
<summary>补提 5 · 相似度比较 → 放弃</summary>

```text
<|im_start|>system
# Tools

You have access to the following functions:

<tools>
[11 unchanged tool definitions]
</tools>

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
<|vision_start|><|image_pad|><|vision_end|>
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP<|im_end|>
<|im_start|>assistant
I will read the text on the original image.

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
{"consistency":{"evaluation":"The original image is available and OCR has not been tried.","score":1,"suggestion":"Use the original image ID."},"evidence":{"evaluation":"Reading the panel could distinguish the four words.","score":1,"suggestion":"Check whether the text belongs to the panel."}}<|im_end|>
<|im_start|>assistant
I will isolate the panel to inspect its lettering.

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
<|vision_start|><|image_pad|><|vision_end|>
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]<|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The box is valid and has not been used before.","score":1,"suggestion":"Inspect the returned crop."},"evidence":{"evaluation":"A crop could make the panel legible after OCR returned no text.","score":1,"suggestion":"Check whether the full word fits inside the crop."}}<|im_end|>
<|im_start|>user
Action round 3.

## Alternative candidate

Propose one useful next check in the assigned tool family.

Choose a check that can resolve a specific missing observation using inputs already available.

Use exactly one function from the assigned family.

Earlier proposals are unexecuted. Do not assume their results.

If this family cannot provide useful additional evidence, return NO_ALTERNATIVE alone.

Do not submit an answer.

Assigned family: Visual and textual comparison.

Use get_image2images_similarity, get_image2texts_similarity, or get_text2images_similarity.

Specify a comparison relevant to the question through the arguments.

Unexecuted candidates for this turn:
[{"args":{"answer":"B"},"tool":"ReturnAnswer"},{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"},{"args":{"image":"img_1"},"tool":"ocr"}]

## Response format

Think step-by-step to analyze the question. Return one candidate: a single tool call.

1. Use tools
You may briefly state what you want to check before the first call.
Call exactly one function in one tool block. Wait for its result before calling another tool. Use a registered function name, include all required parameters, and use only available image IDs.

<tool_call>
<function=FUNCTION_NAME>
<parameter=PARAMETER_NAME>
PARAMETER_VALUE
</parameter>
</function>
</tool_call>

Repeat the parameter block for each argument. Do not include a second call, a final answer or any text after the tool block.

2. Decline this approach
If this approach adds no useful alternative, output only:
NO_ALTERNATIVE<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```text
NO_ALTERNATIVE
```

</details>

## 3. 逐项评审

实际入池三项。#0 提交 B，#1 扩大原图裁剪，#2 在局部图识字。两项工具各由 N、G 单独评一次，答案只由 S 评一次，共五个请求。每个请求只包含一个候选。每个候选最多调用一个函数。

N、S 读取全部成功调用的参数、文字和实际返回图片。原图在前，成功返回的图片在后，附件从 1 编号。本例附件 1 为 img_0，附件 2 为第 2 步返回的 img_1。原题图片与主 Agent 输入一致。第一次 OCR 成功执行但没有识别出文字，保留该空结果。

G 读取全部已执行调用、成功或失败状态、错误、警告及可用图片编号。G 接收原图，不接收 OCR 文字、计算值、返回图片或其他工具结果。step 是实际工具步号，group 记录所属动作的编号。

三轴均不接收 Planner 说明、旧评语、其他候选或未来返回。

### N → #2 局部 OCR 能否补字母证据

```text
<|im_start|>system
Score the expected evidence gain of this proposed action for the image question. Read the tool arguments and the successful observations in information. The candidate has not run.
+1: The action can reveal a needed detail or produce an input for a useful next step. Examples include locating an object to crop, reading characters from a sign, or comparing two specified regions by relative depth.
0: The action rechecks a detail without a clear gain. Small changes to an overlapping crop can still be useful if the first crop cut off the target.
-1: The action repeats a resolved check without adding information, examines an unrelated region, or produces an intermediate result that the remaining budget cannot use.
Distinguish tool inputs from observations. A label supplied to visualize_regions is drawn by the caller. A crop returns pixels to the main agent; its image ID and coordinates alone do not tell you what those pixels show.
The first original_image_count attachments are the original question images, in order from img_0. Attachment positions start at 1. Image IDs start at 0.
The information array contains successful calls and their actual feedback in execution order. Tool images follow the originals. Attachment positions in information count from 1 across the entire request. Inspect the original and returned images with the source calls and text. An empty detection does not establish absence. A caller-supplied label or box is not independent visual evidence.
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.<|im_end|>
<|im_start|>user
<|vision_start|><|image_pad|><|vision_end|><|vision_start|><|image_pad|><|vision_end|>
{"candidates":[{"call":{"args":{"image":"img_1"},"tool":"ocr"},"candidate_id":"2"}],"information":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"observation":"Extracted text: ","step":1,"success":true},{"attachments":[2],"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"observation":"Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]","step":2,"success":true}],"original_image_count":1,"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP","remaining_action_rounds":18}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```json
{
  "score": 1,
  "evaluation": "OCR on the crop may reveal letters that the original scan missed.",
  "suggestion": "Compare the extracted word with the four options."
}
```

### G → #2 局部图是否存在，调用是否完全重复

```text
<|im_start|>system
Check whether this action can execute under its MuSE tool contract and whether it exactly repeats an executed call. Apply the first matching rule.
-1: The function or a required field is missing, a value has the wrong type, a bounding box violates the function's coordinate rules, or the action refers to an image ID known to be unavailable. Identify the field.
-1: prior_identical_steps contains an executed match. Cite its step. The same function on a different image, box, query, or argument list is a distinct call.
0: A necessary input cannot be verified from the record. Identify what is uncertain.
+1: The call meets its contract and has no exact match. Judge a crop's coordinates relative to its named source image. Expected gain and contents of unseen pixels are outside this axis.
The first original_image_count attachments are the original question images, in order from img_0. Attachment positions start at 1. Image IDs start at 0.
History contains every executed call, its execution status and any system diagnostics. Check image references against available_image_ids. Use system_feedback for additional execution errors or warnings. Use the originals only for input references and argument constraints. Tool result text and returned pixels are withheld. Their absence is not an execution failure.
Tool contract:
[{"description":"Extract text from an image. Returns empty if no text found.","name":"ocr","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"}},"required":["image"],"type":"object"}}]
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.<|im_end|>
<|im_start|>user
<|vision_start|><|image_pad|><|vision_end|>
{"available_image_ids":["img_0","img_1"],"candidates":[{"call":{"args":{"image":"img_1"},"tool":"ocr"},"candidate_id":"2"}],"history":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"step":1,"success":true},{"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"step":2,"success":true}],"original_image_count":1,"prior_identical_steps":[],"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP","system_feedback":[]}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```json
{
  "score": 1,
  "evaluation": "The crop exists and the earlier OCR call used a different image.",
  "suggestion": "Use img_1 as the OCR input."
}
```

### N → #1 扩大裁剪是否有增益

```text
<|im_start|>system
Score the expected evidence gain of this proposed action for the image question. Read the tool arguments and the successful observations in information. The candidate has not run.
+1: The action can reveal a needed detail or produce an input for a useful next step. Examples include locating an object to crop, reading characters from a sign, or comparing two specified regions by relative depth.
0: The action rechecks a detail without a clear gain. Small changes to an overlapping crop can still be useful if the first crop cut off the target.
-1: The action repeats a resolved check without adding information, examines an unrelated region, or produces an intermediate result that the remaining budget cannot use.
Distinguish tool inputs from observations. A label supplied to visualize_regions is drawn by the caller. A crop returns pixels to the main agent; its image ID and coordinates alone do not tell you what those pixels show.
The first original_image_count attachments are the original question images, in order from img_0. Attachment positions start at 1. Image IDs start at 0.
The information array contains successful calls and their actual feedback in execution order. Tool images follow the originals. Attachment positions in information count from 1 across the entire request. Inspect the original and returned images with the source calls and text. An empty detection does not establish absence. A caller-supplied label or box is not independent visual evidence.
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.<|im_end|>
<|im_start|>user
<|vision_start|><|image_pad|><|vision_end|><|vision_start|><|image_pad|><|vision_end|>
{"candidates":[{"call":{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"},"candidate_id":"1"}],"information":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"observation":"Extracted text: ","step":1,"success":true},{"attachments":[2],"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"observation":"Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]","step":2,"success":true}],"original_image_count":1,"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP","remaining_action_rounds":18}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```json
{
  "score": 0,
  "evaluation": "The wider view adds context, but the visible letters appear to fit inside the current crop.",
  "suggestion": "Inspect the edges of the existing crop first."
}
```

### G → #1 扩大裁剪的参数与重复检查

```text
<|im_start|>system
Check whether this action can execute under its MuSE tool contract and whether it exactly repeats an executed call. Apply the first matching rule.
-1: The function or a required field is missing, a value has the wrong type, a bounding box violates the function's coordinate rules, or the action refers to an image ID known to be unavailable. Identify the field.
-1: prior_identical_steps contains an executed match. Cite its step. The same function on a different image, box, query, or argument list is a distinct call.
0: A necessary input cannot be verified from the record. Identify what is uncertain.
+1: The call meets its contract and has no exact match. Judge a crop's coordinates relative to its named source image. Expected gain and contents of unseen pixels are outside this axis.
The first original_image_count attachments are the original question images, in order from img_0. Attachment positions start at 1. Image IDs start at 0.
History contains every executed call, its execution status and any system diagnostics. Check image references against available_image_ids. Use system_feedback for additional execution errors or warnings. Use the originals only for input references and argument constraints. Tool result text and returned pixels are withheld. Their absence is not an execution failure.
Tool contract:
[{"description":"Crop a region from an image. Use localize_objects first if bbox is unknown.","name":"crop","parameters":{"properties":{"bbox_2d":{"description":"Bounding box as [left, top, right, bottom], values between 0 and 1","items":{"type":"number"},"maxItems":4,"minItems":4,"type":"array"},"image":{"description":"Image ID (e.g., 'img_0')","type":"string"}},"required":["image","bbox_2d"],"type":"object"}}]
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.<|im_end|>
<|im_start|>user
<|vision_start|><|image_pad|><|vision_end|>
{"available_image_ids":["img_0","img_1"],"candidates":[{"call":{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"},"candidate_id":"1"}],"history":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"step":1,"success":true},{"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"step":2,"success":true}],"original_image_count":1,"prior_identical_steps":[],"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP","system_feedback":[]}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```json
{
  "score": 1,
  "evaluation": "The coordinates are valid and differ from the previous crop.",
  "suggestion": "Use the original image as the source."
}
```

### S → #0 当前证据能否支持 B

```text
<|im_start|>system
Judge whether the available observations are sufficient to return the submitted answer to this question.
+1: The available observations support the submitted answer.
0: Sufficiency remains uncertain after inspecting the supplied images and observations.
-1: The submitted answer lacks necessary support or conflicts with the observations.
The first original_image_count attachments are the original question images, in order from img_0. Attachment positions start at 1. Image IDs start at 0.
The information array contains successful calls and their actual feedback in execution order. Tool images follow the originals. Attachment positions in information count from 1 across the entire request. Inspect the original and returned images with the source calls and text. An empty detection does not establish absence. A caller-supplied label or box is not independent visual evidence.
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
<|vision_start|><|image_pad|><|vision_end|><|vision_start|><|image_pad|><|vision_end|>
{"candidates":[{"call":{"args":{"answer":"B"},"tool":"ReturnAnswer"},"candidate_id":"0"}],"information":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"observation":"Extracted text: ","step":1,"success":true},{"attachments":[2],"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"observation":"Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]","step":2,"success":true}],"original_image_count":1,"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP"}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```json
{
  "score": 0,
  "evaluation": "The crop shows only part of the lettering, so EXIT remains uncertain.",
  "suggestion": "Verify the complete word on the panel."
}
```

### 共用输出约束

T=0.1，每轴请求一次，失败记 null。评价、建议各用一句英文，最多 18 个词、140 个字符。下列约束通过接口传入，不拼入提示词。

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

## 4. 决策与下一轮

基础分 z 是同一图文前缀下规范动作后缀的平均 token 对数概率。候选说明与补提指令均不计入动作后缀。单候选令 z=0，仍评适用的轴。

- #2 局部 OCR 的 N=1、G=1，示例得分为 −0.24 + 1 + 1 = **1.76**。
- #1 扩大裁剪的 N=0、G=1，示例得分为 −0.32 + 0 + 1 = **0.68**。
- #0 提交 B 的 S=0，示例得分为 −0.12 + 2×0 = **−0.12**。

普通选择取 z + 2F 最大项，同分取先入池者。工具的 F 取有效轴平均，答案取 S。所有适用评分缺失时排序贡献为零。只执行 #2。保留已选工具前的原始说明和真实反馈，下一轮只临时附最近两次的评价。未选候选、方向提示、恢复包均不进入历史。

<details>
<summary>第 4 步完整请求 · 假设 OCR 返回 EXIT，第一步的短评已移出</summary>

```text
<|im_start|>system
# Tools

You have access to the following functions:

<tools>
[11 unchanged tool definitions]
</tools>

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
<|vision_start|><|image_pad|><|vision_end|>
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP<|im_end|>
<|im_start|>assistant
I will read the text on the original image.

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
<|im_start|>assistant
I will isolate the panel to inspect its lettering.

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
<|vision_start|><|image_pad|><|vision_end|>
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]<|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The box is valid and has not been used before.","score":1,"suggestion":"Inspect the returned crop."},"evidence":{"evaluation":"A crop could make the panel legible after OCR returned no text.","score":1,"suggestion":"Check whether the full word fits inside the crop."}}<|im_end|>
<|im_start|>assistant
I will read the cropped panel.

<tool_call>
<function=ocr>
<parameter=image>
img_1
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Extracted text: EXIT
</tool_response><|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The crop exists and the earlier OCR call used a different image.","score":1,"suggestion":"Use img_1 as the OCR input."},"evidence":{"evaluation":"OCR on the crop may reveal letters that the original scan missed.","score":1,"suggestion":"Compare the extracted word with the four options."}}<|im_end|>
<|im_start|>user
Action round 4.

## First candidate

Propose one next action for this question.

## Response format

Think step-by-step to analyze the question. Return one candidate: a single tool call or a single answer.

1. Use tools
You may briefly state what you want to check before the first call.
Call exactly one function in one tool block. Wait for its result before calling another tool. Use a registered function name, include all required parameters, and use only available image IDs.

<tool_call>
<function=FUNCTION_NAME>
<parameter=PARAMETER_NAME>
PARAMETER_VALUE
</parameter>
</function>
</tool_call>

Repeat the parameter block for each argument. Do not include a second call, a final answer or any text after the tool block.

2. Give the final answer
When you have enough evidence, do not call a tool. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```text
Answer: B
```

</details>

## 5. 恢复重答

以下两个独立分支沿用第 3 步执行前的真实历史。空池或所有候选的所有适用轴均有效且为 −1 时，T=0.5 重提一次。若全是答案，所有 S 均为 −1 时同样触发。缺失评分不等于 −1。

恢复请求中的 candidates 与 grades 按位置配对，validation 保存解析失败、重复和放弃记录。只接受一次原生工具调用或一个答案，不接受放弃。合法 R 直接执行或提交，不重评，不与原候选比较。已选的重复调用照常执行，缺参由工具返回错误。无法解析的 R 占一轮并反馈。恢复动作占最近两次中的一个位置，没有新增短评。预算耗尽仍单独走 fresh no-tool。

### 全负池

假设首提只得到一个完全重复的裁剪。本轮局部查看方向已覆盖，跳过补提 2，其余方向放弃。N、G 都给 −1。以下两次评审和恢复请求依次展示。

<details>
<summary>全负分支 · evidence</summary>

```text
<|im_start|>system
Score the expected evidence gain of this proposed action for the image question. Read the tool arguments and the successful observations in information. The candidate has not run.
+1: The action can reveal a needed detail or produce an input for a useful next step. Examples include locating an object to crop, reading characters from a sign, or comparing two specified regions by relative depth.
0: The action rechecks a detail without a clear gain. Small changes to an overlapping crop can still be useful if the first crop cut off the target.
-1: The action repeats a resolved check without adding information, examines an unrelated region, or produces an intermediate result that the remaining budget cannot use.
Distinguish tool inputs from observations. A label supplied to visualize_regions is drawn by the caller. A crop returns pixels to the main agent; its image ID and coordinates alone do not tell you what those pixels show.
The first original_image_count attachments are the original question images, in order from img_0. Attachment positions start at 1. Image IDs start at 0.
The information array contains successful calls and their actual feedback in execution order. Tool images follow the originals. Attachment positions in information count from 1 across the entire request. Inspect the original and returned images with the source calls and text. An empty detection does not establish absence. A caller-supplied label or box is not independent visual evidence.
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.<|im_end|>
<|im_start|>user
<|vision_start|><|image_pad|><|vision_end|><|vision_start|><|image_pad|><|vision_end|>
{"candidates":[{"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"candidate_id":"0"}],"information":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"observation":"Extracted text: ","step":1,"success":true},{"attachments":[2],"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"observation":"Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]","step":2,"success":true}],"original_image_count":1,"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP","remaining_action_rounds":18}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```json
{
  "score": -1,
  "evaluation": "Repeating the identical crop would return the same pixels.",
  "suggestion": "Read the existing crop instead."
}
```

</details>

<details>
<summary>全负分支 · consistency</summary>

```text
<|im_start|>system
Check whether this action can execute under its MuSE tool contract and whether it exactly repeats an executed call. Apply the first matching rule.
-1: The function or a required field is missing, a value has the wrong type, a bounding box violates the function's coordinate rules, or the action refers to an image ID known to be unavailable. Identify the field.
-1: prior_identical_steps contains an executed match. Cite its step. The same function on a different image, box, query, or argument list is a distinct call.
0: A necessary input cannot be verified from the record. Identify what is uncertain.
+1: The call meets its contract and has no exact match. Judge a crop's coordinates relative to its named source image. Expected gain and contents of unseen pixels are outside this axis.
The first original_image_count attachments are the original question images, in order from img_0. Attachment positions start at 1. Image IDs start at 0.
History contains every executed call, its execution status and any system diagnostics. Check image references against available_image_ids. Use system_feedback for additional execution errors or warnings. Use the originals only for input references and argument constraints. Tool result text and returned pixels are withheld. Their absence is not an execution failure.
Tool contract:
[{"description":"Crop a region from an image. Use localize_objects first if bbox is unknown.","name":"crop","parameters":{"properties":{"bbox_2d":{"description":"Bounding box as [left, top, right, bottom], values between 0 and 1","items":{"type":"number"},"maxItems":4,"minItems":4,"type":"array"},"image":{"description":"Image ID (e.g., 'img_0')","type":"string"}},"required":["image","bbox_2d"],"type":"object"}}]
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.<|im_end|>
<|im_start|>user
<|vision_start|><|image_pad|><|vision_end|>
{"available_image_ids":["img_0","img_1"],"candidates":[{"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"candidate_id":"0"}],"history":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"step":1,"success":true},{"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"step":2,"success":true}],"original_image_count":1,"prior_identical_steps":[2],"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP","system_feedback":[]}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```json
{
  "score": -1,
  "evaluation": "The source and box exactly match step 2.",
  "suggestion": "Use the image already returned at step 2."
}
```

</details>

```text
<|im_start|>system
# Tools

You have access to the following functions:

<tools>
[11 unchanged tool definitions]
</tools>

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
<|vision_start|><|image_pad|><|vision_end|>
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP<|im_end|>
<|im_start|>assistant
I will read the text on the original image.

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
{"consistency":{"evaluation":"The original image is available and OCR has not been tried.","score":1,"suggestion":"Use the original image ID."},"evidence":{"evaluation":"Reading the panel could distinguish the four words.","score":1,"suggestion":"Check whether the text belongs to the panel."}}<|im_end|>
<|im_start|>assistant
I will isolate the panel to inspect its lettering.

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
<|vision_start|><|image_pad|><|vision_end|>
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]<|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The box is valid and has not been used before.","score":1,"suggestion":"Inspect the returned crop."},"evidence":{"evaluation":"A crop could make the panel legible after OCR returned no text.","score":1,"suggestion":"Check whether the full word fits inside the crop."}}<|im_end|>
<|im_start|>user
Action round 3.

## Revise the next action

The previous proposals were not executed. Review the validation errors and the evaluations and suggestions below. They may be mistaken. Each grade refers to the proposal at the same position. Use only the question, images and actual tool results as evidence.

{"candidates":[{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"}],"grades":[{"consistency":{"evaluation":"The source and box exactly match step 2.","score":-1,"suggestion":"Use the image already returned at step 2."},"evidence":{"evaluation":"Repeating the identical crop would return the same pixels.","score":-1,"suggestion":"Read the existing crop instead."}}],"trigger":"all_applicable_negative","validation":["No alternative for this approach","No alternative for this approach","No alternative for this approach","No alternative for this approach"]}

Give one valid next action. Address the reported issue if it applies. Do not return a list or NO_ALTERNATIVE.

## Response format

Think step-by-step to analyze the question. Return one candidate: a single tool call or a single answer.

1. Use tools
You may briefly state what you want to check before the first call.
Call exactly one function in one tool block. Wait for its result before calling another tool. Use a registered function name, include all required parameters, and use only available image IDs.

<tool_call>
<function=FUNCTION_NAME>
<parameter=PARAMETER_NAME>
PARAMETER_VALUE
</parameter>
</function>
</tool_call>

Repeat the parameter block for each argument. Do not include a second call, a final answer or any text after the tool block.

2. Give the final answer
When you have enough evidence, do not call a tool. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```text
I will read the cropped panel.

<tool_call>
<function=ocr>
<parameter=image>
img_1
</parameter>
</function>
</tool_call>
```

### 空池

假设六次均没有得到合法动作，传给 Planner 的候选和评价数组为空，只保留实际失败信息。

```text
<|im_start|>system
# Tools

You have access to the following functions:

<tools>
[11 unchanged tool definitions]
</tools>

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
<|vision_start|><|image_pad|><|vision_end|>
Available images: img_0

Which word is printed on the panel?

(A) OPEN
(B) EXIT
(C) HELP
(D) STOP<|im_end|>
<|im_start|>assistant
I will read the text on the original image.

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
{"consistency":{"evaluation":"The original image is available and OCR has not been tried.","score":1,"suggestion":"Use the original image ID."},"evidence":{"evaluation":"Reading the panel could distinguish the four words.","score":1,"suggestion":"Check whether the text belongs to the panel."}}<|im_end|>
<|im_start|>assistant
I will isolate the panel to inspect its lettering.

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
<|vision_start|><|image_pad|><|vision_end|>
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]<|im_end|>
<|im_start|>user
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The box is valid and has not been used before.","score":1,"suggestion":"Inspect the returned crop."},"evidence":{"evaluation":"A crop could make the panel legible after OCR returned no text.","score":1,"suggestion":"Check whether the full word fits inside the crop."}}<|im_end|>
<|im_start|>user
Action round 3.

## Revise the next action

The previous proposals were not executed. Review the validation errors and the evaluations and suggestions below. They may be mistaken. Each grade refers to the proposal at the same position. Use only the question, images and actual tool results as evidence.

{"candidates":[],"grades":[],"trigger":"no_legal_candidates","validation":["Expected one standalone Answer: option","Expected one standalone Answer: option","Expected one standalone Answer: option","Expected one standalone Answer: option","Expected one standalone Answer: option","Expected one standalone Answer: option"]}

Give one valid next action. Address the reported issue if it applies. Do not return a list or NO_ALTERNATIVE.

## Response format

Think step-by-step to analyze the question. Return one candidate: a single tool call or a single answer.

1. Use tools
You may briefly state what you want to check before the first call.
Call exactly one function in one tool block. Wait for its result before calling another tool. Use a registered function name, include all required parameters, and use only available image IDs.

<tool_call>
<function=FUNCTION_NAME>
<parameter=PARAMETER_NAME>
PARAMETER_VALUE
</parameter>
</function>
</tool_call>

Repeat the parameter block for each argument. Do not include a second call, a final answer or any text after the tool block.

2. Give the final answer
When you have enough evidence, do not call a tool. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```text
I will read the cropped panel.

<tool_call>
<function=ocr>
<parameter=image>
img_1
</parameter>
</function>
</tool_call>
```
