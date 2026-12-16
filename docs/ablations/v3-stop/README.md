# 消融 4 · v3-stop 终答复核

[首提](#1-首提) · [五次补提](#2-五次补提) · [逐项评审](#3-逐项评审) · [决策与下一轮](#4-决策与下一轮) · [恢复重答](#5-恢复重答) · [纯答案池](#6-纯答案池) · [强制补查](#7-强制补查)

与 [v3-lanes](../../v3-lanes/README.md) 独立对照。混合池逐项检查每个答案的证据缺口，纯答案池只检查基础分最高的答案。每题最多一次额外工具提案。

原生工具与使用原则 → 原图、题目和选项 → 全部已执行历史，最近两次在真实反馈后附执行前评价 → 本次提案要求与输出格式 → 一个候选。

以下是输出要求后置的版本。题目、图像、工具反馈、模型回复与分数用于演示。输入由控制器与 Qwen3.5 模板生成。图片以视觉占位符展示，固定工具定义在下方完整展开。本方案移除 S 的全部参考问答。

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
I will read the cropped panel.

<tool_call>
<function=ocr>
<parameter=image>
img_1
</parameter>
</function>
</tool_call>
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

每次 T=1，执行历史保持不变。最多共六次采样，凑齐四项不同合法候选立即停。每轮仅标明当前步号，不再按前八步设置取证偏好。每个工具候选只能调用一次函数，执行后计一步。每个输入末尾都列出当时已提出的未执行动作。NO_ALTERNATIVE 只跳过当前方向。

<details>
<summary>补提 1 · 纠正目标或补观察 → 放弃</summary>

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

Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative.

Find an executable check that could correct a mistaken target or reveal a missing observation.

Unexecuted candidates for this turn:
[{"args":{"image":"img_1"},"tool":"ocr"}]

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
<summary>补提 2 · 换区域、测量或读取方式 → 扩大裁剪</summary>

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

Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative.

Try a different source region, measurement, or reading operation that would resolve a different uncertainty.

Unexecuted candidates for this turn:
[{"args":{"image":"img_1"},"tool":"ocr"}]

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
<summary>补提 3 · 检查能否终答 → B</summary>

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

Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative.

Consider whether the original or returned image already supports a final answer. Submit only a defensible option; otherwise seek another observation.

Unexecuted candidates for this turn:
[{"args":{"image":"img_1"},"tool":"ocr"},{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"}]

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
Answer: B
```

</details>

<details>
<summary>补提 4 · 独立核验 → 放弃</summary>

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

Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative.

Try an independent way to check the most consequential visual claim.

Unexecuted candidates for this turn:
[{"args":{"image":"img_1"},"tool":"ocr"},{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"},{"args":{"answer":"B"},"tool":"ReturnAnswer"}]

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
<summary>补提 5 · 其他路径 → 放弃</summary>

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

Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative.

Use the feedback to propose a useful route still absent from the pool.

Unexecuted candidates for this turn:
[{"args":{"image":"img_1"},"tool":"ocr"},{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"},{"args":{"answer":"B"},"tool":"ReturnAnswer"}]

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

## 3. 逐项评审

混合池实际入池三项。#0 在局部图识字，#1 扩大原图裁剪，#2 提交 B。两项工具各由 N、G 单独评一次，答案只由新 S 检查一次，共五个请求。每个请求只包含一个候选。每个候选最多调用一个函数。

N、S 读取全部成功调用的参数、文字和实际返回图片。原图在前，成功返回的图片在后，附件从 1 编号。本例附件 1 为 img_0，附件 2 为第 2 步返回的 img_1。原题图片与主 Agent 输入一致。第一次 OCR 成功执行但没有识别出文字，保留该空结果。

G 读取全部已执行调用、成功或失败状态、错误、警告及可用图片编号。G 接收原图，不接收 OCR 文字、计算值、返回图片或其他工具结果。step 是实际工具步号，group 记录所属动作的编号。

新 S 单独检查一个答案，只决定是否有可操作的证据缺口，不输出选项或数值。输入另含可用工具契约、图像 ID 和剩余步数。三轴均不接收 Planner 说明、旧评语、其他候选或未来返回。

### N → #0 局部 OCR 能否补字母证据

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
{"candidates":[{"call":{"args":{"image":"img_1"},"tool":"ocr"},"candidate_id":"0"}],"information":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"observation":"Extracted text: ","step":1,"success":true},{"attachments":[2],"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"observation":"Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]","step":2,"success":true}],"original_image_count":1,"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP","remaining_action_rounds":18}<|im_end|>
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

### G → #0 局部图是否存在，调用是否完全重复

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
{"available_image_ids":["img_0","img_1"],"candidates":[{"call":{"args":{"image":"img_1"},"tool":"ocr"},"candidate_id":"0"}],"history":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"step":1,"success":true},{"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"step":2,"success":true}],"original_image_count":1,"prior_identical_steps":[],"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP","system_feedback":[]}<|im_end|>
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

### 新 S → #2 提交 B 前是否有可执行的补查

```text
<|im_start|>system
Decide whether to delay this proposed answer for one concrete tool check.
Use the question, options, proposed answer, successful calls and their feedback, available image IDs, tool contracts and remaining steps.
Inspect what the original and returned views actually show, including whether the relevant target is visible and legible.
Request a check only if a specific unresolved visual fact could change the answer and one available tool can use the current inputs to test it before the budget runs out.
Allow submission if the evidence suffices, no useful check is feasible, or the proposed check would merely repeat an observation. Missing text alone does not establish a visual gap. A partial view does not invalidate observations from other views.
The first original_image_count attachments are the original question images, in order from img_0. Attachment positions start at 1. Image IDs start at 0.
The information array contains successful calls and their actual feedback in execution order. Tool images follow the originals. Attachment positions in information count from 1 across the entire request. Inspect the original and returned images with the source calls and text. An empty detection does not establish absence. A caller-supplied label or box is not independent visual evidence.
Never recommend another answer or assume an unexecuted result. Return exactly one JSON object with check, evaluation, gap and tool.
Give one concise English sentence in evaluation. For check=true, state one testable fact in gap as one concise English sentence and name one registered function in tool. For check=false, set gap and tool to null. Each sentence must end with a period and use at most 18 words and 140 characters.<|im_end|>
<|im_start|>user
<|vision_start|><|image_pad|><|vision_end|><|vision_start|><|image_pad|><|vision_end|>
{"available_image_ids":["img_0","img_1"],"available_tools":[{"description":"Extract text from an image. Returns empty if no text found.","name":"ocr","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"}},"required":["image"],"type":"object"}},{"description":"Localize objects and return their bounding boxes. Use this to get bbox for other region-based tools. Note: Cannot detect text labels or annotation markers (e.g., 'A', 'B', 'point 1') drawn on images.","name":"localize_objects","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"objects":{"description":"A list of object names to localize. e.g. ['dog', 'cat', 'person'].","items":{"type":"string"},"type":"array"}},"required":["image","objects"],"type":"object"}},{"description":"Zoom in on a region by cropping and upscaling. Use localize_objects first if bbox is unknown.","name":"zoom_in","parameters":{"properties":{"bbox_2d":{"description":"Bounding box [left, top, right, bottom], values between 0 and 1","items":{"type":"number"},"maxItems":4,"minItems":4,"type":"array"},"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"zoom_factor":{"description":"Zoom factor (must be > 1)","exclusiveMinimum":1.0,"type":"number"}},"required":["image","bbox_2d","zoom_factor"],"type":"object"}},{"description":"Calculate mathematical expressions. Supports basic arithmetic (+, -, *, /), exponentiation (**), and parentheses.","name":"calculator","parameters":{"properties":{"expression":{"description":"The mathematical expression to calculate","type":"string"}},"required":["expression"],"type":"object"}},{"description":"Crop a region from an image. Use localize_objects first if bbox is unknown.","name":"crop","parameters":{"properties":{"bbox_2d":{"description":"Bounding box as [left, top, right, bottom], values between 0 and 1","items":{"type":"number"},"maxItems":4,"minItems":4,"type":"array"},"image":{"description":"Image ID (e.g., 'img_0')","type":"string"}},"required":["image","bbox_2d"],"type":"object"}},{"description":"Draw bounding boxes and labels on an image. Each region is defined by normalized coordinates [x1, y1, x2, y2] where values are between 0 and 1. Use localize_objects first if bbox is unknown.","name":"visualize_regions","parameters":{"properties":{"color":{"description":"Color of the bounding boxes (default: 'yellow')","type":"string"},"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"regions":{"description":"List of regions to label, each with 'bbox_2d' and optional 'label'","items":{"properties":{"bbox_2d":{"description":"Normalized bounding box [x1, y1, x2, y2] where values are between 0 and 1","items":{"type":"number"},"maxItems":4,"minItems":4,"type":"array"},"label":{"description":"Optional label text for the region","type":"string"}},"required":["bbox_2d"],"type":"object"},"type":"array"},"width":{"description":"Width of the bounding box lines (default: 4)","type":"integer"}},"required":["image","regions"],"type":"object"}},{"description":"Estimate depth of a region. Smaller value = closer. Use localize_objects first if bbox is unknown.","name":"estimate_region_depth","parameters":{"properties":{"bbox_2d":{"description":"Bounding box [x1, y1, x2, y2] in normalized coordinates (0-1)","items":{"type":"number"},"maxItems":4,"minItems":4,"type":"array"},"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"mode":{"default":"mean","description":"Mode to compute depth: mean (average), min (closest), or max (farthest)","enum":["mean","min","max"],"type":"string"}},"required":["image","bbox_2d"],"type":"object"}},{"description":"Estimate depth of an object by text description. Smaller value = closer.","name":"estimate_object_depth","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"mode":{"default":"mean","description":"Mode to compute depth: mean (average), min (closest), or max (farthest)","enum":["mean","min","max"],"type":"string"},"object":{"description":"A short description of the object to get the depth from","type":"string"}},"required":["image","object"],"type":"object"}},{"description":"Compute similarity between one image and multiple images (image \u2192 images).","name":"get_image2images_similarity","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"other_images":{"description":"The other images to compare to the reference image","items":{"type":"string"},"type":"array"}},"required":["image","other_images"],"type":"object"}},{"description":"Compute similarity between one image and multiple texts (image \u2192 texts).","name":"get_image2texts_similarity","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"texts":{"description":"A list of texts to compare to the reference image","items":{"type":"string"},"type":"array"}},"required":["image","texts"],"type":"object"}},{"description":"Compute similarity between one text and multiple images (text \u2192 images).","name":"get_text2images_similarity","parameters":{"properties":{"images":{"description":"A list of images to compare to the reference text","items":{"type":"string"},"type":"array"},"text":{"description":"The reference text","type":"string"}},"required":["text","images"],"type":"object"}}],"candidates":[{"call":{"args":{"answer":"B"},"tool":"ReturnAnswer"},"candidate_id":"2"}],"information":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"observation":"Extracted text: ","step":1,"success":true},{"attachments":[2],"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"observation":"Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]","step":2,"success":true}],"original_image_count":1,"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP","remaining_action_rounds":18}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```json
{
  "check": true,
  "evaluation": "Only part of the word is legible.",
  "gap": "Read the complete word on the panel.",
  "tool": "ocr"
}
```

