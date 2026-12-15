# ReAct · 每轮一个 JSON 动作

工具说明 → 问题与图片 → 全部已执行动作、文字说明、工具返回和系统反馈 → 本轮格式要求。

同一轮只能调用一个工具或提交一个选项。可以在工具调用前说明目的。动作必须是最后一行的单个 JSON 对象。工具的参数内仍可包含坐标数组或目标列表。以下为一轮完整输入，图片以视觉标记展示，历史为演示内容。

## 第三轮输入

```text
<|im_start|>system
# Tools

You have access to the following functions:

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
{"tool":"ocr","args":{"image":"img_0"}}<|im_end|>
<|im_start|>user
<tool_response>
Extracted text:
</tool_response><|im_end|>
<|im_start|>assistant
I will isolate the panel to inspect its lettering.
{"tool":"crop","args":{"image":"img_0","bbox_2d":[0.2,0.2,0.6,0.7]}}<|im_end|>
<|im_start|>user
<tool_response>
Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]
</tool_response><|im_end|>
<|im_start|>user
<|vision_start|><|image_pad|><|vision_end|>
img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]<|im_end|>
<|im_start|>user
## Response format

Think step-by-step to analyze the question.
Choose exactly one action this turn: call one tool OR submit one answer.
End your response with one JSON object on its own line. Use exactly two fields: "tool" and "args".

1. Call one tool
You may briefly explain what you want to check before the JSON object.
Use one registered tool name and its required arguments. Use only available image IDs.
{"tool":"<tool name>","args":{"<parameter>":"<value>"}}
Use the types in the tool definition. Wait for the result before choosing another action.

2. Submit one answer
When the evidence is sufficient, replace <letter> with one uppercase option letter from the question.
{"tool":"ReturnAnswer","args":{"answer":"<letter>"}}

Do not combine a tool call with an answer. Do not use action lists, XML tags or Markdown fences. Write nothing after the JSON object.<|im_end|>
<|im_start|>assistant
<think>

</think>
```

## 可选输出一 · 调用工具

```text
I will read the lettering on the cropped panel.
{"tool":"ocr","args":{"image":"img_1"}}
```

只执行这一项，等返回后再决定下一轮。省略调用理由时直接输出最后一行。

## 可选输出二 · 提交答案

```json
{"tool":"ReturnAnswer","args":{"answer":"B"}}
```

程序校验选项后结束。B 仅用于演示。多动作、混合提交、未知工具、格式不合法或选项越界均不执行，计一次失败并追加以下反馈。

```text
The previous action failed validation. No tool was executed and no answer was submitted. Return exactly one valid JSON action for this turn.
```

生成截断沿用专门的失败反馈。20 步耗尽仍调用独立的 Fresh no-tool，使用原题、原图与同种子的 no-tool 解码设置。
