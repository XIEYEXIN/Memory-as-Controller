# Belief-Gated MaC · 提示词审核稿

[提案](#1-工具提案) · [选项概率](#2-选项概率) · [N](#3-联合-n) · [控制规则](#4-控制规则) · [S](#5-停止前复核-s) · [补查](#6-只补查一次)

原图与题目、真实工具历史 → 按 v3-lanes 逐次提出工具 → 程序 G 校验 → 读取所有选项的相对概率 → 联合 N 分档 → 只在过线的工具中选择一个。无工具过线时，直接提交概率最高的选项或让 S 先查缺口。S 要求补查时只生成一个工具，执行前仅做程序校验。

输入取自控制器与 Qwen3.5 对话模板，题目、图片占位符、回复和分值用于说明分支。以下参数是待验证的设计值。示例用相同的前两次调用作为历史，演示不同的第三轮决定。

## 1. 工具提案

T=0 首提，随后五个方向各 T=1。普通候选只能是一次工具调用或放弃。放弃一个方向仍继续下一个，四个不同的合法候选即停。程序 G 在每次入池前检查接口、图像引用、坐标和重复。上组首次遇到明确瞬时故障时允许 Planner 再次主动提出该项。保留最后一个预算位置用于提交，每次工具调用占用一步。

<details>
<summary>固定工具定义 · 11 项</summary>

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

<details>
<summary>第一轮首提 · 无历史</summary>

```text
<|im_start|>system
# Tools

You have access to the following functions:

<tools>
[11 fixed tool definitions]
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

Propose the most useful tool action for this image question. Focus on a visual fact that is still unresolved.

## Response format

Think step-by-step to analyze the question. Propose exactly one tool call. Do not submit an answer.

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
If no useful tool check is available for this approach, output only:
NO_ALTERNATIVE<|im_end|>
<|im_start|>assistant
<think>

</think>
```

</details>

### 有历史时的首提

原图 OCR 成功执行却没有读到文字，第二步裁剪返回 img_1。最近两次执行前短评在对应反馈之后临时展示，未选提案不会进入下一轮。

```text
<|im_start|>system
# Tools

You have access to the following functions:

<tools>
[11 fixed tool definitions]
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
{"evidence":{"evaluation":"The small word is unclear and OCR can read its letters.","level":3,"suggestion":"Check whether the text belongs to the panel."}}<|im_end|>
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
{"evidence":{"evaluation":"The panel remains unread after OCR and a crop enables targeted reading.","level":2,"suggestion":"Check the entire panel."}}<|im_end|>
<|im_start|>user
Action round 3.

## First candidate

Propose the most useful tool action for this image question. Focus on a visual fact that is still unresolved.

## Response format

Think step-by-step to analyze the question. Propose exactly one tool call. Do not submit an answer.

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
If no useful tool check is available for this approach, output only:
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

<details>
<summary>补提 1 · Find an executable check that could correct a mistaken target or reveal a missing observation.</summary>

```text
<|im_start|>system
# Tools

You have access to the following functions:

<tools>
[11 fixed tool definitions]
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
{"evidence":{"evaluation":"The small word is unclear and OCR can read its letters.","level":3,"suggestion":"Check whether the text belongs to the panel."}}<|im_end|>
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
{"evidence":{"evaluation":"The panel remains unread after OCR and a crop enables targeted reading.","level":2,"suggestion":"Check the entire panel."}}<|im_end|>
<|im_start|>user
Action round 3.

## Alternative candidate

Propose a different tool action for this SAME state. Earlier proposals are unexecuted. Changing only wording or zoom factor is insufficient.

Find an executable check that could correct a mistaken target or reveal a missing observation.

Unexecuted candidates for this turn:
[{"args":{"image":"img_1"},"tool":"ocr"}]

## Response format

Think step-by-step to analyze the question. Propose exactly one tool call. Do not submit an answer.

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
If no useful tool check is available for this approach, output only:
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
<summary>补提 2 · Try a different source region, measurement, or reading operation that would resolve a different uncertainty.</summary>

```text
<|im_start|>system
# Tools

You have access to the following functions:

<tools>
[11 fixed tool definitions]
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
{"evidence":{"evaluation":"The small word is unclear and OCR can read its letters.","level":3,"suggestion":"Check whether the text belongs to the panel."}}<|im_end|>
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
{"evidence":{"evaluation":"The panel remains unread after OCR and a crop enables targeted reading.","level":2,"suggestion":"Check the entire panel."}}<|im_end|>
<|im_start|>user
Action round 3.

## Alternative candidate

Propose a different tool action for this SAME state. Earlier proposals are unexecuted. Changing only wording or zoom factor is insufficient.

Try a different source region, measurement, or reading operation that would resolve a different uncertainty.

Unexecuted candidates for this turn:
[{"args":{"image":"img_1"},"tool":"ocr"}]

## Response format

Think step-by-step to analyze the question. Propose exactly one tool call. Do not submit an answer.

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
If no useful tool check is available for this approach, output only:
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
<summary>补提 3 · Check whether a specific fact needed for the answer still needs verification. If so, propose a tool that can verify it.</summary>

```text
<|im_start|>system
# Tools

You have access to the following functions:

<tools>
[11 fixed tool definitions]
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
{"evidence":{"evaluation":"The small word is unclear and OCR can read its letters.","level":3,"suggestion":"Check whether the text belongs to the panel."}}<|im_end|>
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
{"evidence":{"evaluation":"The panel remains unread after OCR and a crop enables targeted reading.","level":2,"suggestion":"Check the entire panel."}}<|im_end|>
<|im_start|>user
Action round 3.

## Alternative candidate

Propose a different tool action for this SAME state. Earlier proposals are unexecuted. Changing only wording or zoom factor is insufficient.

Check whether a specific fact needed for the answer still needs verification. If so, propose a tool that can verify it.

Unexecuted candidates for this turn:
[{"args":{"image":"img_1"},"tool":"ocr"},{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"}]

## Response format

Think step-by-step to analyze the question. Propose exactly one tool call. Do not submit an answer.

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
If no useful tool check is available for this approach, output only:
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
<summary>补提 4 · Try an independent way to check the most consequential visual claim.</summary>

```text
<|im_start|>system
# Tools

You have access to the following functions:

<tools>
[11 fixed tool definitions]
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
{"evidence":{"evaluation":"The small word is unclear and OCR can read its letters.","level":3,"suggestion":"Check whether the text belongs to the panel."}}<|im_end|>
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
{"evidence":{"evaluation":"The panel remains unread after OCR and a crop enables targeted reading.","level":2,"suggestion":"Check the entire panel."}}<|im_end|>
<|im_start|>user
Action round 3.

## Alternative candidate

Propose a different tool action for this SAME state. Earlier proposals are unexecuted. Changing only wording or zoom factor is insufficient.

Try an independent way to check the most consequential visual claim.

Unexecuted candidates for this turn:
[{"args":{"image":"img_1"},"tool":"ocr"},{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"}]

## Response format

Think step-by-step to analyze the question. Propose exactly one tool call. Do not submit an answer.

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
If no useful tool check is available for this approach, output only:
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
<summary>补提 5 · Use the feedback to propose a useful route still absent from the pool.</summary>

```text
<|im_start|>system
# Tools

You have access to the following functions:

<tools>
[11 fixed tool definitions]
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
{"evidence":{"evaluation":"The small word is unclear and OCR can read its letters.","level":3,"suggestion":"Check whether the text belongs to the panel."}}<|im_end|>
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
{"evidence":{"evaluation":"The panel remains unread after OCR and a crop enables targeted reading.","level":2,"suggestion":"Check the entire panel."}}<|im_end|>
<|im_start|>user
Action round 3.

## Alternative candidate

Propose a different tool action for this SAME state. Earlier proposals are unexecuted. Changing only wording or zoom factor is insufficient.

Use the feedback to propose a useful route still absent from the pool.

Unexecuted candidates for this turn:
[{"args":{"image":"img_1"},"tool":"ocr"},{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"}]

## Response format

Think step-by-step to analyze the question. Propose exactly one tool call. Do not submit an answer.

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
If no useful tool check is available for this approach, output only:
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

## 2. 选项概率

同一轮使用原图、题目、真实历史，去掉临时评语和未执行提案。Assistant 续写至 Answer: 后读取下一个位置的分布，包含前导空格的选项字母各占一个 token。优先读取前 20 项，遗漏的字母在相同前缀下逐项重算真实 logprob，校验前缀和边界。模型生成的单个 token 不用于决定选项。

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
Based on the original images and actual observations so far, which option is most likely correct? Use the question's option letters. A planned action or a reviewer comment is not an observation. Give only the single best option letter after Answer:<|im_end|>
<|im_start|>assistant
<think>

</think>

Answer:
```

令 $q=\mathrm{softmax}(\ell)$，其中 $\ell$ 是所有合法选项的字母对数概率。暂定提交 $\arg\max q$。本例 $q=(0.20,0.55,0.15,0.10)$，暂定 B。该分布只表示模型偏好，尚未经过正确率校准。

## 3. 联合 N

工具候选共用一次请求。原图排在附件最前面，后接成功调用返回图，附件号从 1 开始。N 看不到暂定答案、概率、Planner 的理由或此前评语。每项单独给等级，同分允许。缺项或无效项直接记 null。只使用 level 控制决策。

```text
<|im_start|>system
Evaluate the expected new evidence from each proposed tool action for the image question.
Compare the current views and observations with what this particular input and operation can reveal. Identify one unresolved fact and explain how the proposed action could help. Relevance alone is insufficient.
The first original_image_count attachments are the original question images, in order from img_0. Attachment positions start at 1. Image IDs start at 0.
The information array contains successful calls and their actual feedback in execution order. Tool images follow the originals. Attachment positions in information count from 1 across the entire request. Inspect the original and returned images with the source calls and text. An empty detection does not establish absence. A caller-supplied label or box is not independent visual evidence.

Score each unexecuted candidate against the same history. Do not assume another candidate runs. Ties are allowed. Apply the first matching rule.
0 = The check is unrelated, already resolved, purely decorative, or unusable before submission. Repeating the same observation without a new source or method adds nothing.
3 = The action can directly verify an unresolved fact that could change the answer. The target and input are suitable, such as reading still unclear text in a well-framed crop.
2 = The action supplies a necessary intermediate observation for a specific feasible next check. For example, locating a hard-to-find target enables a later detail crop. The action need not solve the whole question.
1 = A relevant recheck whose additional value is uncertain, such as a slightly different crop with no clear missing area. A tool name matching the question alone does not justify level 2 or 3.

Allow for later use of the result and reserve one step to submit the answer. Do not treat a requested label or similarity score as proof of the target's identity.
Return one JSON object with a reviews array. Include every candidate_id exactly once, unchanged. Each item must contain candidate_id, level, evaluation and suggestion.
In evaluation name the unresolved fact and likely gain, or explain why none remains. In suggestion give one actionable next step. Use one concise English sentence per field ending with a period, at most 18 words and 140 characters. Never claim a proposed result has occurred.<|im_end|>
<|im_start|>user
<|vision_start|><|image_pad|><|vision_end|><|vision_start|><|image_pad|><|vision_end|>
{"candidates":[{"call":{"args":{"image":"img_1"},"tool":"ocr"},"candidate_id":"0"},{"call":{"args":{"bbox_2d":[0.15,0.15,0.65,0.75],"image":"img_0"},"tool":"crop"},"candidate_id":"1"}],"information":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"observation":"Extracted text: ","step":1,"success":true},{"attachments":[2],"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"observation":"Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]","step":2,"success":true}],"original_image_count":1,"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP","remaining_action_rounds":18}<|im_end|>
<|im_start|>assistant
<think>

</think>
```

**Assistant 输出示例**

```json
{
  "reviews": [
    {
      "candidate_id": "0",
      "level": 3,
      "evaluation": "OCR on the isolated panel can resolve the unclear word.",
      "suggestion": "Compare the letters with the options."
    },
    {
      "candidate_id": "1",
      "level": 2,
      "evaluation": "The word may extend beyond the edge and a wider crop enables complete reading.",
      "suggestion": "Inspect both ends of the word."
    }
  ]
}
```

<details>
<summary>接口传入的完整输出 Schema</summary>

```json
{
  "type": "json_schema",
  "json_schema": {
    "name": "joint_evidence",
    "strict": true,
    "schema": {
      "type": "object",
      "properties": {
        "reviews": {
          "type": "array",
          "items": {
            "type": "object",
            "properties": {
              "candidate_id": {
                "type": "string",
                "enum": [
                  "0",
                  "1"
                ]
              },
              "level": {
                "type": "integer",
                "enum": [
                  0,
                  1,
                  2,
                  3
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
            },
            "required": [
              "candidate_id",
              "level",
              "evaluation",
              "suggestion"
            ],
            "additionalProperties": false
          },
          "minItems": 2,
          "maxItems": 2
        }
      },
      "required": [
        "reviews"
      ],
      "additionalProperties": false
    }
  }
}
```

</details>

## 4. 控制规则

选项数为 $K$，最高相对概率为 $p$。将均匀分布对应的不确定度归一为 1。

$$
u=\frac{1-p}{1-1/K},\qquad
u' = \begin{cases}\max(u,1/3)&\text{首轮}\\u&\text{之后}\end{cases}
$$

N 的 0、1、2、3 档分别使用权重 0、0.20、0.60、1.00。权重为顺序偏好，不作成功概率解释。工具优先级 $V_i=w_i u'$，仅 $V_i>0.15$ 的工具可进入选择。缺评不进排序。

- 0 档始终不通过。1 档只在 $u>0.75$ 时通过。
- 2 档首轮通过，之后需要 $u>0.25$。3 档首轮通过，之后需要 $u>0.15$。
- 无工具过线时，首轮、$u\ge 1/3$ 或存在缺评时请求 S。已用过补查机会或不足两步则直接提交。其他情况下直接提交当前概率最高的选项。
- 每次执行后都重新读取所有选项。达到最后一个预算位置时仅根据当前真实历史提交。

只对过线工具计算 $z_i$，在相同前缀下取规范动作后缀 token 的平均 logprob。选择 $z_i+\log w_i$ 最大的工具。同分取先入池项，单项跳过基础分计算。此处沿用 v3-lanes 的公共重算前缀，实际只传过线工具。

本例四个选项，$p=0.55$，$u=0.60$。OCR 和扩大裁剪分别得到 0.60 与 0.36，均过线。基础分为 −0.24、−0.32，最终为 −0.24 与约 −0.83。执行 OCR。

<details>
<summary>完整工具基础分输入 · OCR</summary>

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
{"evidence":{"evaluation":"The small word is unclear and OCR can read its letters.","level":3,"suggestion":"Check whether the text belongs to the panel."}}<|im_end|>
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
{"evidence":{"evaluation":"The panel remains unread after OCR and a crop enables targeted reading.","level":2,"suggestion":"Check the entire panel."}}<|im_end|>
<|im_start|>user
Propose one next action for the current image question as a JSON object with exactly two fields: "tool" and "args". Use one registered tool name with its execution arguments, or ReturnAnswer with {"answer":"<option letter>"}. Image arguments use the available img_N IDs. For a single proposal output only the JSON object. When a list is requested, use the requested outer delimiters.
Registered functions:
[{"description":"Extract text from an image. Returns empty if no text found.","name":"ocr","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"}},"required":["image"],"type":"object"}},{"description":"Localize objects and return their bounding boxes. Use this to get bbox for other region-based tools. Note: Cannot detect text labels or annotation markers (e.g., 'A', 'B', 'point 1') drawn on images.","name":"localize_objects","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"objects":{"description":"A list of object names to localize. e.g. ['dog', 'cat', 'person'].","items":{"type":"string"},"type":"array"}},"required":["image","objects"],"type":"object"}},{"description":"Zoom in on a region by cropping and upscaling. Use localize_objects first if bbox is unknown.","name":"zoom_in","parameters":{"properties":{"bbox_2d":{"description":"Bounding box [left, top, right, bottom], values between 0 and 1","items":{"type":"number"},"maxItems":4,"minItems":4,"type":"array"},"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"zoom_factor":{"description":"Zoom factor (must be > 1)","exclusiveMinimum":1.0,"type":"number"}},"required":["image","bbox_2d","zoom_factor"],"type":"object"}},{"description":"Calculate mathematical expressions. Supports basic arithmetic (+, -, *, /), exponentiation (**), and parentheses.","name":"calculator","parameters":{"properties":{"expression":{"description":"The mathematical expression to calculate","type":"string"}},"required":["expression"],"type":"object"}},{"description":"Crop a region from an image. Use localize_objects first if bbox is unknown.","name":"crop","parameters":{"properties":{"bbox_2d":{"description":"Bounding box as [left, top, right, bottom], values between 0 and 1","items":{"type":"number"},"maxItems":4,"minItems":4,"type":"array"},"image":{"description":"Image ID (e.g., 'img_0')","type":"string"}},"required":["image","bbox_2d"],"type":"object"}},{"description":"Draw bounding boxes and labels on an image. Each region is defined by normalized coordinates [x1, y1, x2, y2] where values are between 0 and 1. Use localize_objects first if bbox is unknown.","name":"visualize_regions","parameters":{"properties":{"color":{"description":"Color of the bounding boxes (default: 'yellow')","type":"string"},"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"regions":{"description":"List of regions to label, each with 'bbox_2d' and optional 'label'","items":{"properties":{"bbox_2d":{"description":"Normalized bounding box [x1, y1, x2, y2] where values are between 0 and 1","items":{"type":"number"},"maxItems":4,"minItems":4,"type":"array"},"label":{"description":"Optional label text for the region","type":"string"}},"required":["bbox_2d"],"type":"object"},"type":"array"},"width":{"description":"Width of the bounding box lines (default: 4)","type":"integer"}},"required":["image","regions"],"type":"object"}},{"description":"Estimate depth of a region. Smaller value = closer. Use localize_objects first if bbox is unknown.","name":"estimate_region_depth","parameters":{"properties":{"bbox_2d":{"description":"Bounding box [x1, y1, x2, y2] in normalized coordinates (0-1)","items":{"type":"number"},"maxItems":4,"minItems":4,"type":"array"},"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"mode":{"default":"mean","description":"Mode to compute depth: mean (average), min (closest), or max (farthest)","enum":["mean","min","max"],"type":"string"}},"required":["image","bbox_2d"],"type":"object"}},{"description":"Estimate depth of an object by text description. Smaller value = closer.","name":"estimate_object_depth","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"mode":{"default":"mean","description":"Mode to compute depth: mean (average), min (closest), or max (farthest)","enum":["mean","min","max"],"type":"string"},"object":{"description":"A short description of the object to get the depth from","type":"string"}},"required":["image","object"],"type":"object"}},{"description":"Compute similarity between one image and multiple images (image \u2192 images).","name":"get_image2images_similarity","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"other_images":{"description":"The other images to compare to the reference image","items":{"type":"string"},"type":"array"}},"required":["image","other_images"],"type":"object"}},{"description":"Compute similarity between one image and multiple texts (image \u2192 texts).","name":"get_image2texts_similarity","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"texts":{"description":"A list of texts to compare to the reference image","items":{"type":"string"},"type":"array"}},"required":["image","texts"],"type":"object"}},{"description":"Compute similarity between one text and multiple images (text \u2192 images).","name":"get_text2images_similarity","parameters":{"properties":{"images":{"description":"A list of images to compare to the reference text","items":{"type":"string"},"type":"array"},"text":{"description":"The reference text","type":"string"}},"required":["text","images"],"type":"object"}}]<|im_end|>
<|im_start|>user
Represent the next action as compact canonical JSON with sorted keys, using the original image tool name and execution arguments. For a final answer use ReturnAnswer and its answer argument. Omit explanation.<|im_end|>
<|im_start|>assistant
<think>

</think>

{"args":{"image":"img_1"},"tool":"ocr"}
```

</details>

## 5. 停止前复核 S

另一条分支沿用同一份历史和选项概率，假设所有方向都放弃。S 看原图、成功调用及其图片与文字、当前暂定答案、可用图像和工具契约。S 看不到置信度或旧评语。仅检查一个可操作的缺口，不重新选择字母。没有参考问答。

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
{"available_image_ids":["img_0","img_1"],"available_tools":[{"description":"Extract text from an image. Returns empty if no text found.","name":"ocr","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"}},"required":["image"],"type":"object"}},{"description":"Localize objects and return their bounding boxes. Use this to get bbox for other region-based tools. Note: Cannot detect text labels or annotation markers (e.g., 'A', 'B', 'point 1') drawn on images.","name":"localize_objects","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"objects":{"description":"A list of object names to localize. e.g. ['dog', 'cat', 'person'].","items":{"type":"string"},"type":"array"}},"required":["image","objects"],"type":"object"}},{"description":"Zoom in on a region by cropping and upscaling. Use localize_objects first if bbox is unknown.","name":"zoom_in","parameters":{"properties":{"bbox_2d":{"description":"Bounding box [left, top, right, bottom], values between 0 and 1","items":{"type":"number"},"maxItems":4,"minItems":4,"type":"array"},"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"zoom_factor":{"description":"Zoom factor (must be > 1)","exclusiveMinimum":1.0,"type":"number"}},"required":["image","bbox_2d","zoom_factor"],"type":"object"}},{"description":"Calculate mathematical expressions. Supports basic arithmetic (+, -, *, /), exponentiation (**), and parentheses.","name":"calculator","parameters":{"properties":{"expression":{"description":"The mathematical expression to calculate","type":"string"}},"required":["expression"],"type":"object"}},{"description":"Crop a region from an image. Use localize_objects first if bbox is unknown.","name":"crop","parameters":{"properties":{"bbox_2d":{"description":"Bounding box as [left, top, right, bottom], values between 0 and 1","items":{"type":"number"},"maxItems":4,"minItems":4,"type":"array"},"image":{"description":"Image ID (e.g., 'img_0')","type":"string"}},"required":["image","bbox_2d"],"type":"object"}},{"description":"Draw bounding boxes and labels on an image. Each region is defined by normalized coordinates [x1, y1, x2, y2] where values are between 0 and 1. Use localize_objects first if bbox is unknown.","name":"visualize_regions","parameters":{"properties":{"color":{"description":"Color of the bounding boxes (default: 'yellow')","type":"string"},"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"regions":{"description":"List of regions to label, each with 'bbox_2d' and optional 'label'","items":{"properties":{"bbox_2d":{"description":"Normalized bounding box [x1, y1, x2, y2] where values are between 0 and 1","items":{"type":"number"},"maxItems":4,"minItems":4,"type":"array"},"label":{"description":"Optional label text for the region","type":"string"}},"required":["bbox_2d"],"type":"object"},"type":"array"},"width":{"description":"Width of the bounding box lines (default: 4)","type":"integer"}},"required":["image","regions"],"type":"object"}},{"description":"Estimate depth of a region. Smaller value = closer. Use localize_objects first if bbox is unknown.","name":"estimate_region_depth","parameters":{"properties":{"bbox_2d":{"description":"Bounding box [x1, y1, x2, y2] in normalized coordinates (0-1)","items":{"type":"number"},"maxItems":4,"minItems":4,"type":"array"},"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"mode":{"default":"mean","description":"Mode to compute depth: mean (average), min (closest), or max (farthest)","enum":["mean","min","max"],"type":"string"}},"required":["image","bbox_2d"],"type":"object"}},{"description":"Estimate depth of an object by text description. Smaller value = closer.","name":"estimate_object_depth","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"mode":{"default":"mean","description":"Mode to compute depth: mean (average), min (closest), or max (farthest)","enum":["mean","min","max"],"type":"string"},"object":{"description":"A short description of the object to get the depth from","type":"string"}},"required":["image","object"],"type":"object"}},{"description":"Compute similarity between one image and multiple images (image \u2192 images).","name":"get_image2images_similarity","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"other_images":{"description":"The other images to compare to the reference image","items":{"type":"string"},"type":"array"}},"required":["image","other_images"],"type":"object"}},{"description":"Compute similarity between one image and multiple texts (image \u2192 texts).","name":"get_image2texts_similarity","parameters":{"properties":{"image":{"description":"Image ID (e.g., 'img_0')","type":"string"},"texts":{"description":"A list of texts to compare to the reference image","items":{"type":"string"},"type":"array"}},"required":["image","texts"],"type":"object"}},{"description":"Compute similarity between one text and multiple images (text \u2192 images).","name":"get_text2images_similarity","parameters":{"properties":{"images":{"description":"A list of images to compare to the reference text","items":{"type":"string"},"type":"array"},"text":{"description":"The reference text","type":"string"}},"required":["text","images"],"type":"object"}}],"candidates":[{"call":{"args":{"answer":"B"},"tool":"ReturnAnswer"},"candidate_id":"0"}],"information":[{"call":{"args":{"image":"img_0"},"tool":"ocr"},"group":1,"observation":"Extracted text: ","step":1,"success":true},{"attachments":[2],"call":{"args":{"bbox_2d":[0.2,0.2,0.6,0.7],"image":"img_0"},"tool":"crop"},"group":2,"observation":"Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]","step":2,"success":true}],"original_image_count":1,"question":"Which word is printed on the panel?\n\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP","remaining_action_rounds":18}<|im_end|>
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