### N 和 G 的输出约束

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

### 新 S 的输出约束

T=0.1。每份请求只传一个答案。check=true 时必须同时给出具体 gap 和一个注册工具名。check=false 时这两个字段都为 null。评价与缺口各用一句英文，最多 18 个词和 140 个字符。回复截断、字段不一致或格式无效时记 null。

```json
{
  "type": "json_schema",
  "json_schema": {
    "name": "answer_gap",
    "strict": true,
    "schema": {
      "type": "object",
      "properties": {
        "check": {
          "type": "boolean"
        },
        "evaluation": {
          "type": "string",
          "minLength": 1,
          "maxLength": 140
        },
        "gap": {
          "anyOf": [
            {
              "type": "string",
              "minLength": 1,
              "maxLength": 140
            },
            {
              "type": "null"
            }
          ]
        },
        "tool": {
          "anyOf": [
            {
              "type": "string",
              "enum": [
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
            },
            {
              "type": "null"
            }
          ]
        }
      },
      "required": [
        "check",
        "evaluation",
        "gap",
        "tool"
      ],
      "additionalProperties": false
    }
  }
}
```

## 4. 决策与下一轮

基础分 z 是同一图文前缀下规范动作后缀的平均 token 对数概率。候选说明与补提指令均不计入动作后缀。单候选令 z=0，仍评适用的轴。

