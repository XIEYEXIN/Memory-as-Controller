# v3-Stop · 终答复核

原生提案 → 纯答案池先选暂定答案 → 视图核验 → 缺口判定 → 提交或补查一次

[本组变化 · 6. 纯答案池复核](#6-纯答案池复核)　工具池和混合池沿用原流程。

## 1. Planner 输入

消息顺序为 system → 原题与原图 → 已执行历史 → 前八步提示 → 本次补提或恢复提示。首轮没有历史。工具接口随请求单独传入，完整定义在文末。花括号表示动态内容。

### system

```text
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
All images are referenced with unique IDs (img_0, img_1, ...). When calling tools, use these IDs to specify which image to operate on.
```

### user · 原题与选项

```text
Available images: {image IDs}

{question}

(A) {choice A}
(B) {choice B}
(C) {choice C}
(D) {choice D}

Think step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.
```

文字之后按图片 ID 的顺序附上原图。下面的 question 指题干、选项和答题格式，不含图片。

```json
{
  "role": "user",
  "content": [
    {"type": "text", "text": "Available images: {image IDs}\n\n{question}"},
    {"type": "image_url", "image_url": {"url": "{image attachment img_0}"}}
  ]
}
```

## 2. 历史输入

只回填已选调用，assistant 正文留空。工具组按顺序回填所有工具结果及返回图片。

**assistant → tool → user · 有图片返回时的消息结构**

```json
[
  {
    "role": "assistant",
    "content": "",
    "tool_calls": [
      {
        "id": "call_0_0",
        "type": "function",
        "function": {"name": "crop", "arguments": "{\"bbox_2d\":[0.2,0.2,0.6,0.7],\"image\":\"img_0\"}"}
      }
    ]
  },
  {
    "role": "tool",
    "content": "Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]",
    "tool_call_id": "call_0_0"
  },
  {
    "role": "user",
    "content": [
      {"type": "text", "text": "img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]"},
      {"type": "image_url", "image_url": {"url": "{image attachment img_1}"}}
    ]
  }
]
```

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

### user · 最近两组已选工具的执行前短评

在每个已选组的最后一个真实结果及附件后临时加入该组短评。无评分恢复组占一个位置，不插入空短评。

```text
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"{one English sentence}","score":1,"suggestion":"{one English sentence}"},"evidence":{"evaluation":"{one English sentence}","score":1,"suggestion":"{one English sentence}"}}
```

## 3. 首提与五次补提

首提 T=0，后续 T=1。每次单独生成一条原生回复。合计最多六次，得到四个不同合法动作即停。已用工具步数小于八时，在每次请求中加入下面一条 user。第九步起省略。

```text
Action round {step+1}. During the first 8 action steps, prefer checking a visual detail that distinguishes the options. If the evidence already suffices, you may submit the answer in the requested format.
```

首提不追加其他指令。每次补提只在首提消息后追加对应的一条 user。末行是本轮已接受、尚未执行的动作数组，空池为 []。

### user · 补提 1 · 目标与缺失观察

```text
Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative. Find an executable check that could correct a mistaken target or reveal a missing observation.
{accepted actions as canonical JSON}
```

### user · 补提 2 · 视野与测量

```text
Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative. Try a different source region, measurement, or reading operation that would resolve a different uncertainty.
{accepted actions as canonical JSON}
```

### user · 补提 3 · 是否已有充分证据

```text
Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative. Consider whether the original or returned image already supports a final answer. Submit only a defensible option; otherwise seek another observation.
{accepted actions as canonical JSON}
```

### user · 补提 4 · 独立复核

```text
Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative. Try an independent way to check the most consequential visual claim.
{accepted actions as canonical JSON}
```

### user · 补提 5 · 其他路径

```text
Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative. Use the feedback to propose a useful route still absent from the pool.
{accepted actions as canonical JSON}
```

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

对每个候选使用同一图文历史。追加以下两条 user，再接一条未结束的 assistant。没有补提方向、其他候选或本轮解释。第一条中的函数列表取自文末各工具的 function 对象。最后一行只在前八步存在。

**user 1**

```text
Propose one next action for the current image question as a JSON object with exactly two fields: "tool" and "args". Use one registered tool name with its execution arguments, or ReturnAnswer with {"answer":"<option letter>"}. Image arguments use the available img_N IDs. For a single proposal output only the JSON object. When a list is requested, use the requested outer delimiters.
Registered functions:
{registered function objects as canonical JSON}
Action round {step+1}. During the first 8 action steps, prefer checking a visual detail that distinguishes the options. If the evidence already suffices, you may submit the answer in the requested format.
```

**user 2**

```text
Represent the next action as compact canonical JSON with sorted keys, using the original image tool name and execution arguments. For a final answer use ReturnAnswer and its answer argument. Omit explanation.
```

**assistant · 每次仅一个规范动作**

```json
{"args":{"image":"img_1"},"tool":"ocr"}
```

仅对动作后缀的真实 token 取平均对数概率，得到 $z_i$。只有一个候选时令 $z_i=0$。

## 5. 工具和答案评审

以下 N、G 用于工具。只有工具与答案混合时才对答案调用这里的 S。纯答案池直接进入第 6 节。

文字评审 T=0.1。以下输入用同一条已执行记录示意字段。information 展示成功调用，history 保留全部调用及错误。step 从 1 开始，group 为组首步号。候选 ID 从 0 开始。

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
  "question": "{question}",
  "visual_access": "Planner sees original and returned images. Evaluator sees text and image references.",
  "information": [
    {
      "step": 1,
      "group": 1,
      "call": {"tool": "crop", "args": {"image": "img_0", "bbox_2d": [0.2, 0.2, 0.6, 0.7]}},
      "observation": "Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]",
      "success": true
    }
  ],
  "remaining_action_rounds": 19,
  "candidates": [{"candidate_id": "0", "call": {"tool": "ocr", "args": {"image": "img_1"}}}]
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
  "question": "{question}",
  "visual_access": "Planner sees original and returned images. Evaluator sees text and image references.",
  "history": [
    {
      "step": 1,
      "group": 1,
      "call": {"tool": "crop", "args": {"image": "img_0", "bbox_2d": [0.2, 0.2, 0.6, 0.7]}},
      "observation": "Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]",
      "success": true
    }
  ],
  "prior_identical_steps": [],
  "candidates": [{"candidate_id": "0", "call": {"tool": "ocr", "args": {"image": "img_1"}}}]
}
```

### S · 每个终答候选单独评一次，仅混合池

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
  "question": "{question}",
  "visual_access": "Planner sees original and returned images. Evaluator sees text and image references.",
  "information": [
    {
      "step": 1,
      "group": 1,
      "call": {"tool": "crop", "args": {"image": "img_0", "bbox_2d": [0.2, 0.2, 0.6, 0.7]}},
      "observation": "Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]",
      "success": true
    }
  ],
  "candidates": [{"candidate_id": "1", "call": {"tool": "ReturnAnswer", "args": {"answer": "B"}}}]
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

## 6. 纯答案池复核

只有池中全是终答时进入。按基础分选暂定答案，不运行上一节的 S。若本题已用过额外取证或剩余不足两步，直接提交暂定答案。

### 局部视图核验

仅在已有适用局部图时使用最近一张。不传暂定答案、Planner 理由或旧评价。没有对应图时跳过，视图核验结果记 null。

**system**

```text
Inspect only the supplied view for the visual detail requested in the question. Mark visibility as clear, partial, absent, or unknown. Describe only what is directly visible in one short English sentence. If the question requires context outside this view, mark it partial or unknown. Do not choose an option. Return JSON with visibility and observation.
```

**user**

```json
{
  "role": "user",
  "content": [
    {"type": "text", "text": "{question and options}"},
    {"type": "image_url", "image_url": {"url": "{image attachment latest relevant crop}"}}
  ]
}
```

**输出 schema**

```json
{
  "type": "object",
  "required": ["visibility", "observation"],
  "properties": {
    "visibility": {"type": "string", "enum": ["clear", "partial", "absent", "unknown"]},
    "observation": {"type": "string"}
  },
  "additionalProperties": false
}
```

### 证据缺口判定

**system**

```text
Check whether a specific missing fact can still be tested with one available tool. The main agent has seen the original and returned images. Missing text alone cannot establish missing visual evidence. A partial view alone cannot invalidate an observation from another view.
Request a check only when the missing fact could change the answer and a specific feasible tool can test it. Otherwise allow submission. Never suggest a different option.
Return JSON with check (boolean), gap (one short English sentence or null), and tool (one registered name or null).
```

**user**

```json
{
  "question": "{question and options}",
  "provisional_answer": "B",
  "history": [
    {
      "step": 1,
      "group": 1,
      "call": {"tool": "crop", "args": {"image": "img_0", "bbox_2d": [0.2, 0.2, 0.6, 0.7]}},
      "observation": "Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]",
      "success": true
    }
  ],
  "view_review": {"visibility": "partial", "observation": "{one English sentence}"},
  "remaining_action_rounds": 19,
  "available_images": ["img_0", "img_1"],
  "available_tools": [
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
```

**输出 schema**

```json
{
  "type": "object",
  "required": ["check", "gap", "tool"],
  "properties": {
    "check": {"type": "boolean"},
    "gap": {"type": ["string", "null"]},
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

沿用本轮首提输入与工具定义，T=0.5，追加一条 user。

```text
Test the unresolved fact below using one native tool call. Use only available inputs. If no useful check is possible, return NO_ALTERNATIVE alone. Do not submit an answer.
Unresolved fact: {gap}
Suggested tool: {tool}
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

合法且 N=+1、G=+1 才执行。执行后回到下一轮。放弃、无效、缺分或不满足评分条件均提交原暂定答案。不允许复核模型更换字母。每题至多一次额外取证。

## 7. 决策与恢复

以下常规分支只用于空池、工具池或混合池。

工具取可用 N、G 的算术平均作为 $F_i$。终答取 $F_i=S_i$。所有适用分数都缺失时排序贡献为 0，记录仍为 null。选择 $z_i+2F_i$ 最大的一项，同分保留先提出的候选。

空池或全池每个适用评分都有效且为最低档时，恢复一次。最低档为 −1。缺分不当作最低档。保留首提的完整输入，T=0.5，追加以下 user。

```text
Review the unexecuted proposals, fallible evaluations and validation errors below. Give one original MuSE reply: issue a native tool call or submit your answer in the requested Answer: format. Use only actual observations.
{recovery packet as canonical JSON}
```

**恢复输入 · 全负工具池示例**

```json
{
  "trigger": "all_applicable_negative",
  "candidates": [{"tool": "ocr", "args": {"image": "img_1"}}],
  "grades": [
    {
      "evidence": {"score": -1, "evaluation": "{one English sentence}", "suggestion": "{one English sentence}"},
      "consistency": {"score": -1, "evaluation": "{one English sentence}", "suggestion": "{one English sentence}"}
    }
  ],
  "validation": ["duplicate"]
}
```

**恢复输入 · 空池示例**

```json
{
  "trigger": "no_legal_candidates",
  "candidates": [],
  "grades": [],
  "validation": ["{validation error}"]
}
```

候选和评价按位置对齐，答案的评价键为 sufficiency。恢复输出是第 3 节的原生工具调用、工具组或独立终答。合法回复直接采用，不重评、不递归。无有效恢复动作时记失败。

## 8. 执行与预算兜底

只执行选中项。终答直接提交。工具执行后把真实结果写入第 2 节的历史，继续下一轮。工具步数达到 20 步后，单独用原题和原图作答，不附历史或工具。

**system**

```text
Answer the image question using the supplied original images. Follow the response format in the question.
```

**user · 文字后附原图**

```text
Available images: {image IDs}

{question}

(A) {choice A}
(B) {choice B}
(C) {choice C}
(D) {choice D}

Think step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer.
```

**assistant · 末行**

```text
Answer: B
```

## 工具定义

主 Agent 和恢复请求使用这 11 个原生函数。OCR 子模型的识别提示为以下文字。

```text
OCR:
```

<details>
<summary>展开全部 11 个工具的输入 schema</summary>

```json
[
  {
    "type": "function",
    "function": {
      "name": "ocr",
      "description": "Extract text from an image. Returns empty if no text found.",
      "parameters": {
        "type": "object",
        "properties": {"image": {"type": "string", "description": "Image ID (e.g., 'img_0')"}},
        "required": ["image"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "localize_objects",
      "description": "Localize objects and return their bounding boxes. Use this to get bbox for other region-based tools. Note: Cannot detect text labels or annotation markers (e.g., 'A', 'B', 'point 1') drawn on images.",
      "parameters": {
        "type": "object",
        "properties": {
          "image": {"type": "string", "description": "Image ID (e.g., 'img_0')"},
          "objects": {
            "type": "array",
            "items": {"type": "string"},
            "description": "A list of object names to localize. e.g. ['dog', 'cat', 'person']."
          }
        },
        "required": ["image", "objects"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "zoom_in",
      "description": "Zoom in on a region by cropping and upscaling. Use localize_objects first if bbox is unknown.",
      "parameters": {
        "type": "object",
        "properties": {
          "image": {"type": "string", "description": "Image ID (e.g., 'img_0')"},
          "bbox_2d": {
            "type": "array",
            "items": {"type": "number"},
            "minItems": 4,
            "maxItems": 4,
            "description": "Bounding box [left, top, right, bottom], values between 0 and 1"
          },
          "zoom_factor": {"type": "number", "description": "Zoom factor (must be > 1)", "exclusiveMinimum": 1.0}
        },
        "required": ["image", "bbox_2d", "zoom_factor"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "calculator",
      "description": "Calculate mathematical expressions. Supports basic arithmetic (+, -, *, /), exponentiation (**), and parentheses.",
      "parameters": {
        "type": "object",
        "properties": {"expression": {"type": "string", "description": "The mathematical expression to calculate"}},
        "required": ["expression"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "crop",
      "description": "Crop a region from an image. Use localize_objects first if bbox is unknown.",
      "parameters": {
        "type": "object",
        "properties": {
          "image": {"type": "string", "description": "Image ID (e.g., 'img_0')"},
          "bbox_2d": {
            "type": "array",
            "items": {"type": "number"},
            "minItems": 4,
            "maxItems": 4,
            "description": "Bounding box as [left, top, right, bottom], values between 0 and 1"
          }
        },
        "required": ["image", "bbox_2d"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "visualize_regions",
      "description": "Draw bounding boxes and labels on an image. Each region is defined by normalized coordinates [x1, y1, x2, y2] where values are between 0 and 1. Use localize_objects first if bbox is unknown.",
      "parameters": {
        "type": "object",
        "properties": {
          "image": {"type": "string", "description": "Image ID (e.g., 'img_0')"},
          "regions": {
            "type": "array",
            "description": "List of regions to label, each with 'bbox_2d' and optional 'label'",
            "items": {
              "type": "object",
              "properties": {
                "bbox_2d": {
                  "type": "array",
                  "description": "Normalized bounding box [x1, y1, x2, y2] where values are between 0 and 1",
                  "items": {"type": "number"},
                  "minItems": 4,
                  "maxItems": 4
                },
                "label": {"type": "string", "description": "Optional label text for the region"}
              },
              "required": ["bbox_2d"]
            }
          },
          "color": {"type": "string", "description": "Color of the bounding boxes (default: 'yellow')"},
          "width": {"type": "integer", "description": "Width of the bounding box lines (default: 4)"}
        },
        "required": ["image", "regions"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "estimate_region_depth",
      "description": "Estimate depth of a region. Smaller value = closer. Use localize_objects first if bbox is unknown.",
      "parameters": {
        "type": "object",
        "properties": {
          "image": {"type": "string", "description": "Image ID (e.g., 'img_0')"},
          "bbox_2d": {
            "type": "array",
            "items": {"type": "number"},
            "minItems": 4,
            "maxItems": 4,
            "description": "Bounding box [x1, y1, x2, y2] in normalized coordinates (0-1)"
          },
          "mode": {
            "type": "string",
            "enum": ["mean", "min", "max"],
            "description": "Mode to compute depth: mean (average), min (closest), or max (farthest)",
            "default": "mean"
          }
        },
        "required": ["image", "bbox_2d"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "estimate_object_depth",
      "description": "Estimate depth of an object by text description. Smaller value = closer.",
      "parameters": {
        "type": "object",
        "properties": {
          "image": {"type": "string", "description": "Image ID (e.g., 'img_0')"},
          "object": {"type": "string", "description": "A short description of the object to get the depth from"},
          "mode": {
            "type": "string",
            "enum": ["mean", "min", "max"],
            "description": "Mode to compute depth: mean (average), min (closest), or max (farthest)",
            "default": "mean"
          }
        },
        "required": ["image", "object"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "get_image2images_similarity",
      "description": "Compute similarity between one image and multiple images (image → images).",
      "parameters": {
        "type": "object",
        "properties": {
          "image": {"type": "string", "description": "Image ID (e.g., 'img_0')"},
          "other_images": {
            "type": "array",
            "items": {"type": "string"},
            "description": "The other images to compare to the reference image"
          }
        },
        "required": ["image", "other_images"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "get_image2texts_similarity",
      "description": "Compute similarity between one image and multiple texts (image → texts).",
      "parameters": {
        "type": "object",
        "properties": {
          "image": {"type": "string", "description": "Image ID (e.g., 'img_0')"},
          "texts": {
            "type": "array",
            "items": {"type": "string"},
            "description": "A list of texts to compare to the reference image"
          }
        },
        "required": ["image", "texts"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "get_text2images_similarity",
      "description": "Compute similarity between one text and multiple images (text → images).",
      "parameters": {
        "type": "object",
        "properties": {
          "text": {"type": "string", "description": "The reference text"},
          "images": {
            "type": "array",
            "items": {"type": "string"},
            "description": "A list of images to compare to the reference text"
          }
        },
        "required": ["text", "images"]
      }
    }
  }
]
```

</details>