<details>
<summary>接口传入的完整输出 Schema</summary>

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

</details>

允许直接提交的输出示例如下。复核格式失败记录 null 并保留暂定选项。

```json
{
  "check": false,
  "evaluation": "The complete word is visible in the image.",
  "gap": null,
  "tool": null
}
```

## 6. 只补查一次

若 S 要求补查，Planner 在原始上下文中收到评价、缺口和建议工具，T=0.5，约束为单个 JSON 工具。只检查工具契约与程序 G。通过后立即执行，不计算基础分，不再请求 N、G 或 S，不生成额外评语。未通过、输出无效或截断则保留暂定答案。可返回的服务错误写入历史，无法继续时进入一次独立兜底。补查占用原有工具预算，每题最多一次。

```text
<|im_start|>system
# Tools

You have access to the following functions:

<tools>
[11 fixed tool definitions]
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
{"evidence":{"evaluation":"The small word is unclear and OCR can read its letters.","level":3,"suggestion":"Check whether the text belongs to the panel."}}<|im_end|>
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
{"evidence":{"evaluation":"The panel remains unread after OCR and a crop enables targeted reading.","level":2,"suggestion":"Check the entire panel."}}<|im_end|>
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
<summary>接口传入的完整输出 Schema</summary>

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

补查的真实观察会进入下一轮。下一轮仍可以正常取证。已经补查过的题目不再进入 S 分支。