- #0 局部 OCR 的 N=1、G=1，示例得分为 −0.24 + 1 + 1 = **1.76**。
- #1 扩大裁剪的 N=0、G=1，示例得分为 −0.32 + 0 + 1 = **0.68**。
- #2 提交 B 的基础分为 −0.12。新 S 要求补查，该项不参与本轮排序。若允许提交，按 −0.12 + 2 = **1.88** 参与排序。若复核失败，仅用 −0.12。

工具得分为 z 加两倍有效 N/G 的平均值。两轴都缺失时只取 z。混合池中被否决的答案不参与排序，已允许的答案统一加 2，候选总分相同选先入池项。加 2 沿用原 S 满分的排序幅度，只表示允许提交。混合池不会额外生成补查工具。只执行 #0。保留已选工具前的原始说明和真实反馈，下一轮只临时附最近两次的评价。未选候选、方向提示、恢复包均不进入历史。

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

以下两个独立分支沿用第 3 步执行前的真实历史。空池、纯工具池全部双负、混合池所有答案均被否决且所有工具都双负时，T=0.5 自由重提一次。存在未被否决的答案或任一工具缺分时不触发全负恢复。纯答案池单独走第 6 节。缺失评分不等于 −1。

恢复请求中的 candidates 与 grades 按位置配对，validation 保存解析失败、重复和放弃记录。只接受一次原生工具调用或一个答案，不接受放弃。合法 R 直接执行或提交，不重评，不与原候选比较。已选的重复调用照常执行，缺参由工具返回错误。无法解析的 R 占一轮并反馈。恢复动作占最近两次中的一个位置，没有新增短评。预算耗尽仍单独走 fresh no-tool。

### 全负池

假设只得到一个完全重复的裁剪。N、G 都给 −1。以下两次评审和恢复请求依次展示。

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

{"candidates":[{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"}],"grades":[{"consistency":{"evaluation":"The source and box exactly match step 2.","score":-1,"suggestion":"Use the image already returned at step 2."},"evidence":{"evaluation":"Repeating the identical crop would return the same pixels.","score":-1,"suggestion":"Read the existing crop instead."}}],"trigger":"all_applicable_negative","validation":["duplicate","No alternative for this approach","No alternative for this approach","No alternative for this approach","No alternative for this approach"]}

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

## 6. 纯答案池

本轮所有候选均为终答。沿用第 3 步的同一份原图、问题和历史，下面另设一组提案。基础分只在已提出的合法选项内比较，同分取先提出的一项。这里 A 为 −0.28，B 为 −0.12，暂定 B。只有一个答案时直接选它，仍按下方条件复核。新 S 不接收其他候选或基础分，不能改选字母。

<details>
<summary>纯答案池 · 首提 A</summary>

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
Answer: A
```

</details>

<details>
<summary>纯答案池 · 补提 1 · B</summary>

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

Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative.

Find an executable check that could correct a mistaken target or reveal a missing observation.

Unexecuted candidates for this turn:
[{"args":{"answer":"A"},"tool":"ReturnAnswer"}]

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
Answer: B
```

</details>

<details>
<summary>纯答案池 · 补提 2 · 放弃</summary>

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

Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative.

Try a different source region, measurement, or reading operation that would resolve a different uncertainty.

Unexecuted candidates for this turn:
[{"args":{"answer":"A"},"tool":"ReturnAnswer"},{"args":{"answer":"B"},"tool":"ReturnAnswer"}]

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
<summary>纯答案池 · 补提 3 · 放弃</summary>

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

Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative.

Consider whether the original or returned image already supports a final answer. Submit only a defensible option; otherwise seek another observation.

Unexecuted candidates for this turn:
[{"args":{"answer":"A"},"tool":"ReturnAnswer"},{"args":{"answer":"B"},"tool":"ReturnAnswer"}]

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
<summary>纯答案池 · 补提 4 · 放弃</summary>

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

Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative.

Try an independent way to check the most consequential visual claim.

Unexecuted candidates for this turn:
[{"args":{"answer":"A"},"tool":"ReturnAnswer"},{"args":{"answer":"B"},"tool":"ReturnAnswer"}]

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
<summary>纯答案池 · 补提 5 · 放弃</summary>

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

Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative.

Use the feedback to propose a useful route still absent from the pool.

Unexecuted candidates for this turn:
[{"args":{"answer":"A"},"tool":"ReturnAnswer"},{"args":{"answer":"B"},"tool":"ReturnAnswer"}]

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

### 只复核 B

每题最多额外提一次工具。已尝试过补查或剩余不足两个工具步时，直接提交基础首选。否则只给新 S 发送以下一份请求。

```text
<|im_start|>system
Decide whether to delay this proposed answer for one concrete tool check.
Use the question, options, proposed answer, successful calls and their feedback, available image IDs, tool contracts and remaining steps.
Inspect what the original and returned views actually show, including whether the relevant target is visible and legible.
Request a check only if a specific unresolved visual fact could change the answer and one available tool can use the current inputs to test it before the budget runs out.
Allow submission if the evidence suffices, no useful check is feasible, or the proposed check would merely repeat an observation. Missing text alone does not establish a visual gap. A partial view does not invalidate observations from other views.
The first original_image_count attachments are the original question images, in order from img_0. Attachment positions start at 1. Image IDs start at 0.
The information array contains successful calls and their actual feedback in execution order. Tool images follow the originals. Attachment positions in information count from 1 across the entire request. Inspect the original and returned images with the source calls and text. An empty detection does not establish absence. A caller-supplied label or box is not independent visual evidence.
Never recommend another answer or assume an unexecuted result. Return exactly one JSON object with check, evaluation, gap and tool.
Give one concise English sentence in evaluation. For check=true, state one testable fact in gap as one concise English sentence and name one registered function in tool. For check=false, set gap and tool to null. Each sentence must end with a period and use at most 18 words and 140 characters.<|im_end|>
<|im_start|>user
<|vision_start|><|image_pad|><|vision_end|><|vision_start|><|image_pad|><|vision_end|>
{"available_image_ids":["img_0","img_1"],"available_tools":[{"description":"Extract text from an image. Returns empty if no text found.","name":"ocr","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"}},"required":["image"],"type":"object"}},{"description":"Localize objects and return their bounding boxes. Use this to get bbox for other region-based tools. Note: Cannot detect text labels or annotation markers (e.g., 'A', 'B', 'point 1') drawn on images.","name":"localize_objects","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"objects":{"description":"A list of object names to localize. e.g. ['dog', 'cat', 'person'].","items":{"type":"string"},"type":"array"}},"required":["image","objects"],"type":"object"}},{"description":"Zoom in on a region by cropping and upscaling. Use localize_objects first if bbox is unknown.","name":"zoom_in","parameters":{"properties":{"bbox_2d":{"description":"Bounding box [left, top, right, bottom], values between 0 and 1","items":{"type":"number"},"maxItems":4,"minItems":4,"type":"array"},"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"zoom_factor":{"description":"Zoom factor (must be > 1)","exclusiveMinimum":1.0,"type":"number"}},"required":["image","bbox_2d","zoom_factor"],"type":"object"}},{"description":"Calculate mathematical expressions. Supports basic arithmetic (+, -, *, /), exponentiation (**), and parentheses.","name":"calculator","parameters":{"properties":{"expression":{"description":"The mathematical expression to calculate","type":"string"}},"required":["expression"],"type":"object"}},{"description":"Crop a region from an image. Use localize_objects first if bbox is unknown.","name":"crop","parameters":{"properties":{"bbox_2d":{"description":"Bounding box as [left, top, right, bottom], values between 0 and 1","items":{"type":"number"},"maxItems":4,"minItems":4,"type":"array"},"image":{"description":"Image ID (e.g., 'img_0')","type":"string"}},"required":["image","bbox_2d"],"type":"object"}},{"description":"Draw bounding boxes and labels on an image. Each region is defined by normalized coordinates [x1, y1, x2, y2] where values are between 0 and 1. Use localize_objects first if bbox is unknown.","name":"visualize_regions","parameters":{"properties":{"color":{"description":"Color of the bounding boxes (default: 'yellow')","type":"string"},"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"regions":{"description":"List of regions to label, each with 'bbox_2d' and optional 'label'","items":{"properties":{"bbox_2d":{"description":"Normalized bounding box [x1, y1, x2, y2] where values are between 0 and 1","items":{"type":"number"},"maxItems":4,"minItems":4,"type":"array"},"label":{"description":"Optional label text for the region","type":"string"}},"required":["bbox_2d"],"type":"object"},"type":"array"},"width":{"description":"Width of the bounding box lines (default: 4)","type":"integer"}},"required":["image","regions"],"type":"object"}},{"description":"Estimate depth of a region. Smaller value = closer. Use localize_objects first if bbox is unknown.","name":"estimate_region_depth","parameters":{"properties":{"bbox_2d":{"description":"Bounding box [x1, y1, x2, y2] in normalized coordinates (0-1)","items":{"type":"number"},"maxItems":4,"minItems":4,"type":"array"},"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"mode":{"default":"mean","description":"Mode to compute depth: mean (average), min (closest), or max (farthest)","enum":["mean","min","max"],"type":"string"}},"required":["image","bbox_2d"],"type":"object"}},{"description":"Estimate depth of an object by text description. Smaller value = closer.","name":"estimate_object_depth","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"mode":{"default":"mean","description":"Mode to compute depth: mean (average), min (closest), or max (farthest)","enum":["mean","min","max"],"type":"string"},"object":{"description":"A short description of the object to get the depth from","type":"string"}},"required":["image","object"],"type":"object"}},{"description":"Compute similarity between one image and multiple images (image \u2192 images).","name":"get_image2images_similarity","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"other_images":{"description":"The other images to compare to the reference image","items":{"type":"string"},"type":"array"}},"required":["image","other_images"],"type":"object"}},{"description":"Compute similarity between one image and multiple texts (image \u2192 texts).","name":"get_image2texts_similarity","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"texts":{"description":"A list of texts to compare to the reference image","items":{"type":"string"},"type":"array"}},"required":["image","texts"],"type":"object"}},{"description":"Compute similarity between one text and multiple images (text \u2192 images).","name":"get_text2images_similarity","parameters":{"properties":{"images":{"description":"A list of images to compare to the reference text","items":{"type":"string"},"type":"array"},"text":{"description":"The reference text","type":"string"}},"required":["text","images"],"type":"object"}}],"candidates":[{"call":{"args":{"answer":"B"},"tool":"ReturnAnswer"},"candidate_id":"1"}],"information":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"observation":"Extracted text: ","step":1,"success":true},{"attachments":[2],"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"observation":"Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]","step":2,"success":true}],"original_image_count":1,"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP","remaining_action_rounds":18}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```json
{
  "check": true,
  "evaluation": "Only part of the word is legible.",
  "gap": "Read the complete word on the panel.",
  "tool": "ocr"
}
```

同一请求的另一种可能回复如下。允许提交时直接返回 B。复核失败时记录缺分并保留 B。

```json
{
  "check": false,
  "evaluation": "The complete word is visible in the crop.",
  "gap": null,
  "tool": null
}
```

## 7. 强制补查

仅当纯答案池复核得到 check=true，才向 Planner 发出以下请求。原始图文、真实调用和最近两次短评保持不变。只传核验意见、缺口与建议工具，暂定选项不写入新指令。T=0.5，使用独立种子。工具契约放在 system，末尾给单工具 JSON 格式，接口按当前工具注册表约束，排除答案、工具组和放弃。单项不重算基础分。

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

## One additional observation

A reviewer requested a check. The review may be mistaken and is not an observation.
Use the question, images and actual results to propose exactly one tool call testing the missing fact. The suggested tool is optional. Use only available inputs.

{"evaluation":"Only part of the word is legible.","gap":"Read the complete word on the panel.","suggested_tool":"ocr"}

## Response format

Return only one JSON object with exactly two fields: "tool" and "args".
Use a registered function name and its execution arguments. Do not give a final answer, a list, an explanation or NO_ALTERNATIVE.<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```json
{
  "tool": "ocr",
  "args": {
    "image": "img_1"
  }
}
```

<details>
<summary>单工具回复的完整 JSON Schema · 11 个离线工具</summary>

```json
{
  "type": "json_schema",
  "json_schema": {
    "name": "gap_tool",
    "strict": true,
    "schema": {
      "anyOf": [
        {
          "type": "object",
          "properties": {
            "tool": {
              "type": "string",
              "enum": [
                "ocr"
              ]
            },
            "args": {
              "type": "object",
              "properties": {
                "image": {
                  "type": "string",
                  "description": "Image ID (e.g., 'img_0')"
                }
              },
              "required": [
                "image"
              ],
              "additionalProperties": false
            }
          },
          "required": [
            "tool",
            "args"
          ],
          "additionalProperties": false
        },
        {
          "type": "object",
          "properties": {
            "tool": {
              "type": "string",
              "enum": [
                "localize_objects"
              ]
            },
            "args": {
              "type": "object",
              "properties": {
                "image": {
                  "type": "string",
                  "description": "Image ID (e.g., 'img_0')"
                },
                "objects": {
                  "type": "array",
                  "items": {
                    "type": "string"
                  },
                  "description": "A list of object names to localize. e.g. ['dog', 'cat', 'person']."
                }
              },
              "required": [
                "image",
                "objects"
              ],
              "additionalProperties": false
            }
          },
          "required": [
            "tool",
            "args"
          ],
          "additionalProperties": false
        },
        {
          "type": "object",
          "properties": {
            "tool": {
              "type": "string",
              "enum": [
                "zoom_in"
              ]
            },
            "args": {
              "type": "object",
              "properties": {
                "image": {
                  "type": "string",
                  "description": "Image ID (e.g., 'img_0')"
                },
                "bbox_2d": {
                  "type": "array",
                  "items": {
                    "type": "number"
                  },
                  "minItems": 4,
                  "maxItems": 4,
                  "description": "Bounding box [left, top, right, bottom], values between 0 and 1"
                },
                "zoom_factor": {
                  "type": "number",
                  "description": "Zoom factor (must be > 1)",
                  "exclusiveMinimum": 1.0
                }
              },
              "required": [
                "image",
                "bbox_2d",
                "zoom_factor"
              ],
              "additionalProperties": false
            }
          },
          "required": [
            "tool",
            "args"
          ],
          "additionalProperties": false
        },
        {
          "type": "object",
          "properties": {
            "tool": {
              "type": "string",
              "enum": [
                "calculator"
              ]
            },
            "args": {
              "type": "object",
              "properties": {
                "expression": {
                  "type": "string",
                  "description": "The mathematical expression to calculate"
                }
              },
              "required": [
                "expression"
              ],
              "additionalProperties": false
            }
          },
          "required": [
            "tool",
            "args"
          ],
          "additionalProperties": false
        },
        {
          "type": "object",
          "properties": {
            "tool": {
              "type": "string",
              "enum": [
                "crop"
              ]
            },
            "args": {
              "type": "object",
              "properties": {
                "image": {
                  "type": "string",
                  "description": "Image ID (e.g., 'img_0')"
                },
                "bbox_2d": {
                  "type": "array",
                  "items": {
                    "type": "number"
                  },
                  "minItems": 4,
                  "maxItems": 4,
                  "description": "Bounding box as [left, top, right, bottom], values between 0 and 1"
                }
              },
              "required": [
                "image",
                "bbox_2d"
              ],
              "additionalProperties": false
            }
          },
          "required": [
            "tool",
            "args"
          ],
          "additionalProperties": false
        },
        {
          "type": "object",
          "properties": {
            "tool": {
              "type": "string",
              "enum": [
                "visualize_regions"
              ]
            },
            "args": {
              "type": "object",
              "properties": {
                "image": {
                  "type": "string",
                  "description": "Image ID (e.g., 'img_0')"
                },
                "regions": {
                  "type": "array",
                  "description": "List of regions to label, each with 'bbox_2d' and optional 'label'",
                  "items": {
                    "type": "object",
                    "properties": {
                      "bbox_2d": {
                        "type": "array",
                        "description": "Normalized bounding box [x1, y1, x2, y2] where values are between 0 and 1",
                        "items": {
                          "type": "number"
                        },
                        "minItems": 4,
                        "maxItems": 4
                      },
                      "label": {
                        "type": "string",
                        "description": "Optional label text for the region"
                      }
                    },
                    "required": [
                      "bbox_2d"
                    ]
                  }
                },
                "color": {
                  "type": "string",
                  "description": "Color of the bounding boxes (default: 'yellow')"
                },
                "width": {
                  "type": "integer",
                  "description": "Width of the bounding box lines (default: 4)"
                }
              },
              "required": [
                "image",
                "regions"
              ],
              "additionalProperties": false
            }
          },
          "required": [
            "tool",
            "args"
          ],
          "additionalProperties": false
        },
        {
          "type": "object",
          "properties": {
            "tool": {
              "type": "string",
              "enum": [
                "estimate_region_depth"
              ]
            },
            "args": {
              "type": "object",
              "properties": {
                "image": {
                  "type": "string",
                  "description": "Image ID (e.g., 'img_0')"
                },
                "bbox_2d": {
                  "type": "array",
                  "items": {
                    "type": "number"
                  },
                  "minItems": 4,
                  "maxItems": 4,
                  "description": "Bounding box [x1, y1, x2, y2] in normalized coordinates (0-1)"
                },
                "mode": {
                  "type": "string",
                  "enum": [
                    "mean",
                    "min",
                    "max"
                  ],
                  "description": "Mode to compute depth: mean (average), min (closest), or max (farthest)",
                  "default": "mean"
                }
              },
              "required": [
                "image",
                "bbox_2d"
              ],
              "additionalProperties": false
            }
          },
          "required": [
            "tool",
            "args"
          ],
          "additionalProperties": false
        },
        {
          "type": "object",
          "properties": {
            "tool": {
              "type": "string",
              "enum": [
                "estimate_object_depth"
              ]
            },
            "args": {
              "type": "object",
              "properties": {
                "image": {
                  "type": "string",
                  "description": "Image ID (e.g., 'img_0')"
                },
                "object": {
                  "type": "string",
                  "description": "A short description of the object to get the depth from"
                },
                "mode": {
                  "type": "string",
                  "enum": [
                    "mean",
                    "min",
                    "max"
                  ],
                  "description": "Mode to compute depth: mean (average), min (closest), or max (farthest)",
                  "default": "mean"
                }
              },
              "required": [
                "image",
                "object"
              ],
              "additionalProperties": false
            }
          },
          "required": [
            "tool",
            "args"
          ],
          "additionalProperties": false
        },
        {
          "type": "object",
          "properties": {
            "tool": {
              "type": "string",
              "enum": [
                "get_image2images_similarity"
              ]
            },
            "args": {
              "type": "object",
              "properties": {
                "image": {
                  "type": "string",
                  "description": "Image ID (e.g., 'img_0')"
                },
                "other_images": {
                  "type": "array",
                  "items": {
                    "type": "string"
                  },
                  "description": "The other images to compare to the reference image"
                }
              },
              "required": [
                "image",
                "other_images"
              ],
              "additionalProperties": false
            }
          },
          "required": [
            "tool",
            "args"
          ],
          "additionalProperties": false
        },
        {
          "type": "object",
          "properties": {
            "tool": {
              "type": "string",
              "enum": [
                "get_image2texts_similarity"
              ]
            },
            "args": {
              "type": "object",
              "properties": {
                "image": {
                  "type": "string",
                  "description": "Image ID (e.g., 'img_0')"
                },
                "texts": {
                  "type": "array",
                  "items": {
                    "type": "string"
                  },
                  "description": "A list of texts to compare to the reference image"
                }
              },
              "required": [
                "image",
                "texts"
              ],
              "additionalProperties": false
            }
          },
          "required": [
            "tool",
            "args"
          ],
          "additionalProperties": false
        },
        {
          "type": "object",
          "properties": {
            "tool": {
              "type": "string",
              "enum": [
                "get_text2images_similarity"
              ]
            },
            "args": {
              "type": "object",
              "properties": {
                "text": {
                  "type": "string",
                  "description": "The reference text"
                },
                "images": {
                  "type": "array",
                  "items": {
                    "type": "string"
                  },
                  "description": "A list of images to compare to the reference text"
                }
              },
              "required": [
                "text",
                "images"
              ],
              "additionalProperties": false
            }
          },
          "required": [
            "tool",
            "args"
          ],
          "additionalProperties": false
        }
      ]
    }
  }
}
```

</details>

### 独立核验补查工具

N、G 复用原提示词与历史，候选 ID 为 0。均看不到暂定答案或缺口评语。

<details>
<summary>补查 · evidence</summary>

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
{"candidates":[{"call":{"args":{"image":"img_1"},"tool":"ocr"},"candidate_id":"0"}],"information":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"observation":"Extracted text: ","step":1,"success":true},{"attachments":[2],"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"observation":"Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]","step":2,"success":true}],"original_image_count":1,"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP","remaining_action_rounds":18}<|im_end|>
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

</details>

<details>
<summary>补查 · consistency</summary>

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
{"available_image_ids":["img_0","img_1"],"candidates":[{"call":{"args":{"image":"img_1"},"tool":"ocr"},"candidate_id":"0"}],"history":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"step":1,"success":true},{"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"step":2,"success":true}],"original_image_count":1,"prior_identical_steps":[],"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP","system_feedback":[]}<|im_end|>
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

</details>

本例 N=+1 且 G=+1，因此只执行 OCR，真实反馈返回后进入下一轮。新工具及其 N/G 短评遵循普通历史规则。缺口提示本身不进入长期历史。

补查回复截断或格式非法、N 或 G 缺分、任一轴低于 +1 时，立即提交原暂定答案 B。可返回的服务错误写入历史，无法继续时进入一次独立兜底。补查不会触发第二次重提。已执行的补查计入原有工具预算，不额外增加上限。
