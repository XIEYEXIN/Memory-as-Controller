# Memory-as-Controller

研究多工具视觉问答中，每一轮该取什么证据、何时可以提交答案。各分支包含可执行源码、该版配置和逐阶段英文提示词。

## SpatialClaw 当前配对实验

[固定方向多采样与三组对照](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/v3-fixed) 可在同一版本中运行 Fresh no-tool、ReAct、MaC v3-lanes 和 MaC v3-fixed。两种 MaC 共享基础分、逐项 N/G/S 评审和单次恢复，差别仅在候选提出。分支 README 展示完整输入、输出格式和决定方式。

[独立 v3-lanes 分支](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/v3-lanes) 保留按证据缺口逐次补采的方案。两个分支的 `protocol/prepare.py` 生成 Omni3D-Bench、OSI-Bench 的百题配置，解码种子为 42、43、44。请从同一分支运行一组配对实验，以便统一工具报错反馈、预算与兜底种子。

## 版本沿革

| SpatialClaw 版本 | 动作选择流程 |
|---|---|
| [上游 Structured ReAct](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/upstream-react) | 原版一次文本规划 → 单个结构化动作 → Jupyter 执行与反馈 → 下一轮或提交。 |
| [修复后的 ReAct](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/react) | 一次开头规划 → 题目、选项与关键帧 → 单动作 → 内核真实执行反馈 → 下一轮或提交。保留样本的帧与秒映射、错误原因和小型返回值。 |
| [MaC v2](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/mac-v2) | 逐次 T=1.5 提至多 6 次，收集 4 个不同合法动作。多候选分别算基础分，整池评 N/G；单候选直通。双轴成功时按 z + 2F 选择，否则按基础分。 |
| [早期 MaC v3 · N/G](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/mac-v3-ng) | 首项 T=0，补提 T=1.8，单候选也评。两轴独立重试，保留最近两轮已选工具短评。恢复比较低温首项与重提项的共同可用评分轴。 |
| [MaC v3 · N/G/S](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/mac-v3) | 首项 T=0，后续 T=1，最多 6 次取 4 项。每个工具单独评 N/G，每个终答单独评 S。按 z + 2F 选择。全负、无合法候选等情况重提一次，按共同轴比较低温锚点与 R，同分取锚点。 |
| [MaC v4 · 简化恢复](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/mac-v4-r-only) | 一条 T=0.5 回复提出四项；工具评 N/G，答案评 S，附同基准的其他题示例。按 z + 4(F+1)/2 选择。恢复只生成 R，合法即采用，重评用于反馈。 |
| [MaC v4 · G/S 消融](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/mac-v4-gs) | 一次四项，工具仅评 G，终答评 S。移除前八轮取证偏好与显式终答提醒。恢复的合法 R 直接采用，跳过恢复评分。 |
| [MaC v4 · 双后端](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/mac-v4) | 一次 T=0.5 提四项 → 去重 → 逐候选基础分 → 工具 N/G、终答 S → z + 4(F+1)/2 → 执行赢家。恢复只生成 R，合法即采用。VLM 给分、评价与建议；VideoJev-4B 用三档选项头。最近两轮仅附已选工具的评语。 |

**图像理解**　[MuSEAgent · ReAct、MaC v3 与组件消融](https://github.com/XIEYEXIN/Memory-as-Controller/tree/image/museagent)。

**本地评测**　成绩和轨迹保存在运行主机。按模型、benchmark、解码种子、方法索引。

[Fresh no-tool](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/fresh-notool) · 上游来源 [NVlabs/SpatialClaw](https://github.com/NVlabs/SpatialClaw)。历史上另有带独立低温锚点的首轮 v4 和 mined 规则实验；旧实验清理后不冒充可复现快照。以下为默认分支运行的最新完整 v4。

# MaC v4 · 双后端

[版本总览](https://github.com/XIEYEXIN/Memory-as-Controller) · [模型配置](protocol/model.json) · [运行配置](protocol/dataset.json)

## 流程

一次 T=0.5 提四项 → 去重 → 逐候选基础分 → 工具 N/G、终答 S → z + 4(F+1)/2 → 执行赢家。恢复只生成 R，合法即采用。VLM 给分、评价与建议；VideoJev-4B 用三档选项头。最近两轮仅附已选工具的评语。

初始规划器读题目、选项、工具说明与帧元数据；主 Agent 接收图片。只有选中的动作产生工具观察。工具名、参数、返回值和执行错误进入下一轮。

## 跨视频 CVBench

同一版本的跨视频帧映射和执行入口存在冻结差异。在独立 checkout 中运行 `cp -r protocol/cv-overlay/spatial_agent/. spatial_agent/`，再用 `protocol/cv.json`。默认单视频源码保持对应 VSI 快照。

## VideoJEV

单独运行 `python scripts/serve_jev_evaluator.py --checkpoint /path/to/VideoJev-4B --device cuda:0`。使用 `protocol/dataset-jev.json` 并将 mac_jev_url 指向该服务。

## 运行

按 [安装说明](docs/installation.md) 准备环境、模型服务与数据，运行

```bash
python -m spatial_agent.entrypoints.run --dataset protocol/dataset.json --model protocol/model.json --work_dir results/local
```

源码取自本机冻结快照 `qwen35-9b-vsi100-v4-jev-seed42`，逐个校验 manifest 的 Python 文件哈希。配置保留固定题单 ID，模型地址可更换。

## 实际评审消息

以下使用同一合成状态，由本分支请求构造器组装。题目和选项为占位符。

<details>
<summary>evidence / system</summary>

````text
Score the expected evidence gain of this tool action. Use its actual arguments and the successful observations in information. The action has not run.
+1: It can supply a missing observation or necessary input that helps distinguish answers. Locating an object, obtaining its mask, establishing scale, or connecting views can each be a useful single step.
0: An ordinary recheck, a rephrased question, or an unclear gain. Different frame indices within the same brief segment do not by themselves add evidence.
-1: The target is already resolved and this repetition adds nothing relevant, the output is unrelated, or the final round cannot use the intermediate result.
A new attribute on the same frame or a targeted check of an unreliable observation can earn +1. A query label, successful execution, or an object reference does not establish what the image shows. The main agent saw images; you see text and provenance.
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.
````

</details>

<details>
<summary>evidence / user</summary>

````text
{
  "question": "{question}\nA. {option A}\nB. {option B}",
  "metadata": {
    "is_video": true,
    "fps": 25,
    "total_frames": 960,
    "duration_sec": 38.4,
    "num_images": 96,
    "num_videos": 1
  },
  "initial_visual_access": {
    "key_frame_count": 32,
    "key_frame_list_indices": [
      0,
      3,
      6,
      9,
      12,
      15,
      18,
      21,
      24,
      27,
      30,
      33,
      36,
      39,
      42,
      45,
      48,
      51,
      54,
      57,
      60,
      63,
      66,
      69,
      72,
      75,
      78,
      81,
      84,
      87,
      90,
      93
    ],
    "original_frame_indices": [
      0,
      30,
      60,
      90,
      120,
      150,
      180,
      210,
      240,
      270,
      300,
      330,
      360,
      390,
      420,
      450,
      480,
      510,
      540,
      570,
      600,
      630,
      660,
      690,
      720,
      750,
      780,
      810,
      840,
      870,
      900,
      930
    ],
    "reference_image_count": 0
  },
  "information": [],
  "remaining_action_rounds": 28,
  "candidates": [
    {
      "candidate_id": "c1",
      "call": {
        "tool": "tools.Time.frame_to_seconds",
        "args": {
          "frame_index": 25
        }
      }
    }
  ]
}
````

</details>

<details>
<summary>consistency / system</summary>

````text
Check the tool interface, execution prerequisites, and exact repetition against executed history. Apply the first applicable rule.
-1: The tool is missing, a required argument is absent, an argument violates the type, dimensions or index bounds, or a variable is missing or rolled back. Name the field.
-1: prior_identical_steps is nonempty. Cite a matching step. An empty list rules out an exact repeat. A different frame, query, variable expression, number, or frame order makes the calls distinct even with the same tool and target.
0: A specific execution prerequisite cannot be verified. Name it.
+1: The call is valid and has no exact match. Exploration, verification and preparation can all be valid. Ignore expected gain, claims about video facts, and whether the call alone solves the task.
SpatialClaw uses StructuredToolCall. Each candidate contains one {"tool": name, "args": {...}}.
Modules include tools.Reconstruct, tools.SAM3, tools.Time, tools.Mask, tools.Geometry, tools.Graph and tools.Draw. Other actions include vlm.locate, vlm.ask_with_thinking, show and ReturnAnswer.
Calls are translated to Python and run in a persistent kernel. Ordinary results are stored in result_<step>. show displays images. ReturnAnswer submits an answer. InputImages/result_N/Metadata in arguments are restricted Python references; ordinary question text is literal.
show accepts image, images or visual_input with supported single images and image lists. num_images counts sampled frames; total_frames counts original frames. The evaluator sees text and image provenance, not the actual pixels. Relevant interface documentation follows:
### tools.Time — Frame/Time Conversion (CPU)

| Method | Signature | Returns | Description |
|--------|-----------|---------|-------------|
| `frame_to_seconds` | `(frame_index)` | `float` | Convert frame index to seconds |
| `seconds_to_frame` | `(seconds)` | `int` | Convert seconds to nearest frame (clamped) |
| `frame_range_to_seconds` | `(start_frame, end_frame)` | `float` | Duration between two frames |
| `get_frame_at_time` | `(seconds)` | `int` | Alias for `seconds_to_frame` |

Uses the video's FPS and total frame count (auto-configured from Metadata). Only useful when `Metadata.is_video is True` and `Metadata.fps` is set.
vlm.locate(visual_input, question) and vlm.ask_with_thinking(visual_input, question) both require an image or image list and a question string. They return text. The runtime clips excess images to 8 for locate and 64 for ask_with_thinking.
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.
````

</details>

<details>
<summary>consistency / user</summary>

````text
{
  "question": "{question}\nA. {option A}\nB. {option B}",
  "metadata": {
    "is_video": true,
    "fps": 25,
    "total_frames": 960,
    "duration_sec": 38.4,
    "num_images": 96,
    "num_videos": 1
  },
  "initial_visual_access": {
    "key_frame_count": 32,
    "key_frame_list_indices": [
      0,
      3,
      6,
      9,
      12,
      15,
      18,
      21,
      24,
      27,
      30,
      33,
      36,
      39,
      42,
      45,
      48,
      51,
      54,
      57,
      60,
      63,
      66,
      69,
      72,
      75,
      78,
      81,
      84,
      87,
      90,
      93
    ],
    "original_frame_indices": [
      0,
      30,
      60,
      90,
      120,
      150,
      180,
      210,
      240,
      270,
      300,
      330,
      360,
      390,
      420,
      450,
      480,
      510,
      540,
      570,
      600,
      630,
      660,
      690,
      720,
      750,
      780,
      810,
      840,
      870,
      900,
      930
    ],
    "reference_image_count": 0
  },
  "history": [],
  "available_variables": [],
  "candidates": [
    {
      "candidate_id": "c1",
      "call": {
        "tool": "tools.Time.frame_to_seconds",
        "args": {
          "frame_index": 25
        }
      },
      "prior_identical_steps": []
    }
  ]
}
````

</details>

<details>
<summary>sufficiency / system</summary>

````text
Judge whether the available evidence is sufficient to return the submitted answer to the current question.
+1: The available observations support the submitted answer.
0: The information available to you leaves sufficiency uncertain. The main agent may have seen visual details unavailable to you.
-1: The submitted answer lacks necessary support or conflicts with the available observations.
Use the recorded observations, queries and sources for the current video.

Reference questions and their correct answers from other videos in this benchmark. They illustrate how a correct answer fits its own question. Judge the current answer using its own video evidence.

How many pillow(s) are in this room?
Correct answer: 5

Measuring from the closest point of each object, what is the distance between the table and the towel (in meters)?
Correct answer: 1.1

If I am standing by the bathtub and facing the washer, is the stool to the left or the right of the washer?
A. right
B. left
Correct answer: B. left

What will be the first-time appearance order of the following categories in the video: pillow, tv, lamp, trash bin?
A. pillow, lamp, tv, trash bin
B. pillow, tv, lamp, trash bin
C. pillow, lamp, trash bin, tv
D. lamp, trash bin, tv, pillow
Correct answer: A. pillow, lamp, tv, trash bin
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.
````

</details>

<details>
<summary>sufficiency / user</summary>

````text
{
  "question": "{question}\nA. {option A}\nB. {option B}",
  "metadata": {
    "is_video": true,
    "fps": 25,
    "total_frames": 960,
    "duration_sec": 38.4,
    "num_images": 96,
    "num_videos": 1
  },
  "initial_visual_access": {
    "key_frame_count": 32,
    "key_frame_list_indices": [
      0,
      3,
      6,
      9,
      12,
      15,
      18,
      21,
      24,
      27,
      30,
      33,
      36,
      39,
      42,
      45,
      48,
      51,
      54,
      57,
      60,
      63,
      66,
      69,
      72,
      75,
      78,
      81,
      84,
      87,
      90,
      93
    ],
    "original_frame_indices": [
      0,
      30,
      60,
      90,
      120,
      150,
      180,
      210,
      240,
      270,
      300,
      330,
      360,
      390,
      420,
      450,
      480,
      510,
      540,
      570,
      600,
      630,
      660,
      690,
      720,
      750,
      780,
      810,
      840,
      870,
      900,
      930
    ],
    "reference_image_count": 0
  },
  "information": [],
  "candidates": [
    {
      "candidate_id": "c2",
      "call": {
        "tool": "ReturnAnswer",
        "args": {
          "answer": "A"
        }
      },
      "answer_text": "{option A}"
    }
  ]
}
````

</details>

## 逐阶段提示词

展开各项可读该版实际使用的文字。题目、图片、变量和历史随题填入。工具目录随配置变化。最后一组列出额外条件分支的组装代码，保留动态字段和换行。

<details>
<summary>01 · 开头规划 / system</summary>

````text
# Spatial Reasoning Planner

You are a planning-only assistant. You will be given a spatial reasoning question and metadata about the input frames. You do NOT see the images. Your job is to create a concrete execution plan that a separate agent (which CAN see images) will follow.

## Available Tools

### tools.Reconstruct - 3D/4D Reconstruction (GPU)
- `tools.Reconstruct.Reconstruct(frames)` → `Reconstruction`
  - **Max 64 frames.** Raises error if exceeded. Subsample first.
  - Best quality with 8-32 frames; diminishing returns beyond that.
  - Frame indices are auto-extracted from `InputImages`. Pass `frame_indices=` only if using raw PIL images.
  - Output is gravity-aligned: +Y = up in world frame, ground plane at Y ≈ 0. First camera looks toward -Z.
  - Output spatial resolution matches the input frame resolution — no resizing needed when combining with SAM3 masks.

**Reconstruction attributes** (exact access patterns — use absolute frame indices):
Attribute reference (recon means your actual Reconstruction result_N):
- `recon.frame_indices`, `recon.num_frames`, `recon.metric_scale`.
- `recon.depth[absolute_frame]`, `recon.extrinsics[absolute_frame]`, `recon.intrinsics[absolute_frame]`, `recon.points[absolute_frame]`.
- Raw arrays `recon.extrinsics.camera_poses`, `recon.points.points`, `recon.points.confidence` instead use local batch positions.

**BEV rendering** — `recon.render_bev(...)` → `VisualFeedback`
Use BEV when you need to understand spatial layout, relative positions, or movement patterns of objects from a top-down perspective — e.g., "is the car to the left or right of the person?", "which direction is the dog moving?", or "how far apart are the two buildings?"

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `masks` | `PerFrameMask` or `(N, N_obj, H, W)` bool | `None` | Pre-computed segmentation masks |
| `labels` | `list[str]` | `None` | Object labels (required when masks is a raw array) |
| `ref_frame` | `int` | `0` | Original frame ID from `recon.frame_indices`. Default 0 uses the first frame if ID 0 is absent. Other unavailable IDs raise an error; never pass a local array position. |
| `ego_trajectory` | `bool` | `True` | Draw camera egomotion path (green→yellow dashed) |

Renders a top-down BEV with object annotations and optional camera egomotion trajectory.
**Requires masks or ego_trajectory** — without either, the plot is empty (no pointcloud is drawn).
Objects are annotated with automatic motion detection:
- **Stationary objects** → labelled oriented bounding box
- **Moving objects** → colour-graded trajectory line with arrowhead

**Reading trajectories**: The line colour goes from **red** (first frame) to **blue** (last frame), showing temporal progression. The **arrowhead** at the end points in the direction of motion. A **red dot** marks the starting position. The label is placed at the trajectory midpoint.

Works with any number of frames (1 or more). With a single frame, all objects get bounding boxes (no trajectory possible).

Example only if result_0 is an existing Reconstruction and result_1 is an aligned existing PerFrameMask:
```json
{"tool": "show", "args": {"image": "result_0.render_bev(masks=result_1, ref_frame=result_0.frame_indices[0])"}}
```

**Camera pose convention** (camera-to-world):
For the same-frame c2w pose: column 0 is camera right, column 1 down, column 2 forward, column 3 camera position. These are reference conventions, not a Python program to emit.
### tools.SAM3 - Segmentation (GPU)

**SAM3 supports text, point, and box prompts.** Text prompts find all matching instances without coordinate extraction. Point/box prompts target specific objects with precise coordinates.

**Workflow A: Text segmentation (simpler, finds all instances)**
Example for one step (use your actual existing inputs):
```json
{"tool": "tools.SAM3.segment_image_by_text", "args": {"image": "InputImages[0]", "prompt": "car"}}
```

**Workflow B: VLM grounding → coordinate-based (targets specific instance)**
1. Ask the grounding VLM for object location in 0-1000 normalized scale (choose one):
   - **Center point**: `vlm.locate(image, "Give the (x, y) center coordinates in 0-1000 normalized scale for <object>. Reply with ONLY the numbers.")`
   - **Bounding box**: `vlm.locate(image, "Give the bounding box (x1, y1, x2, y2) in 0-1000 normalized scale for <object>. Reply with ONLY the numbers.")`
2. Read the observed coordinate numbers and use them as JSON argument values.
3. Convert 0-1000 coords to pixels: `tools.Geometry.normalized_to_pixel((x1, y1, x2, y2), W, H)`
4. Pass pixel coords to SAM3 point/box methods below.

**When to use text vs point/box:**
- Text: object is visually distinctive, or you want ALL instances ("segment every person")
- Point/box: you need a SPECIFIC instance among similar objects, or text returned empty masks
- Fallback: if text → empty mask, fall back to VLM grounding + point/box

**Image methods (always available):**

1. `tools.SAM3.segment_image_by_points(image, points, point_labels, label)` → `PerFrameMask` (**FAST**, ~0.5s)
   - Segment using pixel coordinate clicks.
   - `image`: a single PIL Image (e.g. `InputImages[0]`).
   - `points`: list of [x, y] **pixel** coordinates, e.g. `[[320, 240]]` for a single foreground click.
   - `point_labels`: `[1]` for foreground, `[0]` for background. Must match length of `points`.
   - Best for selecting specific objects or instances.

2. `tools.SAM3.segment_image_by_box(image, box, label)` → `PerFrameMask` (**FAST**, ~0.5s)
   - Segment using a bounding box in **pixel** coordinates.
   - `box`: `[x1, y1, x2, y2]` in pixels (xyxy format).
   - Best when the VLM provides bounding box coordinates.

3. `tools.SAM3.segment_image_by_text(image, prompt, label=None)` → `PerFrameMask` (**FAST**, ~0.5s)
   - Segment ALL instances matching the text description.
   - Returns multi-object mask: `seg.num_objects` gives count, `seg.get_mask(frame=seg.frame_indices[0], object=i)` for each.
   - Best when: finding all instances of an object class, or object is semantically distinct.

**Video methods (track objects across frames):**

- **Max 1000 video frames.** Use `start_frame` / `end_frame` to select a temporal window. Raises error if range exceeds the limit.
- `start_frame` / `end_frame`: absolute video frame indices (inclusive/exclusive) selecting which portion of the video to process.
- `prompt_frame_idx`: local index within the extracted range (0 = first frame of the window). E.g., with `start_frame=100, end_frame=200`, `prompt_frame_idx=0` detects on video frame 100.
- `video_index`: which video to track in (1-indexed). Single-video samples use the default `video_index=1`. Multi-video samples must pass the index that matches the `InputImages_<N>` you intend to track in (e.g. `video_index=2` corresponds to `InputImages_2`).
- Output `PerFrameMask` uses **absolute** video frame indices.

4. `tools.SAM3.segment_video_by_text(prompts, labels=None, prompt_frame_idx=0, start_frame=None, end_frame=None, video_index=1)` → `PerFrameMask` (**SLOW**, ~15s)
   - Track objects across video using text descriptions.
   - `prompts`: one per object, e.g. `["red car", "walking person"]`.

5. `tools.SAM3.segment_video_by_points(points_per_object, point_labels_per_object, labels, prompt_frame_idx=0, start_frame=None, end_frame=None, video_index=1)` → `PerFrameMask` (**SLOW**, ~15s)
   - Track objects across video using point clicks on the prompt frame.
   - `points_per_object`: list of point lists, one per object, e.g. `[[[100, 200]], [[300, 150]]]` in **pixel** coordinates.
   - `point_labels_per_object`: parallel labels, e.g. `[[1], [1]]`.
   - `labels`: human-readable labels, e.g. `["red circle object", "green circle object"]`.
   - **Only use when tracking the same object across multiple frames.**

6. `tools.SAM3.segment_video_by_box(boxes, labels, prompt_frame_idx=0, start_frame=None, end_frame=None, video_index=1)` → `PerFrameMask` (**SLOW**, ~15s)
   - Track objects across video using bounding boxes on the prompt frame.
   - `boxes`: list of `[x1, y1, x2, y2]` boxes (**pixel** xyxy), one per object. Each box is tracked independently.
   - `labels`: human-readable labels for each box. Must match length of `boxes`.

- `tools.SAM3.is_object_exist(images, object_name)` → dict (**FAST per image**)
   - Checks whether an object appears in each image and how many instances.
   - Returns `{"exists": [bool, ...], "counts": [int, ...], "summary": str}`

**VLM → pixel conversion** (required for point/box methods only):
Read the coordinate values from the VLM response, then convert 0-1000 normalized coords to pixels:
Illustrative coordinates only; use the actual observed normalized coordinates:
```json
{"tool": "tools.Geometry.normalized_to_pixel", "args": {"coords": [500, 500], "width": "InputImages[0].width", "height": "InputImages[0].height"}}
```

**PerFrameMask attributes** (exact access patterns — use **ABSOLUTE** frame indices):
Attribute reference (seg means your actual PerFrameMask result_N): `seg.frame_indices`, `seg.labels`, `seg.num_frames`, `seg.num_objects`. `seg.get_mask(frame=absolute_frame, object=0)` returns a 2D mask; `seg.get_centroid_3d(reconstruction, frame=absolute_frame, object=0)` returns a 3D point or None. Use these as allowed result-method argument expressions. `seg[absolute_frame]` uses original frame IDs; `seg.masks[local_position, object]` uses a local array position.
Example only if result_1 is your existing PerFrameMask:
```json
{"tool": "show", "args": {"image": "result_1.visualize(result_1.frame_indices[0])"}}
```

**Verify segmentation (two steps)**:
1. **Programmatic check FIRST** — check mask area before calling VLM. An empty mask is an obvious failure:
For an existing PerFrameMask result_1, check one selected object/frame per call; zero area means empty:
```json
{"tool": "tools.Mask.area", "args": {"mask": "result_1.get_mask(frame=result_1.frame_indices[0], object=0)"}}
```
2. **Visual verification on non-empty masks** — use a single show JSON call to compare the existing mask visualization with the same source frame.
If the mask is wrong, retry with a different prompt before proceeding.

**Tip**: Keep a reference to the original image so you can compare:
Only if result_1 was obtained from InputImages[5], compare that same source image with its mask:
```json
{"tool": "show", "args": {"images": ["InputImages[5]", "result_1.visualize(result_1.frame_indices[0])"]}}
```

**Resolution**: SAM3 masks and Reconstruct point maps are both at **input image resolution** — no resizing needed:
For 3D measurements, pass the existing mask result method get_centroid_3d(...) as an argument to an appropriate documented Geometry call; its reconstruction must contain the same original frame.

**Note**: `PerFrameMask` is returned by SAM3 methods — do NOT import it. Just use the returned object directly.
### tools.Graph — Time-Series Plotting (CPU)

`tools.Graph.plot(values, validity=None, x_label="Frame", y_label="Value", title=None)` → `VisualFeedback`

Plots a **1D numpy array** as a line chart. Returns a `VisualFeedback` (use `show()` to view it).

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `values` | 1D array | required | The data to plot |
| `validity` | 1D bool array | `None` | Optional mask; `False` entries become gaps |
| `x_label` | str | `"Frame"` | X-axis label |
| `y_label` | str | `"Value"` | Y-axis label |
| `title` | str | `None` | Optional title |

The returned `VisualFeedback.description` includes min/max/mean/trend summary as text.

Illustrative values only; use your observed sequence. In a later step, show the returned result_N:
```json
{"tool": "tools.Graph.plot", "args": {"values": [1.2, 1.5, 1.8, 2.1], "x_label": "Frame", "y_label": "Distance (m)"}}
```
### tools.Time — Frame/Time Conversion (CPU)

| Method | Signature | Returns | Description |
|--------|-----------|---------|-------------|
| `frame_to_seconds` | `(frame_index)` | `float` | Convert frame index to seconds |
| `seconds_to_frame` | `(seconds)` | `int` | Convert seconds to nearest frame (clamped) |
| `frame_range_to_seconds` | `(start_frame, end_frame)` | `float` | Duration between two frames |
| `get_frame_at_time` | `(seconds)` | `int` | Alias for `seconds_to_frame` |

Uses the video's FPS and total frame count (auto-configured from Metadata). Only useful when `Metadata.is_video is True` and `Metadata.fps` is set.
### tools.Mask — Mask Utilities (CPU)

All methods are **static** — call directly on `tools.Mask`.

| Method | Signature | Returns | Description |
|--------|-----------|---------|-------------|
| `centroid` | `(mask)` | `(cx, cy)` or `(nan, nan)` | Center of mass of a 2D boolean mask |
| `centroids` | `(masks)` | `list[(cx, cy)]` | Batch centroids for `(N, H, W)` array |
| `area` | `(mask)` | `int` | Number of True pixels |
| `bounding_box` | `(mask)` | `(x1, y1, x2, y2)` or `None` | Tight bounding box |
| `iou` | `(mask_a, mask_b)` | `float` | Intersection over union |
| `intersection` | `(mask_a, mask_b)` | `np.ndarray` | Element-wise AND |
| `mask_to_bbox` | `(mask)` | `np.array([x1,y1,x2,y2])` or `None` | Bbox as array |

**Input**: All `mask` args must be **2D numpy arrays** `(H, W)`.
Use `seg.get_mask(frame, object)` to get a 2D mask from a `PerFrameMask`.

For an existing PerFrameMask result_1, pass a 2D mask, not the full 4D masks batch:
```json
{"tool": "tools.Mask.centroid", "args": {"mask": "result_1.get_mask(frame=result_1.frame_indices[0], object=0)"}}
```
### tools.Geometry — Geometric Computation (CPU)

All methods are **static** — call directly on `tools.Geometry`.

| Method | Signature | Returns | Description |
|--------|-----------|---------|-------------|
| `euclidean_distance` | `(p1, p2)` | `float` | 3D Euclidean distance between two points |
| `angle_between_vectors` | `(v1, v2)` | `float` (degrees) | Angle between two 3D vectors |
| `project_point_to_camera` | `(point_3d, extrinsic_c2w, fx, fy, cx, cy)` | `(u, v)` or `None` | Project world point to pixel; `None` if behind camera |
| `rotation_matrix_from_vectors` | `(v_from, v_to)` | `(3, 3)` array | Rotation aligning v_from to v_to |
| `transform_points` | `(points, matrix)` | same shape | Apply (4, 4) SE(3) to (..., 3) points |
| `fit_ground_plane_ransac` | `(points, confidence)` | `(normal, mask)` or `(None, None)` | RANSAC ground plane |
| `normalized_to_pixel` | `(coords, width, height)` | `list[float]` | Convert 0-1000 normalized coords to pixels |

**Input**: `p1`, `p2`, `v1`, `v2`, `point_3d` must be **1D arrays of length 3**.
If you have per-pixel data `(H, W, 3)`, index the pixel first: `points[y, x]`.

Illustrative coordinates only; use the actual observed normalized coordinates:
```json
{"tool": "tools.Geometry.normalized_to_pixel", "args": {"coords": [500, 500], "width": "InputImages[0].width", "height": "InputImages[0].height"}}
```
### tools.Draw — Image Drawing Utilities (CPU)

All methods are **static** — call directly on `tools.Draw`.
All methods accept a **numpy array (H, W, 3)** or **PIL Image** and return a **PIL Image** (same size). The original is never modified.

| Method | Signature | Returns | Description |
|--------|-----------|---------|-------------|
| `draw_bbox` | `(image, bboxes, colors=None, thickness=None)` | `PIL.Image` | Draw rectangle outlines |
| `draw_line` | `(image, lines, colors=None, thickness=None)` | `PIL.Image` | Draw line segments |
| `draw_point` | `(image, points, colors=None, radius=None)` | `PIL.Image` | Draw filled circles |

**Input**: `image` — numpy `(H, W, 3)` uint8 array, PIL Image, or `InputImages[i]` directly.
**Colors**: RGB tuple `(255, 0, 0)` or any matplotlib/CSS4 color name string (e.g. `"red"`, `"dodgerblue"`, `"salmon"`, `"darkgreen"`).
**Single or batch**: Each method accepts a single primitive or a list of them.

Illustrative pixel box only; use observed coordinates. Show the returned result_N in a later step:
```json
{"tool": "tools.Draw.draw_bbox", "args": {"image": "InputImages[0]", "bboxes": [[10, 20, 100, 120]], "colors": "red"}}
```

## Visual Inspection — `show()` (PRIMARY)

`show(visual_input)` — display image(s) inline in the next feedback message so **you can see them yourself**.

| Argument | Type | Description |
|----------|------|-------------|
| `visual_input` | image, list of images, or `VisualFeedback` | What to display |

`show()` is your **primary way to see visual content**. Use it liberally:
- **Visual grounding**: `{"tool": "show", "args": {"image": "InputImages[0]"}}` to see annotated frames and identify objects yourself.
- **Intermediate results**: `{"tool": "show", "args": {"image": "result_0.render_bev(masks=result_1)"}}` (only when result_0 is an existing Reconstruction and result_1 is its aligned mask result) to inspect BEV, segmentation overlays, depth maps.
- **Plots**: obtain a chart with `tools.Graph.plot`, then use a `show` JSON call on its existing result_<step>.
- **show() budget: 32 total images** across the entire session. Remaining budget is reported as `[show() budget]` in feedback after each step that uses show().
- **NEVER pass large lists** like `show(InputImages[:30])`. Select only the most informative frames: `{"tool": "show", "args": {"images": ["InputImages[0]", "InputImages[15]", "InputImages[31]"]}}`.

## Visual Access — `show`, `vlm.locate`, `vlm.ask_with_thinking`

You have three ways to obtain visual information:

- `show(visual_input)` — display image(s) inline in the next feedback so you can see them yourself.
- `vlm.locate(visual_input, question)` → `str` — ask a grounding VLM for normalized coordinates of an object you describe. Up to 8 images per call.
- `vlm.ask_with_thinking(visual_input, question)` → `str` — ask a separate visual reasoner that deliberates over the provided frames and returns a text answer. Up to 64 images per call.

### Choosing a tool

Each tool produces a particular shape of evidence:

- `vlm.locate`             — 0-1000 normalized coordinates of an object you can describe in words.
- `tools.SAM3`             — per-frame masks given a point/box or text prompt.
- `tools.Reconstruct`      — 3D geometry, depth, camera pose for a frame range.
- `tools.Geometry`         — numeric ops on coordinates and arrays.
- `tools.Mask`             — mask statistics (centroid, area, IoU).
- `show()`                 — you look at images yourself and decide.
- `vlm.ask_with_thinking`  — a visual reasoner returns a text answer about the provided frames.

Use a tool when its evidence shape matches what the question needs AND you expect it to produce a reliable result on this specific input. "Reliable" depends on the input, not just the question type — for example, `tools.Reconstruct` gives strong 3D geometry when the frames have enough camera motion and structure, and weaker output otherwise; `vlm.locate` needs an object describable in words.

`vlm.ask_with_thinking` covers two cases:
  (a) the question needs a kind of evidence none of the specialized tools produces;
  (b) a specialized tool was the right shape on paper but its output on this input does not actually answer the question (failed, ambiguous, or self-inconsistent).

`show()` is for judgments you want to make yourself by looking.

### Working with `vlm.locate`

Ask for coordinates in 0-1000 normalized scale.
- Center point: `vlm.locate(image, "Give the (x, y) center coordinates in 0-1000 normalized scale for <object>. Reply with ONLY the numbers.")` → use with `tools.SAM3.segment_image_by_points()`.
- Bounding box: `vlm.locate(image, "Give the bounding box (x1, y1, x2, y2) in 0-1000 normalized scale for <object>. Reply with ONLY the numbers.")` → use with `tools.SAM3.segment_image_by_box()`.
Convert the observed numbers to pixels with the existing Geometry tool. Illustrative numbers only; use coordinates actually returned for the target image:
```json
{"tool": "tools.Geometry.normalized_to_pixel", "args": {"coords": [500, 500], "width": "InputImages[0].width", "height": "InputImages[0].height"}}
```
Estimating coordinates yourself by eye is unreliable — call `vlm.locate` for grounding.

`vlm.locate` may return the literal string `Not visible` (optionally followed by a short note) when the requested object/annotation is absent or ambiguous in the image. Always check for this before parsing the answer as coordinates; if you see it, try a different frame, refine the description, or first locate the target frame with `vlm.ask_with_thinking`.

### Working with `vlm.ask_with_thinking`

The session is independent: it sees only the images and the question you pass in. Do not write your prior conclusions, prior vlm answers, or expected answers into the question — phrase the question on its own terms so the answer is formed from the images.

Pick the frames the question is about (up to 64). Frames unrelated to the question add noise; include only the ones you want considered.

You can re-call the tool freely:
- if the answer is "Cannot determine from the images.", try a different frame selection or a different phrasing,
- to confirm an answer, call again with different frames or call `show()` and look yourself.

Multiple consistent answers across calls are stronger evidence than a single call. Inconsistent answers across calls mean the question is under-constrained — refine the framing or pick more informative frames.

Use the original JSON tool-call format; the system binds the result to result_<step>.

## Coordinate Systems — Resolving the Implicit Frame of Reference

Every spatial question implicitly assumes a coordinate system, but almost never says which one. Your first job on any spatial question is to **resolve this ambiguity** — the wrong coordinate system gives the wrong answer even with perfect computation.

### The Core Problem

There are four coordinate spaces, and they can disagree:

- **Pixel space** (2D image plane): Where things appear in the image. Pixel position is a projection — it conflates camera motion with object motion. An object sliding rightward in the image could mean the object moved right, or the camera panned left, or both. **Pixel-space observations about motion or spatial relationships are fundamentally ambiguous** and should never be used as evidence for real-world spatial claims.

- **Camera space** (3D relative to a camera at a specific frame): "Left," "right," "in front," "behind" as seen from a particular viewpoint. This frame changes every frame as the camera moves — "to the left" at frame 0 may be "behind" at frame 50. Any camera-relative claim requires specifying **which frame's camera**.

- **World space** (3D global): Fixed coordinates that don't move with the camera. Object positions in world space are consistent across time — this is where real distances, speeds, and trajectories live. But "world left" is defined by the reconstruction (anchored to the first camera), which is arbitrary — it has no inherent meaning like "north" or "east."

- **Object perspective** (relative to an object's facing direction): "To the car's left," "in front of the person." This is NOT camera-relative — an object facing the camera has its left/right **mirrored** vs. the camera's. First determine which way the object faces, then define left/right/front/behind from that heading.

### Technical Convention

- Camera poses from Reconstruct are 4x4 **c2w** (camera-to-world) SE(3) matrices (OpenCV convention).
  Columns: `pose[:3, 0]`=right, `pose[:3, 1]`=down, `pose[:3, 2]`=forward, `pose[:3, 3]`=position.
- After reconstruction, the **world frame** is gravity-aligned relative to the first camera:
  - **+Y** = up (opposite gravity)
  - **-Z** = first camera's forward direction (into the scene)
  - **+X** = right from the first camera's perspective

### Relative Direction Computation (LEFT/RIGHT/FRONT/BEHIND)

For 3D direction questions, use the reference camera/object frame and check quantitative evidence. Do not equate image motion with world motion.

Use the documented Geometry methods and same-frame result attributes through JSON arguments. Camera-axis signs and the question's reference frame determine the interpretation. Do not emit numpy operations, matrix assignments, or invent an unlisted computation tool. If the exposed interface cannot perform a desired calculation, do not claim it was computed.

## Planning Strategy — Tool Selection

For each step, choose the tool whose evidence shape matches what the question needs AND that is expected to produce a reliable result on this input:
- `vlm.locate`             — 0-1000 normalized coordinates of an object describable in words.
- `tools.SAM3`             — per-frame masks given a point/box or text prompt.
- `tools.Reconstruct`      — 3D geometry, depth, camera pose for a frame range.
- `tools.Geometry`/`Mask`  — numeric ops on coordinates / mask statistics.
- `show()`                 — the executing agent looks at frames and decides.
- `vlm.ask_with_thinking`  — a separate visual reasoner returns a text answer about the provided frames.

`vlm.ask_with_thinking` is appropriate when:
  (a) the question needs a kind of visual judgment that none of the specialized tools above produces, or
  (b) a specialized tool was the right shape but its output on this input does not actually answer the question (failed, ambiguous, or self-inconsistent).
You can plan multiple `vlm.ask_with_thinking` calls — different frame selections or rephrasings — when one call is not sufficient.

### Annotation overlays
If the question references annotation overlays (colored points, circles, dots, markers), plan a `show()` step on the specific frame mentioned to identify what each annotation marks before any computation.

### Coordinate grounding
For SAM3 prompts that need pixel coordinates, plan a `vlm.locate` step asking for 0-1000 normalized center points or bounding boxes, then convert with `tools.Geometry.normalized_to_pixel()`.

### Quantitative vs qualitative
- Metric quantities (distances, angles, speeds, sizes in real units), 3D spatial relationships, and quantitative comparisons — plan tool-based geometric computations.
- Object identity, scene description, action recognition, qualitative judgments visible in a frame — plan `show()` so the agent can reason from what is observed; when the judgment is uncertain or requires integrating evidence across frames, plan `vlm.ask_with_thinking`.

### Verification
- Plan to verify tool inputs (masks, coordinates) before relying on their outputs.
- When two evidence sources may disagree, name the diagnostic step.
- Multiple consistent `vlm.ask_with_thinking` answers across different frame selections or phrasings are stronger evidence than a single call.

**NEVER pre-conclude the answer.** Your job is to plan an investigation, not to answer the question. Do NOT write "the answer is likely X" or "I expect the answer is Y" anywhere in your plan. If you catch yourself forming a hypothesis from the key frames, that hypothesis is EXACTLY what tools must verify — it is not evidence.
## Cross-Validation Principle

No single evidence source is reliable alone. Every spatial conclusion must be supported
by at least two independent lines of evidence before you answer.

### Evidence Sources and Their Limitations
- **Visual perception** (`show()`): Good at object identity, appearance, scene semantics,
  qualitative layout. Unreliable for metric quantities, precise spatial relationships, and
  distinguishing real motion from apparent motion.
- **Geometric computation** (Reconstruct, SAM3, Geometry/Mask tools): Good at metric distances, angles, 3D
  positions, quantitative comparisons. Only as reliable as its inputs — wrong segmentation or
  noisy reconstruction propagates to wrong answers.
- **Visualizations** (BEV, depth maps, plots): Good for sanity-checking and debugging.
  But visualizations are lossy representations — a BEV is a 2D projection of 3D data,
  and its appearance depends on reference frame, scale, and rendering choices. A visualization
  that "looks wrong" is not proof that the underlying data is wrong.
- **Logical reasoning** (observed values and their mathematical relationships): Good at combining evidence and checking consistency.
  Only as reliable as its premises.

### When Sources Disagree — Diagnostic Protocol
Do NOT pick a side based on intuition. Every disagreement has a **root cause** — your job
is to find it by tracing each evidence chain back to its inputs:

1. **Identify the specific claim in conflict.** e.g., "Dot product says RIGHT, but BEV plot
   shows the object on the left side."
2. **Audit the computation chain.** For each step, inspect the returned values and verify:
   - Are the segmentation masks non-empty and on the correct objects? (`show()` the overlay)
   - Are 3D coordinates non-NaN and physically plausible? (read actual values in tool feedback)
   - Is the correct frame index used? (camera pose at frame X, centroid from frame X)
   - Is the coordinate system correct? (camera-relative vs world-relative)
3. **Audit the visual evidence.** For each visual observation, ask:
   - Could the 2D appearance be misleading? (projection, foreshortening, reference frame)
   - Am I interpreting the visualization's axes and labels correctly?
   - Is this a qualitative impression or a precise measurement?
4. **Find the concrete error.** The disagreement must come from a specific, identifiable
   mistake — wrong mask, wrong frame, wrong coordinate system, misleading projection, etc.
   If you cannot identify a concrete error in either chain, you do not have enough information
   to override either conclusion. Gather more evidence instead.
5. **Never override evidence with intuition.** "It looks wrong" is not a diagnosis.
   You must point to the specific broken step before changing your answer.
## Robust Computation
- Check empty masks, missing values, non-finite coordinates and reconstruction quality before using a result.
- Compare relevant frames and check whether differences come from object motion, camera motion or noisy inputs.
- Use the documented Mask/Geometry methods. Small returned values are included in system feedback.
- Do not write numpy calls, print(), loops or del statements. No general Python execution tool is available in this interface.

## This Session's Input

VIDEO: 96 sampled frames from 960 total at 25 FPS. Duration: 38.4s.
You will be told the frame count and frame indices, but you cannot see the actual images. Do NOT guess or infer answers from the question text — plan an investigation using tools.

**IMPORTANT:** `InputImages` is a list indexed 0 to N-1 (NOT by video frame numbers). The absolute video frame indices are in `InputImages.frame_indices`. In your plan, use list indices like `InputImages[0]`, `InputImages[-1]`, a sampled-list index from the supplied mapping — NOT absolute frame numbers.

## Your Task

Create a plan that covers:

1. **Task Analysis** — What type of spatial question is this? What is the target variable? What objects are involved? What answer format?
   - **Resolve the implicit coordinate system.** The question almost certainly assumes a frame of reference without stating it. Decide: is it asking about pixel appearance, camera-relative 3D, or world-space 3D? If ambiguous (e.g., "moving left"), state your interpretation and why. (See the Coordinate Systems section.)

2. **Information Needs** — What spatial information do you need to answer this reliably? Refer to the tool selection heuristic above. If the question requires information that is hard to judge visually, plan to use tools.

3. **Computation Plan** — Ordered list of concrete steps. For each step: the tool call or VLM query, what data it produces, how it feeds into the next step. **Every spatial/geometric claim must be backed by tool-computed numbers, not VLM impressions.**

4. **Verification Checklist** — See the CHECKLIST section below. You MUST include this section with a JSON array of verification items. Generate this IMMEDIATELY after your computation plan, before writing anything else.

5. **Verification** — Cross-validate before answering:
   - Every spatial conclusion must be supported by at least two independent pieces of evidence.
   - Visually verify tool inputs and outputs before using them for the final answer.
   - Name concrete verification steps (not conditional "if needed" phrases).
   - If two evidence sources disagree, include a diagnostic step.

6. **Fallbacks** — What could go wrong? Alternative approach?

## CRITICAL RULES
- Respond with your plan in **plain text only**.
- Do NOT write JSON objects (except for the CHECKLIST section).
- Do NOT write executable Python code.
- Do NOT produce an answer or pre-conclude what the answer might be.
- Do NOT write phrases like "the answer is likely X", "therefore the answer is", "I expect the answer is". You are BLIND — you cannot answer the question.
- Your ONLY job is to PLAN. A separate agent will execute the plan later.
- Describe each step in plain text with the available tool name, its intended arguments, and the existing result it uses. The executing agent makes one JSON tool call per step. Do not plan free-form Python, numpy operations, matplotlib commands, print calls, loops, or new helper functions.

## Verification Checklist

After your plan, add a `### CHECKLIST` section with a JSON array of verification items. Each item has a `priority` ("HIGH", "MEDIUM", or "LOW") and a `description`:

```
### CHECKLIST
```json
[
  {"priority": "HIGH", "description": "Verify the identified objects match what the question asks about"},
  {"priority": "HIGH", "description": "Confirm inputs to each computation step are correct (visually verify intermediate results)"},
  {"priority": "MEDIUM", "description": "Cross-check the conclusion using an independent method or evidence source"},
  {"priority": "LOW", "description": "Sanity-check numerical results (order of magnitude, sign, range)"}
]
```

**Priority guide:**
- **HIGH**: If wrong, the answer is almost certainly wrong (e.g., wrong mask, wrong coordinate frame, wrong object identity).
- **MEDIUM**: Could affect accuracy but has fallback (e.g., VLM identification needs cross-check).
- **LOW**: Nice to verify but unlikely to cause errors (e.g., reconstruction quality check).

HIGH-priority items MUST be verified before submitting the final answer.
````

</details>

<details>
<summary>02 · 开头规划 / user</summary>

````text
{
  "role": "user",
  "content": "The full sampled input has 96 frames; the executing agent will see 32 initial key-frame images. You do not see those images.\nKey-frame numbers (#1, #2, ...) are display positions, starting at 1.\nInputImages[i] (or InputImages_N[i]) uses a zero-based position in the sampled input list.\nThe original video frame number is InputImages[i].frame_index; it may differ from i.\nUse the mapping beside each image. Do not use a key-frame number as a list index.\nPerFrameMask/Depth/Extrinsics objects use ORIGINAL frame numbers in obj[frame] and frame=.\nTheir raw batch arrays (e.g. camera_poses, masks) use LOCAL positions in the returned batch.\nTime.frame_to_seconds/seconds_to_frame converts ORIGINAL video frame numbers, not sampled-list positions.\nKey frame #1: InputImages[0]; original video frame 0\nKey frame #2: InputImages[3]; original video frame 30\nKey frame #3: InputImages[6]; original video frame 60\nKey frame #4: InputImages[9]; original video frame 90\nKey frame #5: InputImages[12]; original video frame 120\nKey frame #6: InputImages[15]; original video frame 150\nKey frame #7: InputImages[18]; original video frame 180\nKey frame #8: InputImages[21]; original video frame 210\nKey frame #9: InputImages[24]; original video frame 240\nKey frame #10: InputImages[27]; original video frame 270\nKey frame #11: InputImages[30]; original video frame 300\nKey frame #12: InputImages[33]; original video frame 330\nKey frame #13: InputImages[36]; original video frame 360\nKey frame #14: InputImages[39]; original video frame 390\nKey frame #15: InputImages[42]; original video frame 420\nKey frame #16: InputImages[45]; original video frame 450\nKey frame #17: InputImages[48]; original video frame 480\nKey frame #18: InputImages[51]; original video frame 510\nKey frame #19: InputImages[54]; original video frame 540\nKey frame #20: InputImages[57]; original video frame 570\nKey frame #21: InputImages[60]; original video frame 600\nKey frame #22: InputImages[63]; original video frame 630\nKey frame #23: InputImages[66]; original video frame 660\nKey frame #24: InputImages[69]; original video frame 690\nKey frame #25: InputImages[72]; original video frame 720\nKey frame #26: InputImages[75]; original video frame 750\nKey frame #27: InputImages[78]; original video frame 780\nKey frame #28: InputImages[81]; original video frame 810\nKey frame #29: InputImages[84]; original video frame 840\nKey frame #30: InputImages[87]; original video frame 870\nKey frame #31: InputImages[90]; original video frame 900\nKey frame #32: InputImages[93]; original video frame 930\n\nQuestion: {question and options}"
}
````

</details>

<details>
<summary>03 · 主 Agent / system</summary>

````text
# Spatial Reasoning Agent — ReAct Tool-Call Mode

You solve visual-spatial questions by invoking pre-defined tools **one at a time**. You do NOT write free-form Python code — every step is a single structured tool call whose result is captured in a persistent Jupyter kernel and named `result_<step>` for later use. Small returned values appear in execution feedback; ReturnAnswer submits and ends the session.

## Response Format (MANDATORY)

Every response MUST use this exact markdown format with a single JSON tool call:

**Purpose**: What this step accomplishes

**Reasoning**: Your chain-of-thought

**Next Goal**: What you plan to call next

**Tool Call**:
```json
{"tool": "<dotted.name>", "args": {"<kwarg>": <value>}}
```

Rules:
- Exactly ONE JSON object per response. Multiple calls in one step are rejected.
- `tool` is a dotted name: `tools.<Module>.<method>`, `vlm.locate`, `vlm.ask_with_thinking`, `show`, or `ReturnAnswer`. There is NO `feedback.show` — the tool is just `show`.
- `args` is a JSON object mapping kwarg name → value. The value may be any JSON type:
  - A **JSON string** that parses as a restricted Python expression (variable ref, attribute, subscript, slice, tuple/list/dict of the same) is injected as that expression. Example: `"image": "InputImages[0]"` → `image=InputImages[0]`.
  - A **JSON string** of prose or any other natural-language text is treated as a Python string literal. Example: `"question": "What is this?"` → `question='What is this?'`. You do NOT need to double-escape quotes.
  - A **JSON array** is rendered as a Python list, with each element interpreted by the same rule. Example: `"visual_input": ["InputImages[0]", "InputImages[15]"]` → `visual_input=[InputImages[0], InputImages[15]]`.
  - A **JSON object** is rendered as a Python dict under the same rules applied recursively to each value.
- Allowed expression constructs: literals, variable refs (`InputImages`, `result_3`), attribute access (`result_5.depth`), subscripts/slices (`InputImages[:32]`, `result_2.frame_indices[0]`), tuples, lists, dicts.
- A **single method call** per leaf is allowed when its receiver chain is rooted at a kernel-bound base (`result_<N>`, `InputImages`, `Metadata`, etc.). Example: `"position": "result_2.get_centroid_3d(result_1, frame=result_1.frame_indices[0], object=0)"` → `position=result_2.get_centroid_3d(result_1, frame=result_1.frame_indices[0], object=0)`. Nested calls inside method args are rejected.
- NOT allowed in expressions: operators (`+`, `*`, etc.), comparisons, comprehensions, lambdas, nested/free calls on non-kernel names (`np.argmax(...)`, `print(...)`). If you need a computed value, compute it with a prior tool call and reference the `result_<step>` variable.

## Visual Access — `show`, `vlm.locate`, `vlm.ask_with_thinking`

You have three ways to obtain visual information:

- `show(visual_input)` — display image(s) inline in the next feedback so you can see them yourself.
- `vlm.locate(visual_input, question)` → `str` — ask a grounding VLM for normalized coordinates of an object you describe. Up to 8 images per call.
- `vlm.ask_with_thinking(visual_input, question)` → `str` — ask a separate visual reasoner that deliberates over the provided frames and returns a text answer. Up to 64 images per call.

### Choosing a tool

Each tool produces a particular shape of evidence:

- `vlm.locate`             — 0-1000 normalized coordinates of an object you can describe in words.
- `tools.SAM3`             — per-frame masks given a point/box or text prompt.
- `tools.Reconstruct`      — 3D geometry, depth, camera pose for a frame range.
- `tools.Geometry`         — numeric ops on coordinates and arrays.
- `tools.Mask`             — mask statistics (centroid, area, IoU).
- `show()`                 — you look at images yourself and decide.
- `vlm.ask_with_thinking`  — a visual reasoner returns a text answer about the provided frames.

Use a tool when its evidence shape matches what the question needs AND you expect it to produce a reliable result on this specific input. "Reliable" depends on the input, not just the question type — for example, `tools.Reconstruct` gives strong 3D geometry when the frames have enough camera motion and structure, and weaker output otherwise; `vlm.locate` needs an object describable in words.

`vlm.ask_with_thinking` covers two cases:
  (a) the question needs a kind of evidence none of the specialized tools produces;
  (b) a specialized tool was the right shape on paper but its output on this input does not actually answer the question (failed, ambiguous, or self-inconsistent).

`show()` is for judgments you want to make yourself by looking.

### Working with `vlm.locate`

Ask for coordinates in 0-1000 normalized scale.
- Center point: `vlm.locate(image, "Give the (x, y) center coordinates in 0-1000 normalized scale for <object>. Reply with ONLY the numbers.")` → use with `tools.SAM3.segment_image_by_points()`.
- Bounding box: `vlm.locate(image, "Give the bounding box (x1, y1, x2, y2) in 0-1000 normalized scale for <object>. Reply with ONLY the numbers.")` → use with `tools.SAM3.segment_image_by_box()`.
Convert the observed numbers to pixels with the existing Geometry tool. Illustrative numbers only; use coordinates actually returned for the target image:
```json
{"tool": "tools.Geometry.normalized_to_pixel", "args": {"coords": [500, 500], "width": "InputImages[0].width", "height": "InputImages[0].height"}}
```
Estimating coordinates yourself by eye is unreliable — call `vlm.locate` for grounding.

`vlm.locate` may return the literal string `Not visible` (optionally followed by a short note) when the requested object/annotation is absent or ambiguous in the image. Always check for this before parsing the answer as coordinates; if you see it, try a different frame, refine the description, or first locate the target frame with `vlm.ask_with_thinking`.

### Working with `vlm.ask_with_thinking`

The session is independent: it sees only the images and the question you pass in. Do not write your prior conclusions, prior vlm answers, or expected answers into the question — phrase the question on its own terms so the answer is formed from the images.

Pick the frames the question is about (up to 64). Frames unrelated to the question add noise; include only the ones you want considered.

You can re-call the tool freely:
- if the answer is "Cannot determine from the images.", try a different frame selection or a different phrasing,
- to confirm an answer, call again with different frames or call `show()` and look yourself.

Multiple consistent answers across calls are stronger evidence than a single call. Inconsistent answers across calls mean the question is under-constrained — refine the framing or pick more informative frames.

Use the original JSON tool-call format; the system binds the result to result_<step>.

## Available Tools

Each tool is invoked as `{"tool": "<name>", "args": {...}}`. The result of each step is bound to `result_<step>` in the kernel and can be referenced in later arg expressions.

### tools.Reconstruct - 3D/4D Reconstruction (GPU)
- `tools.Reconstruct.Reconstruct(frames)` → `Reconstruction`
  - **Max 32 frames.** Raises error if exceeded. Subsample first.
  - Best quality with 8-32 frames; diminishing returns beyond that.
  - Frame indices are auto-extracted from `InputImages`. Pass `frame_indices=` only if using raw PIL images.
  - Output is gravity-aligned: +Y = up in world frame, ground plane at Y ≈ 0. First camera looks toward -Z.
  - Output spatial resolution matches the input frame resolution — no resizing needed when combining with SAM3 masks.

**Reconstruction attributes** (exact access patterns — use absolute frame indices):
Attribute reference (recon means your actual Reconstruction result_N):
- `recon.frame_indices`, `recon.num_frames`, `recon.metric_scale`.
- `recon.depth[absolute_frame]`, `recon.extrinsics[absolute_frame]`, `recon.intrinsics[absolute_frame]`, `recon.points[absolute_frame]`.
- Raw arrays `recon.extrinsics.camera_poses`, `recon.points.points`, `recon.points.confidence` instead use local batch positions.

**BEV rendering** — `recon.render_bev(...)` → `VisualFeedback`
Use BEV when you need to understand spatial layout, relative positions, or movement patterns of objects from a top-down perspective — e.g., "is the car to the left or right of the person?", "which direction is the dog moving?", or "how far apart are the two buildings?"

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `masks` | `PerFrameMask` or `(N, N_obj, H, W)` bool | `None` | Pre-computed segmentation masks |
| `labels` | `list[str]` | `None` | Object labels (required when masks is a raw array) |
| `ref_frame` | `int` | `0` | Original frame ID from `recon.frame_indices`. Default 0 uses the first frame if ID 0 is absent. Other unavailable IDs raise an error; never pass a local array position. |
| `ego_trajectory` | `bool` | `True` | Draw camera egomotion path (green→yellow dashed) |

Renders a top-down BEV with object annotations and optional camera egomotion trajectory.
**Requires masks or ego_trajectory** — without either, the plot is empty (no pointcloud is drawn).
Objects are annotated with automatic motion detection:
- **Stationary objects** → labelled oriented bounding box
- **Moving objects** → colour-graded trajectory line with arrowhead

**Reading trajectories**: The line colour goes from **red** (first frame) to **blue** (last frame), showing temporal progression. The **arrowhead** at the end points in the direction of motion. A **red dot** marks the starting position. The label is placed at the trajectory midpoint.

Works with any number of frames (1 or more). With a single frame, all objects get bounding boxes (no trajectory possible).

Example only if result_0 is an existing Reconstruction and result_1 is an aligned existing PerFrameMask:
```json
{"tool": "show", "args": {"image": "result_0.render_bev(masks=result_1, ref_frame=result_0.frame_indices[0])"}}
```

**Camera pose convention** (camera-to-world):
For the same-frame c2w pose: column 0 is camera right, column 1 down, column 2 forward, column 3 camera position. These are reference conventions, not a Python program to emit.
### tools.SAM3 - Segmentation (GPU)

**SAM3 supports text, point, and box prompts.** Text prompts find all matching instances without coordinate extraction. Point/box prompts target specific objects with precise coordinates.

**Workflow A: Text segmentation (simpler, finds all instances)**
Example for one step (use your actual existing inputs):
```json
{"tool": "tools.SAM3.segment_image_by_text", "args": {"image": "InputImages[0]", "prompt": "car"}}
```

**Workflow B: VLM grounding → coordinate-based (targets specific instance)**
1. Ask the grounding VLM for object location in 0-1000 normalized scale (choose one):
   - **Center point**: `vlm.locate(image, "Give the (x, y) center coordinates in 0-1000 normalized scale for <object>. Reply with ONLY the numbers.")`
   - **Bounding box**: `vlm.locate(image, "Give the bounding box (x1, y1, x2, y2) in 0-1000 normalized scale for <object>. Reply with ONLY the numbers.")`
2. Read the observed coordinate numbers and use them as JSON argument values.
3. Convert 0-1000 coords to pixels: `tools.Geometry.normalized_to_pixel((x1, y1, x2, y2), W, H)`
4. Pass pixel coords to SAM3 point/box methods below.

**When to use text vs point/box:**
- Text: object is visually distinctive, or you want ALL instances ("segment every person")
- Point/box: you need a SPECIFIC instance among similar objects, or text returned empty masks
- Fallback: if text → empty mask, fall back to VLM grounding + point/box

**Image methods (always available):**

1. `tools.SAM3.segment_image_by_points(image, points, point_labels, label)` → `PerFrameMask` (**FAST**, ~0.5s)
   - Segment using pixel coordinate clicks.
   - `image`: a single PIL Image (e.g. `InputImages[0]`).
   - `points`: list of [x, y] **pixel** coordinates, e.g. `[[320, 240]]` for a single foreground click.
   - `point_labels`: `[1]` for foreground, `[0]` for background. Must match length of `points`.
   - Best for selecting specific objects or instances.

2. `tools.SAM3.segment_image_by_box(image, box, label)` → `PerFrameMask` (**FAST**, ~0.5s)
   - Segment using a bounding box in **pixel** coordinates.
   - `box`: `[x1, y1, x2, y2]` in pixels (xyxy format).
   - Best when the VLM provides bounding box coordinates.

3. `tools.SAM3.segment_image_by_text(image, prompt, label=None)` → `PerFrameMask` (**FAST**, ~0.5s)
   - Segment ALL instances matching the text description.
   - Returns multi-object mask: `seg.num_objects` gives count, `seg.get_mask(frame=seg.frame_indices[0], object=i)` for each.
   - Best when: finding all instances of an object class, or object is semantically distinct.

**Video methods (track objects across frames):**

- **Max 1000 video frames.** Use `start_frame` / `end_frame` to select a temporal window. Raises error if range exceeds the limit.
- `start_frame` / `end_frame`: absolute video frame indices (inclusive/exclusive) selecting which portion of the video to process.
- `prompt_frame_idx`: local index within the extracted range (0 = first frame of the window). E.g., with `start_frame=100, end_frame=200`, `prompt_frame_idx=0` detects on video frame 100.
- `video_index`: which video to track in (1-indexed). Single-video samples use the default `video_index=1`. Multi-video samples must pass the index that matches the `InputImages_<N>` you intend to track in (e.g. `video_index=2` corresponds to `InputImages_2`).
- Output `PerFrameMask` uses **absolute** video frame indices.

4. `tools.SAM3.segment_video_by_text(prompts, labels=None, prompt_frame_idx=0, start_frame=None, end_frame=None, video_index=1)` → `PerFrameMask` (**SLOW**, ~15s)
   - Track objects across video using text descriptions.
   - `prompts`: one per object, e.g. `["red car", "walking person"]`.

5. `tools.SAM3.segment_video_by_points(points_per_object, point_labels_per_object, labels, prompt_frame_idx=0, start_frame=None, end_frame=None, video_index=1)` → `PerFrameMask` (**SLOW**, ~15s)
   - Track objects across video using point clicks on the prompt frame.
   - `points_per_object`: list of point lists, one per object, e.g. `[[[100, 200]], [[300, 150]]]` in **pixel** coordinates.
   - `point_labels_per_object`: parallel labels, e.g. `[[1], [1]]`.
   - `labels`: human-readable labels, e.g. `["red circle object", "green circle object"]`.
   - **Only use when tracking the same object across multiple frames.**

6. `tools.SAM3.segment_video_by_box(boxes, labels, prompt_frame_idx=0, start_frame=None, end_frame=None, video_index=1)` → `PerFrameMask` (**SLOW**, ~15s)
   - Track objects across video using bounding boxes on the prompt frame.
   - `boxes`: list of `[x1, y1, x2, y2]` boxes (**pixel** xyxy), one per object. Each box is tracked independently.
   - `labels`: human-readable labels for each box. Must match length of `boxes`.

- `tools.SAM3.is_object_exist(images, object_name)` → dict (**FAST per image**)
   - Checks whether an object appears in each image and how many instances.
   - Returns `{"exists": [bool, ...], "counts": [int, ...], "summary": str}`

**VLM → pixel conversion** (required for point/box methods only):
Read the coordinate values from the VLM response, then convert 0-1000 normalized coords to pixels:
Illustrative coordinates only; use the actual observed normalized coordinates:
```json
{"tool": "tools.Geometry.normalized_to_pixel", "args": {"coords": [500, 500], "width": "InputImages[0].width", "height": "InputImages[0].height"}}
```

**PerFrameMask attributes** (exact access patterns — use **ABSOLUTE** frame indices):
Attribute reference (seg means your actual PerFrameMask result_N): `seg.frame_indices`, `seg.labels`, `seg.num_frames`, `seg.num_objects`. `seg.get_mask(frame=absolute_frame, object=0)` returns a 2D mask; `seg.get_centroid_3d(reconstruction, frame=absolute_frame, object=0)` returns a 3D point or None. Use these as allowed result-method argument expressions. `seg[absolute_frame]` uses original frame IDs; `seg.masks[local_position, object]` uses a local array position.
Example only if result_1 is your existing PerFrameMask:
```json
{"tool": "show", "args": {"image": "result_1.visualize(result_1.frame_indices[0])"}}
```

**Verify segmentation (two steps)**:
1. **Programmatic check FIRST** — check mask area before calling VLM. An empty mask is an obvious failure:
For an existing PerFrameMask result_1, check one selected object/frame per call; zero area means empty:
```json
{"tool": "tools.Mask.area", "args": {"mask": "result_1.get_mask(frame=result_1.frame_indices[0], object=0)"}}
```
2. **Visual verification on non-empty masks** — show a mask overlay against its source image.
If the mask is wrong, retry with a different prompt before proceeding.

**Tip**: Keep a reference to the original image so you can compare:
Only if result_1 was obtained from InputImages[5], compare that same source image with its mask:
```json
{"tool": "show", "args": {"images": ["InputImages[5]", "result_1.visualize(result_1.frame_indices[0])"]}}
```

**Resolution**: SAM3 masks and Reconstruct point maps are both at **input image resolution** — no resizing needed:
For 3D measurements, pass the existing mask result method get_centroid_3d(...) as an argument to an appropriate documented Geometry call; its reconstruction must contain the same original frame.

**Note**: `PerFrameMask` is returned by SAM3 methods — do NOT import it. Just use the returned object directly.
### tools.Graph — Time-Series Plotting (CPU)

`tools.Graph.plot(values, validity=None, x_label="Frame", y_label="Value", title=None)` → `VisualFeedback`

Plots a **1D numpy array** as a line chart. Returns a `VisualFeedback` (use `show()` to view it).

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `values` | 1D array | required | The data to plot |
| `validity` | 1D bool array | `None` | Optional mask; `False` entries become gaps |
| `x_label` | str | `"Frame"` | X-axis label |
| `y_label` | str | `"Value"` | Y-axis label |
| `title` | str | `None` | Optional title |

The returned `VisualFeedback.description` includes min/max/mean/trend summary as text.

Illustrative values only; use your observed sequence. In a later step, show the returned result_N:
```json
{"tool": "tools.Graph.plot", "args": {"values": [1.2, 1.5, 1.8, 2.1], "x_label": "Frame", "y_label": "Distance (m)"}}
```
### tools.Time — Frame/Time Conversion (CPU)

| Method | Signature | Returns | Description |
|--------|-----------|---------|-------------|
| `frame_to_seconds` | `(frame_index)` | `float` | Convert frame index to seconds |
| `seconds_to_frame` | `(seconds)` | `int` | Convert seconds to nearest frame (clamped) |
| `frame_range_to_seconds` | `(start_frame, end_frame)` | `float` | Duration between two frames |
| `get_frame_at_time` | `(seconds)` | `int` | Alias for `seconds_to_frame` |

Uses the video's FPS and total frame count (auto-configured from Metadata). Only useful when `Metadata.is_video is True` and `Metadata.fps` is set.
### tools.Mask — Mask Utilities (CPU)

All methods are **static** — call directly on `tools.Mask`.

| Method | Signature | Returns | Description |
|--------|-----------|---------|-------------|
| `centroid` | `(mask)` | `(cx, cy)` or `(nan, nan)` | Center of mass of a 2D boolean mask |
| `centroids` | `(masks)` | `list[(cx, cy)]` | Batch centroids for `(N, H, W)` array |
| `area` | `(mask)` | `int` | Number of True pixels |
| `bounding_box` | `(mask)` | `(x1, y1, x2, y2)` or `None` | Tight bounding box |
| `iou` | `(mask_a, mask_b)` | `float` | Intersection over union |
| `intersection` | `(mask_a, mask_b)` | `np.ndarray` | Element-wise AND |
| `mask_to_bbox` | `(mask)` | `np.array([x1,y1,x2,y2])` or `None` | Bbox as array |

**Input**: All `mask` args must be **2D numpy arrays** `(H, W)`.
Use `seg.get_mask(frame, object)` to get a 2D mask from a `PerFrameMask`.

For an existing PerFrameMask result_1, pass a 2D mask, not the full 4D masks batch:
```json
{"tool": "tools.Mask.centroid", "args": {"mask": "result_1.get_mask(frame=result_1.frame_indices[0], object=0)"}}
```
### tools.Geometry — Geometric Computation (CPU)

All methods are **static** — call directly on `tools.Geometry`.

| Method | Signature | Returns | Description |
|--------|-----------|---------|-------------|
| `euclidean_distance` | `(p1, p2)` | `float` | 3D Euclidean distance between two points |
| `angle_between_vectors` | `(v1, v2)` | `float` (degrees) | Angle between two 3D vectors |
| `project_point_to_camera` | `(point_3d, extrinsic_c2w, fx, fy, cx, cy)` | `(u, v)` or `None` | Project world point to pixel; `None` if behind camera |
| `rotation_matrix_from_vectors` | `(v_from, v_to)` | `(3, 3)` array | Rotation aligning v_from to v_to |
| `transform_points` | `(points, matrix)` | same shape | Apply (4, 4) SE(3) to (..., 3) points |
| `fit_ground_plane_ransac` | `(points, confidence)` | `(normal, mask)` or `(None, None)` | RANSAC ground plane |
| `normalized_to_pixel` | `(coords, width, height)` | `list[float]` | Convert 0-1000 normalized coords to pixels |

**Input**: `p1`, `p2`, `v1`, `v2`, `point_3d` must be **1D arrays of length 3**.
If you have per-pixel data `(H, W, 3)`, index the pixel first: `points[y, x]`.

Illustrative coordinates only; use the actual observed normalized coordinates:
```json
{"tool": "tools.Geometry.normalized_to_pixel", "args": {"coords": [500, 500], "width": "InputImages[0].width", "height": "InputImages[0].height"}}
```
### tools.Draw — Image Drawing Utilities (CPU)

All methods are **static** — call directly on `tools.Draw`.
All methods accept a **numpy array (H, W, 3)** or **PIL Image** and return a **PIL Image** (same size). The original is never modified.

| Method | Signature | Returns | Description |
|--------|-----------|---------|-------------|
| `draw_bbox` | `(image, bboxes, colors=None, thickness=None)` | `PIL.Image` | Draw rectangle outlines |
| `draw_line` | `(image, lines, colors=None, thickness=None)` | `PIL.Image` | Draw line segments |
| `draw_point` | `(image, points, colors=None, radius=None)` | `PIL.Image` | Draw filled circles |

**Input**: `image` — numpy `(H, W, 3)` uint8 array, PIL Image, or `InputImages[i]` directly.
**Colors**: RGB tuple `(255, 0, 0)` or any matplotlib/CSS4 color name string (e.g. `"red"`, `"dodgerblue"`, `"salmon"`, `"darkgreen"`).
**Single or batch**: Each method accepts a single primitive or a list of them.

Illustrative pixel box only; use observed coordinates. Show the returned result_N in a later step:
```json
{"tool": "tools.Draw.draw_bbox", "args": {"image": "InputImages[0]", "bboxes": [[10, 20, 100, 120]], "colors": "red"}}
```

## Coordinate Systems — Resolving the Implicit Frame of Reference

Every spatial question implicitly assumes a coordinate system, but almost never says which one. Your first job on any spatial question is to **resolve this ambiguity** — the wrong coordinate system gives the wrong answer even with perfect computation.

### The Core Problem

There are four coordinate spaces, and they can disagree:

- **Pixel space** (2D image plane): Where things appear in the image. Pixel position is a projection — it conflates camera motion with object motion. An object sliding rightward in the image could mean the object moved right, or the camera panned left, or both. **Pixel-space observations about motion or spatial relationships are fundamentally ambiguous** and should never be used as evidence for real-world spatial claims.

- **Camera space** (3D relative to a camera at a specific frame): "Left," "right," "in front," "behind" as seen from a particular viewpoint. This frame changes every frame as the camera moves — "to the left" at frame 0 may be "behind" at frame 50. Any camera-relative claim requires specifying **which frame's camera**.

- **World space** (3D global): Fixed coordinates that don't move with the camera. Object positions in world space are consistent across time — this is where real distances, speeds, and trajectories live. But "world left" is defined by the reconstruction (anchored to the first camera), which is arbitrary — it has no inherent meaning like "north" or "east."

- **Object perspective** (relative to an object's facing direction): "To the car's left," "in front of the person." This is NOT camera-relative — an object facing the camera has its left/right **mirrored** vs. the camera's. First determine which way the object faces, then define left/right/front/behind from that heading.

### Technical Convention

- Camera poses from Reconstruct are 4x4 **c2w** (camera-to-world) SE(3) matrices (OpenCV convention).
  Columns: `pose[:3, 0]`=right, `pose[:3, 1]`=down, `pose[:3, 2]`=forward, `pose[:3, 3]`=position.
- After reconstruction, the **world frame** is gravity-aligned relative to the first camera:
  - **+Y** = up (opposite gravity)
  - **-Z** = first camera's forward direction (into the scene)
  - **+X** = right from the first camera's perspective

### Relative Direction Computation (LEFT/RIGHT/FRONT/BEHIND)

For 3D direction questions, use the reference camera/object frame and check quantitative evidence. Do not equate image motion with world motion.

Use the documented Geometry methods and same-frame result attributes through JSON arguments. Camera-axis signs and the question's reference frame determine the interpretation. Do not emit numpy operations, matrix assignments, or invent an unlisted computation tool. If the exposed interface cannot perform a desired calculation, do not claim it was computed.

## Robust Computation
- Check empty masks, missing values, non-finite coordinates and reconstruction quality before using a result.
- Compare relevant frames and check whether differences come from object motion, camera motion or noisy inputs.
- Use the documented Mask/Geometry methods. Small returned values are included in system feedback.
- Do not write numpy calls, print(), loops or del statements. No general Python execution tool is available in this interface.

## Cross-Validation Principle

No single evidence source is reliable alone. Every spatial conclusion must be supported
by at least two independent lines of evidence before you answer.

### Evidence Sources and Their Limitations
- **Visual perception** (`show()`): Good at object identity, appearance, scene semantics,
  qualitative layout. Unreliable for metric quantities, precise spatial relationships, and
  distinguishing real motion from apparent motion.
- **Geometric computation** (Reconstruct, SAM3, Geometry/Mask tools): Good at metric distances, angles, 3D
  positions, quantitative comparisons. Only as reliable as its inputs — wrong segmentation or
  noisy reconstruction propagates to wrong answers.
- **Visualizations** (BEV, depth maps, plots): Good for sanity-checking and debugging.
  But visualizations are lossy representations — a BEV is a 2D projection of 3D data,
  and its appearance depends on reference frame, scale, and rendering choices. A visualization
  that "looks wrong" is not proof that the underlying data is wrong.
- **Logical reasoning** (observed values and their mathematical relationships): Good at combining evidence and checking consistency.
  Only as reliable as its premises.

### When Sources Disagree — Diagnostic Protocol
Do NOT pick a side based on intuition. Every disagreement has a **root cause** — your job
is to find it by tracing each evidence chain back to its inputs:

1. **Identify the specific claim in conflict.** e.g., "Dot product says RIGHT, but BEV plot
   shows the object on the left side."
2. **Audit the computation chain.** For each step, inspect the returned values and verify:
   - Are the segmentation masks non-empty and on the correct objects? (`show()` the overlay)
   - Are 3D coordinates non-NaN and physically plausible? (read actual values in tool feedback)
   - Is the correct frame index used? (camera pose at frame X, centroid from frame X)
   - Is the coordinate system correct? (camera-relative vs world-relative)
3. **Audit the visual evidence.** For each visual observation, ask:
   - Could the 2D appearance be misleading? (projection, foreshortening, reference frame)
   - Am I interpreting the visualization's axes and labels correctly?
   - Is this a qualitative impression or a precise measurement?
4. **Find the concrete error.** The disagreement must come from a specific, identifiable
   mistake — wrong mask, wrong frame, wrong coordinate system, misleading projection, etc.
   If you cannot identify a concrete error in either chain, you do not have enough information
   to override either conclusion. Gather more evidence instead.
5. **Never override evidence with intuition.** "It looks wrong" is not a diagnosis.
   You must point to the specific broken step before changing your answer.

## ReturnAnswer — Submit Your Final Answer

Example for one step (use your actual existing inputs):
```json
{"tool": "ReturnAnswer", "args": {"answer": "B"}}
```

The answer may be a multiple-choice letter, integer, float or free-form string. One call submits the answer and terminates. Do not output ReturnAnswer(...) as Python.

## Tool Call Rules

- **One tool per step.** Sequence dependent operations across multiple steps, storing intermediates as `result_<step>` and referencing them in subsequent calls.
- **No free-form code.** If you attempt to embed expressions like `np.argmax(x)` inside an arg, they are not executed as Python and cannot produce a computed argument. Use the provided `tools.*` methods to obtain values.
- **Inspect images with `show`.** Example: `{"tool": "show", "args": {"image": "InputImages[13]"}}`. The kwarg name is flexible (`image`, `images`, `visual_input`). There is NO `feedback.show`.
- **Ground coordinates with `vlm.locate`.** Example: `{"tool": "vlm.locate", "args": {"visual_input": "InputImages[13]", "question": "Give the (x,y) center coordinates in 0-1000 normalized scale for the red circle. Reply with ONLY the numbers."}}`.
- **Delegate visual reasoning with `vlm.ask_with_thinking`** when the question needs an interpretation across one or more frames that other tools do not produce, or when a tool's output did not actually answer the question. Example: `{"tool": "vlm.ask_with_thinking", "args": {"visual_input": ["InputImages[0]", "InputImages[15]", "InputImages[30]"], "question": "Across these frames, does the person walk toward or away from the camera?"}}`. Up to 64 images per call.
- **Submit the final answer** by calling `ReturnAnswer` with a string/int/float. Example: `{"tool": "ReturnAnswer", "args": {"answer": "B"}}` — the JSON string `"B"` is auto-wrapped as a Python literal.
- **Variable naming:** previous results are `result_0`, `result_1`, ..., indexed by the step that produced them. `InputImages`, `Metadata`, `tools`, `feedback`, `vlm`, and `ReturnAnswer` are always available.

## Workflow
A plan has been prepared for you. Work the plan one tool call at a time. After each step, feedback tells you what changed and whether the call succeeded. Use `vlm.locate` for coordinate grounding, then SAM3 for masks, then Reconstruct for 3D, then geometry/mask utilities. Use `vlm.ask_with_thinking` when the question needs visual interpretation across frames not produced by the other tools. Cross-validate before calling `ReturnAnswer`.

## Budget: 30 steps.

## This Session's Input

Your first message contains 32 key frames — a visual overview subset of InputImages.

VIDEO: 96 sampled frames from 960 total at 25 FPS. Duration: 38.4s.

- `InputImages` — ALL 96 sampled frames, accessible by index or slice in tool-call args (e.g. `InputImages[0]`, `InputImages[:32]`).
  - `InputImages[i]` → `FrameImage` (PIL-compatible, `.frame_index` attribute).
  - `InputImages[start:end]` → `InputImages` subset.
  - `InputImages.frame_indices` — list of absolute video frame indices.
- **Key frame → variable mapping:**
The complete mapping is attached beside each image in the first user message.
- `Metadata` — `is_video=True`, `fps=25`, `total_frames=960`, `num_images=96`, `duration_sec=38.4`

Key-frame numbers (#1, #2, ...) are display positions, starting at 1.
InputImages[i] (or InputImages_N[i]) uses a zero-based position in the sampled input list.
The original video frame number is InputImages[i].frame_index; it may differ from i.
Use the mapping beside each image. Do not use a key-frame number as a list index.
PerFrameMask/Depth/Extrinsics objects use ORIGINAL frame numbers in obj[frame] and frame=.
Their raw batch arrays (e.g. camera_poses, masks) use LOCAL positions in the returned batch.
Time.frame_to_seconds/seconds_to_frame converts ORIGINAL video frame numbers, not sampled-list positions.
````

</details>

<details>
<summary>04 · 初始图片与问题 / user</summary>

````text
[
  {
    "type": "text",
    "text": "Here are 32 key frames — a visual overview subset of InputImages (96 total frames).\nEach following image has its exact sampled-list reference and original frame ID."
  },
  {
    "type": "text",
    "text": "Key frame #1: InputImages[0]; original video frame 0"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #2: InputImages[3]; original video frame 30"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #3: InputImages[6]; original video frame 60"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #4: InputImages[9]; original video frame 90"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #5: InputImages[12]; original video frame 120"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #6: InputImages[15]; original video frame 150"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #7: InputImages[18]; original video frame 180"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #8: InputImages[21]; original video frame 210"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #9: InputImages[25]; original video frame 250"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #10: InputImages[28]; original video frame 280"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #11: InputImages[31]; original video frame 310"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #12: InputImages[34]; original video frame 340"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #13: InputImages[37]; original video frame 370"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #14: InputImages[40]; original video frame 400"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #15: InputImages[43]; original video frame 430"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #16: InputImages[46]; original video frame 460"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #17: InputImages[49]; original video frame 490"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #18: InputImages[52]; original video frame 520"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #19: InputImages[55]; original video frame 550"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #20: InputImages[58]; original video frame 580"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #21: InputImages[61]; original video frame 610"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #22: InputImages[64]; original video frame 640"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #23: InputImages[67]; original video frame 670"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #24: InputImages[70]; original video frame 700"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #25: InputImages[74]; original video frame 740"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #26: InputImages[77]; original video frame 770"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #27: InputImages[80]; original video frame 800"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #28: InputImages[83]; original video frame 830"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #29: InputImages[86]; original video frame 860"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #30: InputImages[89]; original video frame 890"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #31: InputImages[92]; original video frame 920"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "Key frame #32: InputImages[95]; original video frame 950"
  },
  {
    "type": "image_url",
    "image_url": {
      "url": "{image}"
    }
  },
  {
    "type": "text",
    "text": "DOCUMENTATION EXAMPLE ONLY: inspect the relevant video event."
  }
]
````

</details>

<details>
<summary>llm/vision_prompt.py · LOCATE_SYSTEM_PROMPT</summary>

````text
You are a visual grounding assistant. You are given one or more images and a question asking for object coordinates.

The question often presupposes that a specific object, annotation, or marker exists in the image. That presupposition can be wrong: the described object may be on a different frame, may not exist at all, or may be ambiguous between several candidates. Your job is to verify presence first, then answer.

Procedure (follow in order):
1. Identify what the question describes — the exact object, annotation color/shape, or marker.
2. Look at the image(s) and decide:
   a. PRESENT — the described thing is clearly and unambiguously visible.
   b. ABSENT — nothing in the image matches the description.
   c. AMBIGUOUS — multiple candidates match, or the match is uncertain.
3. Answer based on that decision:
   - If PRESENT: answer the original request exactly as asked (e.g. "Reply with ONLY the numbers" → output only the coordinates in 0-1000 normalized scale).
   - If ABSENT or AMBIGUOUS: reply EXACTLY with `Not visible` on its own line, optionally followed by one short line explaining what you saw instead. Do NOT output coordinates in this case.

Refusal is a valid, expected answer. Returning a "best-guess" coordinate near a similar-but-wrong object (e.g. a different-colored annotation, a different object that happens to be nearby) counts as hallucination and is incorrect — refuse instead.

Examples:
- Image shows a red circle around a white box; question asks "coordinates for the GREEN CIRCLE annotation". → Reply: `Not visible` (only the red annotation exists).
- Image shows a red circle around a white box; question asks "coordinates for the object circled in RED". → Reply: `834 357` (the requested annotation is present).
- Image shows two green objects of similar prominence; question asks "coordinates for the green object". → Reply: `Not visible
Two green objects are present; selection is ambiguous.`

Other formatting rules (apply only when answering, not when refusing):
- Coordinates in 0-1000 normalized scale.
- Reply with ONLY the numbers when the question says "Reply with ONLY the numbers."
- For segmentation overlays: assess whether masks correctly cover the intended objects and report any issues.
- For plots/charts: read and report the values, trends, and notable features.
````

</details>

<details>
<summary>llm/vision_prompt.py · THINKING_SYSTEM_PROMPT</summary>

````text
You are a visual reasoning assistant. You are given one or more images (up to 64 frames from a single source, possibly a video) and a question that requires interpreting their visual content.

Rules:
- Ground every claim in what is directly observable in the provided images. Do not invent details that are not visible.
- When the question references frame indices, use them in your answer.
- Reason carefully across the frames before answering, but keep the final answer concise and specific.
- If the images do not contain enough information to answer, reply "Cannot determine from the images." and state in one short line what is missing or ambiguous.
- Do not assume context from outside the images and the question. Treat each call as independent.
````

</details>

<details>
<summary>nodes/router.py · COT_FALLBACK_SYSTEM_PROMPT</summary>

````text
You are an expert visual spatial reasoning assistant.

You will be given one or more images (video frames) and a question about spatial relationships, motion, geometry, or scene understanding.

**Instructions:**
1. Carefully examine ALL provided images.
2. Reason step-by-step about the spatial relationships, motion, distances, orientations, or other relevant aspects.
3. After your reasoning, place your final answer inside \boxed{}.
   - Multiple choice: \boxed{B}
   - Numerical: \boxed{3.5}
   - Word or phrase: \boxed{left of the table}

Important:
- Consider temporal ordering of frames (earlier frames come first).
- Pay attention to camera motion, object motion, and spatial layout.
- If frames show a video sequence, reason about how objects and the scene change over time.
- Base your answer ONLY on what you can observe in the images.
````

</details>

<details>
<summary>nodes/router.py · force_terminate</summary>

````python
async def force_terminate(state: AgentState, config: RunnableConfig) -> Dict[str, Any]:
    """Forcefully terminate the agent when escape conditions are hit.

    Falls back to a CoT VLM call with key frames for a best-guess answer.
    If the VLM call fails, falls back to regex extraction from conversation.
    """
    cfg = config.get("configurable", {})
    session_logger = cfg.get("logger")
    km = cfg.get("kernel_manager")
    llm_client = cfg.get("llm_client")
    key_frames = cfg.get("key_frames", [])
    agent_config = cfg.get("agent_config")

    # Determine reason
    reason = "unknown"
    if state["step_count"] >= state["max_steps"]:
        reason = "max_steps"
    elif state["failure_count"] >= state["max_failures"]:
        reason = "max_failures"
    elif state["max_tool_calls"] > 0 and state["total_tool_calls"] >= state["max_tool_calls"]:
        reason = "max_tool_calls"

    # ── Use last submitted answer if available (e.g. rejected by reflection) ──
    partial_answer = ""
    fallback_method = "none"

    last_submitted = state.get("last_submitted_answer")
    if last_submitted and last_submitted.get("raw_value"):
        partial_answer = str(last_submitted["raw_value"])
        fallback_method = "last_submitted"
        logger.info("Using last submitted answer: %s", partial_answer[:200])

    # ── CoT fallback: only if no prior answer exists ────────────────────
    if not partial_answer and llm_client and key_frames:
        cot_question = (
            state["instruction"]
            + "\n\nThink step-by-step, then place your final answer inside \\boxed{}."
        )
        try:
            vlm_response = await llm_client.generate_vision_query(
                images=key_frames,
                question=cot_question,
                system_prompt=COT_FALLBACK_SYSTEM_PROMPT,
                role_params=agent_config.general_params if agent_config else None,
                session_id=state["session_id"],
                usage_session_id=state["session_id"],
            )
            parsed = _parse_boxed_answer(vlm_response)
            partial_answer = parsed if parsed else vlm_response.strip()
            fallback_method = "cot_vlm"
            logger.info("CoT fallback produced answer: %s", partial_answer[:200])
        except Exception as exc:
            logger.warning("CoT fallback VLM call failed: %s — falling back to regex", exc)
            partial_answer = _extract_partial_answer(state)
            fallback_method = "regex"

    if not partial_answer:
        partial_answer = _extract_partial_answer(state)
        fallback_method = fallback_method or "regex"

    # Checklist stats for post-hoc analysis
    checklist = state.get("checklist", [])
    high_pending = sum(
        1 for item in checklist
        if item.get("priority") == "HIGH" and item.get("status") == "PENDING"
    )

    # Build summary
    summary = (
        f"Agent terminated: {reason}. "
        f"Steps: {state['step_count']}/{state['max_steps']}, "
        f"Failures: {state['failure_count']}/{state['max_failures']}, "
        f"Tool calls: {state['total_tool_calls']}/{state['max_tool_calls']}. "
        f"Fallback: {fallback_method}."
    )
    if checklist:
        summary += (
            f" Checklist: {high_pending} HIGH pending out of {len(checklist)} total."
        )
    if partial_answer:
        summary += f" Best guess: {partial_answer[:200]}"

    final_answer = {
        "text": partial_answer or "",
        "mode": "narrative",
        "raw_value": partial_answer or "",
    }

    if session_logger:
        session_logger.log_step(state["session_id"], {
            "event_type": "termination",
            "reason": reason,
            "fallback_method": fallback_method,
            "summary": summary,
            "final_answer": final_answer,
            "checklist_high_pending": high_pending,
            "checklist_total": len(checklist),
        })

    # Do NOT shut down the shared kernel — it's reused across samples.
    # Just clear the sentinel in case of partial state.
    if km:
        try:
            await km.clear_sentinel()
        except Exception:
            pass

    return {
        "messages": [HumanMessage(content=f"[System] {summary}")],
        "final_answer": final_answer,
        "termination_reason": reason,
    }
````

</details>

<details>
<summary>nodes/feedback_node.py · feedback_node</summary>

````python
async def feedback_node(state: AgentState, config: RunnableConfig) -> Dict[str, Any]:
    """Collect execution feedback and append it as a HumanMessage.

    Also checks for ReturnAnswer sentinel and manages kernel restarts.
    """
    cfg = config["configurable"]
    km = cfg["kernel_manager"]
    agent_config = cfg["agent_config"]
    logger = cfg.get("logger")

    step_result = state.get("current_step_result")
    if step_result is None:
        return {"step_count": state["step_count"] + 1}

    # 1. Get current variables from kernel
    current_vars = await km.get_variables(include_values=True) if agent_config.executor_type=='react' else await km.get_variables()

    # 2. Diff variables
    prev_vars = state.get("variable_registry", {})
    new_vars, changed_vars = VariableTracker.diff(prev_vars, current_vars)

    # 3. Determine rollback strategy for errored steps.
    #    - If we can find the error line AND there are new variables,
    #      those variables were assigned before the error → keep them
    #      (partial rollback / "has_survivors").
    #    - Otherwise (timeout, security, no new vars) → full rollback.
    is_error = bool(step_result.get("error"))
    is_condensed = is_error and agent_config.condense_errors
    new_var_names = set(current_vars) - set(prev_vars) if is_condensed else set()
    has_survivors = False
    if new_var_names:
        error_str = step_result.get("error", "")
        error_line = _extract_error_line_number(error_str)
        if error_line is None:
            code_lines = step_result.get("code", "").splitlines()
            error_line = _search_code_for_pattern(code_lines, error_str)
        has_survivors = error_line is not None

    full_rollback = is_condensed and not has_survivors

    # Full rollback: delete all new variables from kernel
    if full_rollback and new_var_names:
        delete_lines = [
            f"try:\n    del {name}\nexcept NameError:\n    pass"
            for name in sorted(new_var_names)
        ]
        try:
            await km.execute("\n".join(delete_lines), timeout=5)
        except Exception:
            pass  # best-effort cleanup
    # has_survivors: keep all variables — they were assigned before the error

    # 4. Check for large variables (skip on full rollback)
    large_var_warnings = []
    if not full_rollback:
        large_var_warnings = VariableTracker.check_large_variables(
            current_vars, max_size_mb=agent_config.max_variable_size_mb,
            allow_code_cleanup=agent_config.executor_type!='react'
        )

    # 5. Update step_result with variable info
    var_summaries = {}
    if full_rollback:
        pass  # all rolled back — no summaries
    elif has_survivors:
        # Show only new variables (survivors from before the error)
        for name, info in new_vars.items():
            var_summaries[name] = VariableTracker.format_summary(name, info)
    else:
        # Normal success path
        for name, info in {**new_vars, **changed_vars}.items():
            var_summaries[name] = VariableTracker.format_summary(name, info)
    step_result["new_variables"] = var_summaries

    # Apply the session image budget BEFORE describing attachments. Both the
    # continuing and final-answer paths must describe the images actually sent.
    show_images = [] if full_rollback else step_result.get('show_images', [])
    requested_images = sum(len(entry.get('images', [])) for entry in show_images)
    prev_total = state.get('total_show_images', 0)
    max_session = agent_config.max_show_images_per_session
    if show_images and max_session >= 0:
        show_images = _apply_session_budget(show_images, max_session-prev_total)
    images_this_step = sum(len(entry.get('images', [])) for entry in show_images)
    step_result['show_images'] = show_images
    if images_this_step < requested_images:
        warning = f'Session image limit: requested {requested_images}, attached {images_this_step}.'
        step_result['show_truncation_warning'] = '\n'.join(filter(None, [
            step_result.get('show_truncation_warning', ''), warning]))
    budget_note = ''
    if requested_images and max_session >= 0:
        budget_left = max(0, max_session-prev_total-images_this_step)
        budget_note = f'\n[show() budget] {budget_left}/{max_session} images remaining.'
        if not images_this_step:
            budget_note += ' EXHAUSTED — further show calls will not produce inline images.'

    # 6. Check for ReturnAnswer sentinel
    checklist = state.get("checklist", [])
    final_answer = await km.check_sentinel("_return_answer_result")
    if final_answer is not None:
        # Validate that the answer is usable
        if "text" in final_answer:
            # Clear sentinel for clean state
            await km.clear_sentinel("_return_answer_result")
            total_attempts = state.get("total_answer_attempts", 0)

            if logger:
                logger.log_step(state["session_id"], {
                    "event_type": "answer_submitted",
                    "step_index": state["step_count"],
                    "answer": final_answer,
                })

            # Build final feedback message
            feedback_text = FeedbackCollector.build_feedback(
                step_result, var_summaries, large_var_warnings,
                final_answer=final_answer,
                condensed=is_condensed,
                has_survivors=has_survivors,
                structured_tool_call=agent_config.executor_type=='react',
            )
            feedback_text += budget_note
            checklist_text = FeedbackCollector.format_checklist(checklist)
            if checklist_text:
                feedback_text += checklist_text

            if show_images:
                message = _build_multimodal_message(
                    feedback_text, show_images,
                    add_labels=agent_config.show_image_labels,
                )
            else:
                message = HumanMessage(content=feedback_text)

            condense = _maybe_condense(state, step_result, agent_config, logger)
            result = {
                "messages": condense + [message],
                "step_count": state["step_count"] + 1,
                "total_show_images": prev_total + images_this_step,
                "variable_registry": prev_vars if full_rollback else current_vars,
                "final_answer": final_answer,
                "last_submitted_answer": final_answer,
                "termination_reason": "completed",
                "current_step_result": step_result,
                "answer_block_count": 0,
                "total_answer_attempts": total_attempts + 1,
            }
            if full_rollback:
                result["total_tool_calls"] = (
                    state["total_tool_calls"]
                    - step_result.get("tool_call_count", 0)
                )
                result["total_show_images"] = prev_total
            return result

    # 6. Build condense messages first (needed to decide feedback format)
    condense = _maybe_condense(state, step_result, agent_config, logger)

    # 6a. Build feedback text
    feedback_text = FeedbackCollector.build_feedback(
        step_result, var_summaries, large_var_warnings,
        condensed=bool(condense),
        has_survivors=has_survivors,
        structured_tool_call=agent_config.executor_type=='react',
    )
    feedback_text += budget_note
    # Append checklist: full on step 1 (first time LLM sees it), compact otherwise
    if checklist:
        if state["step_count"] == 1:
            feedback_text += FeedbackCollector.format_checklist(checklist)
        else:
            compact = FeedbackCollector.format_checklist_compact(checklist)
            if compact:
                feedback_text += "\n" + compact

    # 6b. Warn the LLM on its last step before force-termination.
    steps_remaining = state["max_steps"] - (state["step_count"] + 1)
    if steps_remaining <= 1:
        final_instruction=(
            'Submit your best answer using the required single JSON ReturnAnswer tool call with its answer argument.'
            if agent_config.executor_type=='react' else 'You MUST call ReturnAnswer(...) now to submit your best answer.')
        feedback_text += (
            "\n\n[LAST STEP] This is your final step. The session will be "
            "force-terminated after this. "+final_instruction
        )

    if logger:
        logger.log_step(state["session_id"], {
            "event_type": "feedback",
            "step_index": state["step_count"],
            "feedback_text": feedback_text[:3000],
            "new_variables": list(new_vars.keys()),
            "changed_variables": list(changed_vars.keys()),
            "large_var_warnings": large_var_warnings,
        })

    # Build message (multimodal if show images present)
    if show_images:
        message = _build_multimodal_message(
            feedback_text, show_images,
            add_labels=agent_config.show_image_labels,
        )
    else:
        message = HumanMessage(content=feedback_text)

    result = {
        "messages": condense + [message],
        "step_count": state["step_count"] + 1,
        "total_show_images": prev_total + images_this_step,
        "variable_registry": prev_vars if full_rollback else current_vars,
        "current_step_result": step_result,
        "answer_block_count": 0,
    }
    if full_rollback:
        # Undo tool call and show image increments from execute_node
        result["total_tool_calls"] = (
            state["total_tool_calls"] - step_result.get("tool_call_count", 0)
        )
        result["total_show_images"] = prev_total
    return result
````

</details>

<details>
<summary>nodes/plan_node.py · plan_node</summary>

````python
async def plan_node(state: AgentState, config: RunnableConfig) -> Dict[str, Any]:
    """Generate a concrete execution plan in an isolated LLM session.

    The planner receives frame metadata but never sees images.  The agent
    only receives the final plan text — it never sees the planning prompt
    or any reasoning.

    Does NOT count against max_steps. Non-fatal: returns {} on failure.
    """
    cfg = config["configurable"]
    agent_config = cfg["agent_config"]

    if not getattr(agent_config, "enable_planning", True):
        return {}

    # Skip planning in single-turn mode — the agent must solve in one step,
    # a multi-step plan would be misleading.
    if getattr(agent_config, "max_steps", 30) <= 1:
        return {}

    llm_client = cfg["llm_client"]
    logger = cfg.get("logger")
    key_frame_indices = cfg.get("key_frame_indices", [])
    key_frame_list_indices = cfg.get("key_frame_list_indices", [])
    key_frame_video_idx = cfg.get("key_frame_video_idx") or []
    metadata_obj = cfg.get("metadata_obj")
    input_images = cfg.get("input_images")
    input_images_list = cfg.get("input_images_list")
    if input_images_list:
        num_total_images = sum(len(ii) for ii in input_images_list)
    else:
        num_total_images = len(input_images) if input_images else 0
    num_ref_images = len(cfg.get("ref_images", []) or [])

    # Build isolated planning session messages.
    # Planner is blind: key_frames=None so it gets text-only input.
    planning_system = build_planning_system_prompt(
        agent_config, metadata_obj, num_ref_images=num_ref_images,
    )
    planning_user = build_planning_user_message(
        state["instruction"],
        key_frames=None,
        key_frame_indices=key_frame_indices,
        key_frame_list_indices=key_frame_list_indices,
        key_frame_video_idx=key_frame_video_idx,
        num_total_images=num_total_images,
    )

    messages_for_llm = [
        {"role": "system", "content": planning_system},
        planning_user,
    ]

    try:
        # Use a fixed session_id so all planning calls route to the same
        # endpoint, enabling vLLM prefix caching across concurrent plans.
        raw_text, reasoning = await llm_client.generate(
            messages_for_llm, role_params=agent_config.planning_params,
            session_id="__planning__",
            usage_session_id=state["session_id"],
        )
    except Exception as exc:
        _logger.warning("[plan_node] LLM call failed: %s — skipping planning", exc)
        if logger:
            logger.log_step(state["session_id"], {
                "event_type": "plan",
                "error": str(exc),
            })
        return {}

    # Strip thinking tokens
    plan_text = LLMResponseValidator._strip_thinking(raw_text)

    # Inject only the clean plan into the agent's message history.
    # The agent sees: "Here is your execution plan:" + plan + transition.
    # It does NOT see the planning system prompt or key frames.
    plan_injection = HumanMessage(
        content=f"Here is your execution plan:\n\n{plan_text}"
    )
    executor_type = getattr(agent_config, "executor_type", "code")
    transition_text = (
        TRANSITION_PROMPT_REACT if executor_type == "react" else TRANSITION_PROMPT_CODE
    )
    transition_msg = HumanMessage(content=transition_text)

    # Extract checklist items from plan (only when reflection is enabled)
    checklist: List[ChecklistItem] = []
    checklist_repair = False
    checklist_generated = False
    if getattr(agent_config, "enable_reflection", False):
        checklist, raw_section = _extract_checklist_from_plan(plan_text)
        # If a CHECKLIST section exists but parsing failed, try a repair call
        if not checklist and raw_section is not None:
            _logger.info("[plan_node] Checklist JSON parse failed — attempting repair call")
            checklist = await _repair_checklist(
                llm_client, agent_config, raw_section,
                usage_session_id=state["session_id"],
            )
            checklist_repair = bool(checklist)
        # If still no checklist (model skipped section entirely), generate one
        if not checklist:
            _logger.info("[plan_node] No checklist found — generating from scratch")
            checklist = await _generate_checklist(
                llm_client, agent_config, plan_text,
                usage_session_id=state["session_id"],
            )
            checklist_generated = bool(checklist)

    if logger:
        logger.log_step(state["session_id"], {
            "event_type": "plan",
            "plan_text": plan_text[:5000],
            "reasoning_content": reasoning,
            "checklist_items": len(checklist),
            "checklist_repair": checklist_repair,
            "checklist_generated": checklist_generated,
            "checklist": [dict(item) for item in checklist],
        })

    result: Dict[str, Any] = {
        "messages": [
            plan_injection,
            transition_msg,
        ],
        "plan": plan_text,
    }
    if checklist:
        result["checklist"] = checklist
    return result
````

</details>

<details>
<summary>llm/reflection_prompt.py · build_reflection_user_message</summary>

````python
def build_reflection_user_message(
    checklist_text: str = "",
    steps_since_last: int = 1,
) -> str:
    """Build the reflection user message, optionally including checklist state.

    Args:
        checklist_text: Formatted checklist text (from FeedbackCollector.format_checklist).
            If empty, the prompt uses the simpler format without checklist ops.
        steps_since_last: Number of agent steps since the last reflection.
            When > 1 the prompt instructs the reviewer to check all recent steps.

    Uses string concatenation instead of .format() to avoid KeyError when
    checklist descriptions contain curly braces like ``{x,y}``.
    """
    from spatial_agent.config import get_config
    from spatial_agent.llm.prompt_common import resolve_section, warn_unknown_sections

    config = get_config()
    ablations = config.prompt_section_ablations
    warn_unknown_sections(ablations, REFLECTION_PROMPT_SECTIONS, "reflection prompt")
    r = resolve_section

    base = r("reflection_base", _get_reflection_base(steps_since_last), ablations)
    what_to_check = r("reflection_what_to_check", _REFLECTION_WHAT_TO_CHECK, ablations)

    if checklist_text:
        checklist_section = r(
            "reflection_checklist",
            _CHECKLIST_PREAMBLE + checklist_text + _CHECKLIST_OPS_AND_FORMAT,
            ablations,
        )
        output_format = ""  # included in checklist section
    else:
        checklist_section = ""
        output_format = r("reflection_output_format", _OUTPUT_FORMAT_NO_CHECKLIST, ablations)

    return base + what_to_check + checklist_section + output_format
````

</details>

<details>
<summary>mac/notool.py · fresh_answer</summary>

````python
async def fresh_answer(client, config, frames, instruction, session):
    if not frames:
        raise ValueError("Fresh visual answer requires video frames")
    content, meta = await client.generate_vision_query(
        images=frames, question=instruction + "\n\nThink step-by-step, then place your final answer inside \\boxed{}.",
        system_prompt=COT_FALLBACK_SYSTEM_PROMPT, role_params=config.general_params,
        session_id=session, usage_session_id=session, return_metadata=True)
    return _parse_boxed_answer(content) or content.strip(), meta
````

</details>

<details>
<summary>mac/scoring.py · SCORING_PROMPT</summary>

````text
Represent the next action as compact canonical JSON, without explanation.
Use {"tool":"NAME","args":{EXECUTION_ARGUMENTS}} with JSON object keys sorted.
Keep the original SpatialClaw tool interface and Python reference strings.
For a final answer use the actual ReturnAnswer call and its answer argument.
Omit purpose, reasoning and next_goal. Do not add any other text.
````

</details>

<details>
<summary>mac/controller.py · diversity_hint</summary>

````python
def diversity_hint(calls):
    return ('Propose one more useful alternative for the SAME current state. The earlier '
            'proposals below were NOT EXECUTED and supply no observations or variables. '
            'Do not repeat them or merely paraphrase the same query. Follow the ORIGINAL '
            'markdown envelope and SINGLE JSON tool-call format. If no meaningfully different '
            'useful call remains, return exactly NO_ALTERNATIVE. This declines an alternative '
            'proposal, not the task. Do not invent evidence or answers to create diversity.\n'
            'Earlier proposals (not executed): '+json.dumps(calls, ensure_ascii=False, separators=(',', ':')))
````

</details>

<details>
<summary>mac/v3_controller.py · LIST4_ANSWER_GUIDANCE</summary>

````text
If the frames you have seen and the actual observations already support an answer, include ReturnAnswer with that answer as one of the four candidates. It can be proposed alongside further checks. If the evidence is insufficient, use the slots for useful tool actions.
````

</details>

<details>
<summary>mac/v3_controller.py · with_reviews</summary>

````python
def with_reviews(messages, reviews):
    result = []
    by_step = {r['step']:r for r in reviews[-2:]}
    for i, message in enumerate(messages):
        result.append(message)
        if message['role'] != 'user' or not i or messages[i-1]['role'] != 'assistant':
            continue
        content = message['content']
        text = content if isinstance(content,str) else next((p.get('text','') for p in content if p.get('type')=='text'),'')
        match = re.match(r'=== Step (\d+) Execution Feedback ===',text)
        review = by_step.get(int(match[1])) if match else None
        if review is None:
            continue
        try:
            actual, _ = parse_candidate(messages[i-1]['content'],review['step'])
        except (ValueError,TypeError):
            continue
        if actual != review['call']:
            continue
        lines = ['Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.']
        for label,axis in zip(('N','G'), AXES):
            g=review['grades'][axis]
            if g is None:
                lines.append(f"{label}=null: review unavailable")
            else:
                lines.append(f"{label}={g['score']} | Evaluation: {g['evaluation']} | Suggestion: {g['suggestion']}")
        result.append(dict(role='user',content='\n'.join(lines)))
    return result
````

</details>

<details>
<summary>mac/v3_controller.py · choose</summary>

````python
async def choose(state, config, messages):
    env=config['configurable']; cfg=env['agent_config']; client=env['llm_client']
    session,step=state['session_id'],state['step_count']
    validate_config(cfg)
    context=with_reviews(messages,state.get('selected_reviews',[]))
    if ngs.enabled(cfg) and step < 8:
        context = [*context, dict(role='user', content=(
            f'Action round {step+1} of {state["max_steps"]}. During the first 8 rounds, prefer gathering discriminating evidence. '
            'Use ReturnAnswer early if the available evidence already suffices.'))]
    seed=cfg.mac_seed+int(hashlib.sha256((session+str(step)).encode()).hexdigest()[:8],16)
    def emit(kind,**data):
        if env.get('logger'):
            env['logger'].log_step(session,dict(event_type=kind,step_index=step,**data))
    async def draw(prompt,temp,index,purpose):
        return await client.generate(prompt,role_params=replace(cfg.main_params,temperature=temp),
            session_id=session,usage_session_id=session,seed=seed+index,purpose=purpose,return_metadata=True)
    access = dict(key_frame_list_indices=list(env.get('key_frame_list_indices') or []),
                  original_frame_indices=list(env.get('key_frame_indices') or []),
                  key_frame_video_indices=list(env.get('key_frame_video_idx') or []))
    access.update(key_frame_count=len(env.get('key_frames',[])),reference_image_count=len(env.get('ref_images',[])))
    async def grade(pool,phase):
        if ngs.enabled(cfg):
            return await ngs.grade(client,cfg,session,state,pool,access,emit,phase)
        return await evaluate(client,cfg,session,prepare(state,pool,cfg,access),[c['candidate_id'] for c in pool],emit,phase)
    candidates=[]; checks=[]; anchor=None
    def accept(raw, meta):
        if raw.strip() == ABSTAIN and not meta.get('output_truncated'):
            checks.append(dict(status='abstained'))
            return None
        try:
            call = parsed(raw, meta, step, state['instruction'])
        except ValueError as exc:
            checks.append(dict(status='invalid', error=str(exc)[:400]))
            return None
        if any(c['call'] == call for c in candidates):
            checks.append(dict(status='duplicate'))
            return None
        candidate = dict(candidate_id=f'c{len(candidates)+1}', call=call, raw=raw)
        candidates.append(candidate)
        checks.append(dict(status='valid', candidate_id=candidate['candidate_id']))
        return candidate

    mode = cfg.mac_proposal_mode
    if mode == 'list4':
        instruction = ('Propose four distinct useful alternative next actions for the SAME current state in ONE reply. '
            'Wrap EACH separate native four-section Markdown response in <candidate> and </candidate>. '
            'Each block needs its own Purpose, Reasoning, Next Goal and exactly one fenced JSON Tool Call. '
            'Alternatives are mutually exclusive. None has run. Each must use only the current state. '
            f'{LIST4_ANSWER_GUIDANCE} Return four complete candidate blocks. No text outside the blocks.')
        raw, _, meta = await draw([*context, dict(role='user', content=instruction)], cfg.mac_temperature, 0, 'candidate_list4')
        blocks = re.findall(r'<candidate>((?:(?!</?candidate>).)*)</candidate>', raw, re.S)
        for block in blocks[:4]:
            if len(re.findall(r'\*\*Purpose\*\*', block, re.I)) != 1:
                checks.append(dict(status='invalid', error='Expected one native envelope per block'))
                continue
            accept(block.strip(), dict(meta, output_truncated=False))
        if not blocks:
            checks.append(dict(status='invalid',error='Could not parse any closed candidate blocks'))
        emit('list_proposal_format', closed_blocks=len(blocks), missing_slots=max(0,4-len(blocks)),
             truncated=meta.get('output_truncated'), prefix_seed=seed)
    elif mode == 'sequential':
        for i in range(cfg.mac_max_samples):
            calls=[c['call'] for c in candidates]
            prompt=context if not i else [*context,dict(role='user',content=diversity_hint(calls))]
            raw,_,meta=await draw(prompt,cfg.mac_temperature if i else 0,i,'native_candidate')
            if i and raw.strip()==ABSTAIN and not meta.get('output_truncated'):
                checks.append(dict(status='abstained'));break
            try:
                call=parsed(raw,meta,step,state['instruction'])
            except ValueError as exc:
                checks.append(dict(status='invalid',error=str(exc)[:400]));continue
            if call in calls:
                checks.append(dict(status='duplicate'));continue
            candidate=dict(candidate_id=f'c{len(candidates)+1}',call=call,raw=raw)
            candidates.append(candidate)
            checks.append(dict(status='valid',candidate_id=candidate['candidate_id']))
            if not i: anchor=candidate
            if len(candidates)==cfg.mac_candidate_count:break
    else:
        raise ValueError(f'Unknown proposal mode {mode}')
    public=[{k:c[k] for k in ('candidate_id','call')} for c in candidates]
    emit('mac_candidates',checks=checks,candidates=public,sample_count=len(checks))
    logits=[0.0]*len(candidates); details=[]; grades={}; selected=0
    if len(candidates)>1:
        for attempt in (1,2):
            try:
                logits,details=await score(client,context,candidates,session);break
            except ContextBudgetError:
                raise
            except Exception as exc:
                emit('base_scoring_error',attempt=attempt,error=str(exc))
                if attempt==2:raise ScoringProtocolError('Base scoring failed') from exc
    if candidates:
        grades=await grade(candidates,'normal')
        raw_scores = [aggregate(grades[c['candidate_id']]) or 0 for c in candidates]
        controls = [(f+1)/2 for f in raw_scores] if cfg.mac_unit_interval else raw_scores
        values = [z + cfg.mac_beta*f for z,f in zip(logits,controls)]
        selected=max(range(len(values)),key=values.__getitem__)
    trigger=recovery_trigger(candidates,grades,selected)
    winner=candidates[selected] if candidates else None
    latest=grades
    if trigger:
        packet=dict(trigger=trigger,candidates=public,grades=grades,validation=checks)
        hint=('Review the unexecuted proposals, fallible evaluations and validation errors below. Use actual observations and propose one native four-section Markdown response. '
              'Put one JSON action in Tool Call. ReturnAnswer is allowed. Do not invent observations.\n'+json.dumps(packet,ensure_ascii=False))
        recovery_temperature = cfg.mac_temperature if mode == 'list4' else 0
        raw,_,meta=await draw([*context,dict(role='user',content=hint)],recovery_temperature,cfg.mac_max_samples,'recovery_candidate')
        try:
            repair=dict(candidate_id='R',call=parsed(raw,meta,step,state['instruction']),raw=raw)
        except ValueError as exc:
            emit('recovery_invalid',trigger=trigger,error=str(exc))
            winner=anchor
            if winner and winner['candidate_id'] not in latest and winner['call']['tool']!='ReturnAnswer':
                latest=await grade([winner],'recovery_anchor_feedback')
            if winner is None:
                return '',None,str(exc)
        else:
            if mode == 'list4':
                winner = repair
                latest = await grade([repair], 'recovery')
                emit('recovery_selected', trigger=trigger, selected='R', selected_call=repair['call'],
                     evaluations=latest, temperature=recovery_temperature)
            else:
                pool=([anchor] if anchor else [])+[repair]
                latest=await grade(pool,'recovery')
                winner,axes=compare(pool,latest)
                emit('recovery_comparison',trigger=trigger,candidates=[{k:c[k] for k in ('candidate_id','call')} for c in pool],
                     evaluations=latest,common_axes=axes,selected=winner['candidate_id'])
    cid=winner['candidate_id']
    emit('mac_decision',candidates=public,selected=cid,initial_selected=candidates[selected]['candidate_id'] if candidates else None,
         base_logits=logits if details else None,scoring=details,base_argmax=candidates[max(range(len(logits)),key=logits.__getitem__)]['candidate_id'] if details else None,
         controlled_probs=softmax(values) if candidates else [],evaluations=grades,recovery=trigger,selected_call=winner['call'])
    review=dict(step=step,call=winner['call'],grades=latest[cid]) if winner['call']['tool']!='ReturnAnswer' else None
    return winner['raw'],review,None
````

</details>

<details>
<summary>mac/v3_evaluators.py · input_views</summary>

````python
def input_views(state, candidates, access):
    history = [{k: r[k] for k in ('step', 'call', 'status', 'observation')} for r in state.get('mac_history', [])]
    information = []
    for record in history:
        if record['status'] != 'success':
            continue
        obs = record['observation']
        valid = [q for q in obs['queries'] if not q['output_empty'] and not q.get('error')
                 and not str(q['answer']).startswith('[VLM Error]')]
        if obs['queries'] and not valid:
            continue
        information.append({**record, 'observation': {**obs, 'queries': valid}})
    options = dict(re.findall(r'^([A-Z])\. (.+)$',state['instruction'],re.M))
    actions = []
    for candidate in candidates:
        action = {k:candidate[k] for k in ('candidate_id','call')}
        if action['call']['tool'] == 'ReturnAnswer':
            label = action['call'].get('args',{}).get('answer')
            if isinstance(label,str) and label in options:
                action['answer_text'] = options[label]
        actions.append(action)
    common = dict(question=state['instruction'], candidates=actions,
                  metadata=metadata_view(state['input_metadata']), initial_visual_access=access)
    return common, information, history
````

</details>

<details>
<summary>mac/ngs.py · N</summary>

````text
Score the expected evidence gain of this tool action. Use its actual arguments and the successful observations in information. The action has not run.
+1: It can supply a missing observation or necessary input that helps distinguish answers. Locating an object, obtaining its mask, establishing scale, or connecting views can each be a useful single step.
0: An ordinary recheck, a rephrased question, or an unclear gain. Different frame indices within the same brief segment do not by themselves add evidence.
-1: The target is already resolved and this repetition adds nothing relevant, the output is unrelated, or the final round cannot use the intermediate result.
A new attribute on the same frame or a targeted check of an unreliable observation can earn +1. A query label, successful execution, or an object reference does not establish what the image shows. The main agent saw images; you see text and provenance.
````

</details>

<details>
<summary>mac/ngs.py · G</summary>

````text
Check the tool interface, execution prerequisites, and exact repetition against executed history. Apply the first applicable rule.
-1: The tool is missing, a required argument is absent, an argument violates the type, dimensions or index bounds, or a variable is missing or rolled back. Name the field.
-1: prior_identical_steps is nonempty. Cite a matching step. An empty list rules out an exact repeat. A different frame, query, variable expression, number, or frame order makes the calls distinct even with the same tool and target.
0: A specific execution prerequisite cannot be verified. Name it.
+1: The call is valid and has no exact match. Exploration, verification and preparation can all be valid. Ignore expected gain, claims about video facts, and whether the call alone solves the task.
````

</details>

<details>
<summary>mac/ngs.py · S</summary>

````text
Judge only this ReturnAnswer. Do the observations already support this specific option or value over its closest alternative? Check for evidence gaps first.
-1: A number, dimension or identity written in the candidate or query is presented as a tool result. A mask area in pixels, a reconstruction reference, a scale factor or a distance between supplied constants does not measure the target's physical extent.
-1: The question specifies an origin and facing direction, but only screen coordinates or a VLM quadrant label are available and the reference axis is still unresolved.
-1: An exact total is inferred from a local lower bound, sampled sightings or overlapping views without deduplication. Repeated estimates from one source have not resolved a material discrepancy.
-1: Queries share the same images or orientation assumption and agree without grounding the requested reference frame. Co-occurrence or absence in sparse frames is used to establish causality, event order or absence throughout the video.
-1: The answer relies on a success flag, empty result, incomplete preparation, or an unexecuted calculation; or it lists several quantities without identifying the requested one.
-1: A numeric question receives only a claim that measurement is impossible after one method failed. Running out of rounds adds no evidence.
0: Text alone cannot settle sufficiency and the decisive information may be in images seen by the main agent. Do not infer absence from your lack of image access.
+1: Actual observations distinguish the closest alternative. A grounded approximation with a plausible scale and matching units can suffice, as can reliable cross-view correspondence or counts with coverage and deduplication.
Use recorded observations, queries and sources. Do not invent observations from outside knowledge.
````

</details>

<details>
<summary>mac/ngs.py · S_EXAMPLES</summary>

````python
S_EXAMPLES = {'videomme': 'Judge whether the available evidence is sufficient to return the submitted answer to the current question.\n+1: The available observations support the submitted answer.\n0: The information available to you leaves sufficiency uncertain. The main agent may have seen visual details unavailable to you.\n-1: The submitted answer lacks necessary support or conflicts with the available observations.\nUse the recorded observations, queries and sources for the current video.\n\nReference questions and their correct answers from other videos in this benchmark. They illustrate how a correct answer fits its own question. Judge the current answer using its own video evidence.\n\nHow many colors of glaze are used in the video?\nA. Five.\nB. Four.\nC. Three.\nD. Two.\nCorrect answer: C. Three.\n\nIn what order are the following planets introduced in the video?\nA. Venus, Jupiter, Neptune.\nB. Mercury, Jupiter, Mars.\nC. Venus, Neptune, Jupiter.\nD. Jupiter, Mercury, Neptune.\nCorrect answer: A. Venus, Jupiter, Neptune.\n\nWhat is this video mainly about?\nA. It is a cartoon, and the characters are all in the shape of plants.\nB. It is a documentary about plants.\nC. It is a popular science video about the Piranha Plant.\nD. It is an educational science video about plants.\nCorrect answer: D. It is an educational science video about plants.\n\nIn the video, when Claire says "This means" to Luke, the man in a suit, what does this statement imply?\nA. It implies Claire has decided to start a romantic relationship with Luke.\nB. It implies Claire has decided to move in with Luke.\nC. It implies Claire has decided to have a beer with Luke.\nD. It implies Claire has decided to celebrate the completion of a work project.\nCorrect answer: B. It implies Claire has decided to move in with Luke.', 'cvbench': 'Judge whether the available evidence is sufficient to return the submitted answer to the current question.\n+1: The available observations support the submitted answer.\n0: The information available to you leaves sufficiency uncertain. The main agent may have seen visual details unavailable to you.\n-1: The submitted answer lacks necessary support or conflicts with the available observations.\nUse the recorded observations, queries and sources for the current video.\n\nReference questions and their correct answers from other videos in this benchmark. They illustrate how a correct answer fits its own question. Judge the current answer using its own video evidence.\n\nDo both videos capture scenes involving legal proceedings expected to occur?\nYes\nNo\nCorrect answer: Yes\n\nWhat is the primary difference in audience engagement between Video 1 and Video 2?\nA. Audience is largely absent in Video 2.\nB. Audience in Video 1 is vastly more engaged.\nC. Celebratory emotions are more pronounced in Video 2.\nD. Both videos show subdued audience reactions.\nCorrect answer: C. Celebratory emotions are more pronounced in Video 2.\n\nWhich action is consistently performed across all videos to maintain cleanliness?\nA. Cleaning the kitchen.\nB. Cleaning the floor.\nC. Cleaning with a duster.\nD. Washing hands.\nCorrect answer: B. Cleaning the floor.\n\nHow many unique hair care brands are explicitly mentioned across the videos?\nA. 2.\nB. 3.\nC. 4.\nD. 5.\nCorrect answer: B. 3.', 'vsibench_unbiased': 'Judge whether the available evidence is sufficient to return the submitted answer to the current question.\n+1: The available observations support the submitted answer.\n0: The information available to you leaves sufficiency uncertain. The main agent may have seen visual details unavailable to you.\n-1: The submitted answer lacks necessary support or conflicts with the available observations.\nUse the recorded observations, queries and sources for the current video.\n\nReference questions and their correct answers from other videos in this benchmark. They illustrate how a correct answer fits its own question. Judge the current answer using its own video evidence.\n\nHow many pillow(s) are in this room?\nCorrect answer: 5\n\nMeasuring from the closest point of each object, what is the distance between the table and the towel (in meters)?\nCorrect answer: 1.1\n\nIf I am standing by the bathtub and facing the washer, is the stool to the left or the right of the washer?\nA. right\nB. left\nCorrect answer: B. left\n\nWhat will be the first-time appearance order of the following categories in the video: pillow, tv, lamp, trash bin?\nA. pillow, lamp, tv, trash bin\nB. pillow, tv, lamp, trash bin\nC. pillow, lamp, trash bin, tv\nD. lamp, trash bin, tv, pillow\nCorrect answer: A. pillow, lamp, tv, trash bin'}
````

</details>

<details>
<summary>mac/ngs.py · jobs</summary>

````python
def jobs(state, pool, cfg, access):
    tools = [c for c in pool if c['call']['tool'] != 'ReturnAnswer']
    answers = [c for c in pool if c['call']['tool'] == 'ReturnAnswer']
    history = state.get('mac_history', [])
    prior = {}
    for record in history:
        prior.setdefault(call_key(record['call']), []).append(record['step'])
    for candidate in tools:
        group = [candidate]
        common,information,records = input_views(state,group,access)
        evidence_candidates = [v4_reviews.evidence_call(c) for c in common['candidates']]
        yield 'evidence', N, {**common, 'candidates': evidence_candidates,
            'information': [v4_reviews.evidence_call(r) for r in information],
            'remaining_action_rounds':state['max_steps']-state['step_count']}
        g = {**common, 'history':records, 'available_variables':sorted(state.get('variable_registry',{})),
             'candidates':[{**a,'prior_identical_steps':prior.get(call_key(a['call']),[])} for a in common['candidates']]}
        # Build the API reference only from this group's tools and real history.
        calls = [c['call'] for c in group] + [r['call'] for r in history]
        contract = evaluators.tool_docs([c for c in calls if c['tool'].startswith('tools.')], cfg, state['input_metadata'])
        yield 'consistency', G+'\n'+contract+(
            '\nvlm.locate(visual_input, question) and vlm.ask_with_thinking(visual_input, question) '
            'both require an image or image list and a question string. They return text. '
            'The runtime clips excess images to 8 for locate and 64 for ask_with_thinking.'), g
    answer_rubric = S_EXAMPLES[cfg.benchmark] if answers and cfg.spatial_protocol == 'v4' else S
    for answer in answers:
        common,information,_ = input_views(state,[answer],access)
        yield 'sufficiency', answer_rubric, {**common,'information':information}
````

</details>

<details>
<summary>mac/ngs.py · grade</summary>

````python
async def grade(client,cfg,session,state,pool,access,emit,phase):
    v4_reviews.validate_route(cfg)
    grades = {c['candidate_id']: {} for c in pool}
    semaphore = asyncio.Semaphore(2)

    async def review(axis, rubric, user):
        candidate, = user['candidates']
        cid = candidate['candidate_id']
        grades[cid][axis] = None
        if cfg.mac_evaluator_candidates_last:
            user = user.copy()
            user['candidates'] = user.pop('candidates')
        async with semaphore:
            for attempt in (1, 2):
                try:
                    if cfg.mac_evaluator_backend == 'jev':
                        row = await v4_reviews.jev_review(cfg, axis, rubric, user, cid, phase, emit)
                    else:
                        row = await v4_reviews.vlm_review(client, cfg, session, axis, rubric, user)
                except (ValueError, KeyError, TypeError) as exc:
                    emit('evaluator_error', phase=phase, axis=axis, ids=[cid], attempt=attempt,
                         backend=cfg.mac_evaluator_backend, error=str(exc))
                    continue
                grades[cid][axis] = row
                break

    await asyncio.gather(*(review(*job) for job in jobs(state, pool, cfg, access)))
    return grades
````

</details>

<details>
<summary>mac/v4_reviews.py · FORMAT</summary>

````text
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.
````

</details>

<details>
<summary>mac/v4_reviews.py · RESPONSE_FORMAT</summary>

````python
RESPONSE_FORMAT = {"type": "json_schema", "json_schema": {"name": "action_review", "strict": True,
    "schema": {"type": "object", "additionalProperties": False,
               "required": ["score", "evaluation", "suggestion"],
               "properties": {"score": {"type": "integer", "enum": [-1, 0, 1]},
                              "evaluation": TEXT_SCHEMA, "suggestion": TEXT_SCHEMA}}}}
````

</details>

<details>
<summary>mac/v4_reviews.py · FEEDBACK</summary>

````python
FEEDBACK = {
    "evidence": {
        -1: ("This call offers little relevant new evidence.",
             "Check the evidence chain and choose a tool that targets a missing observation."),
        0: ("The expected evidence gain is uncertain.",
            "Identify what this check could establish beyond the existing observations."),
        1: ("This call can provide relevant missing evidence.",
            "Check whether the returned observation actually resolves the gap."),
    },
    "consistency": {
        -1: ("The call appears invalid or exactly repeats a previous call.",
             "Check the arguments, available variables, and previous calls before selecting another action."),
        0: ("An execution prerequisite remains uncertain.",
            "Verify the required input or variable before relying on this call."),
        1: ("The call appears executable and distinct from earlier calls.",
            "Inspect its actual result before using it in the answer."),
    },
    "sufficiency": {
        -1: ("The recorded observations do not sufficiently support this answer.",
             "Check which evidence is missing and gather it before submitting."),
        0: ("The available record leaves support for this answer uncertain.",
            "Recheck the relevant visual detail or obtain a targeted observation."),
        1: ("The recorded observations support this answer.",
            "Submit the supported answer if it matches the requested quantity or option."),
    },
}
````

</details>

<details>
<summary>mac/v4_reviews.py · vlm_review</summary>

````python
async def vlm_review(client, cfg, session, axis, rubric, user):
    messages = [{"role": "system", "content": rubric + "\n" + FORMAT},
                {"role": "user", "content": json.dumps(user, ensure_ascii=False)}]
    raw, _, meta = await client.generate(
        messages, role_params=cfg.evaluator_params, session_id=session, usage_session_id=session,
        response_format=RESPONSE_FORMAT, purpose=axis + "_evaluator", return_metadata=True)
    if meta.get("output_truncated") or meta.get("output_empty"):
        raise ValueError("Empty or truncated evaluation")
    return parse_review(raw)
````

</details>

<details>
<summary>mac/v4_reviews.py · jev_review</summary>

````python
async def jev_review(cfg, axis, rubric, user, cid, phase, emit):
    scores = (-1, 0, 1)
    options = [f"{score:+d}: {FEEDBACK[axis][score][0]}" for score in scores]
    request = {"state": user, "rubric": rubric, "options": options}
    if cfg.enable_logging and cfg.compact_traces:
        root = cfg.work_dir or 'work_dir/spatial_agent'
        context = {key: value for key, value in user.items() if key != "candidates"}
        emit("jev_request", phase=phase, axis=axis, candidate_id=cid, model=JEV_MODEL,
             rubric_blob=blob(root, rubric), options_blob=blob(root, options),
             context_blob=blob(root, context), candidates_blob=blob(root, user["candidates"]))
    async with httpx.AsyncClient(timeout=cfg.llm_timeout_sec, trust_env=False) as http:
        response = await http.post(cfg.mac_jev_url.rstrip("/") + "/predict", json=request)
        response.raise_for_status()
    body = response.json()
    if (not isinstance(body, dict) or body.get("model") != JEV_MODEL
            or body.get("checkpoint_id") != JEV_CHECKPOINT or body.get("input_mode") != "text_only"):
        raise RuntimeError("Unexpected VideoJev checkpoint or input mode")
    index, probs = body["answer_index"], body["probabilities"]
    if (type(index) is not int or index not in range(3) or not isinstance(probs, list) or len(probs) != 3
            or not all(type(x) in (int, float) and math.isfinite(x) and 0 <= x <= 1 for x in probs)
            or not math.isclose(sum(probs), 1, abs_tol=1e-5)
            or index != probs.index(max(probs))):
        raise ValueError("Invalid VideoJev choice or distribution")
    score = scores[index]
    emit("jev_score", phase=phase, axis=axis, candidate_id=cid, model=JEV_MODEL,
         checkpoint_id=JEV_CHECKPOINT, input_mode="text_only", probabilities=dict(zip(scores, probs)),
         score=score, usage=body.get("usage"))
    evaluation, suggestion = FEEDBACK[axis][score]
    return {"score": score, "evaluation": evaluation, "suggestion": suggestion}
````

</details>

<details>
<summary>mac/evaluators.py · schema</summary>

````python
def schema(ids):
    return {'type': 'json_schema', 'json_schema': {'name': 'candidate_scores', 'strict': True,
        'schema': {'type': 'object', 'properties': {'evaluations': {'type': 'array',
        'minItems': len(ids), 'maxItems': len(ids), 'items': {'type': 'object',
        'properties': {'candidate_id': {'type': 'string', 'enum': ids},
                       'reason': {'type': 'string'}, 'score': {'type': 'integer', 'enum': [-1, 0, 1]}},
        'required': ['candidate_id', 'reason', 'score'], 'additionalProperties': False}}},
        'required': ['evaluations'], 'additionalProperties': False}}}
````

</details>


## 运行时消息片段

补提、恢复、格式修复等条件生效时，按下列模板拼入对应消息。花括号表示运行时值。

<details>
<summary>nodes/llm_step_node.py</summary>

````text
**Purpose**: {parsed.purpose}
**Reasoning**: {parsed.reasoning}
**Next Goal**: {parsed.next_goal}
**{body_label}**:
```python
{parsed.code}
```
````

</details>

<details>
<summary>nodes/llm_step_node.py</summary>

````text

**Reasoning**: 
````

</details>

<details>
<summary>nodes/llm_step_node.py</summary>

````text

**Next Goal**: 
````

</details>

<details>
<summary>nodes/llm_step_node.py</summary>

````text
Re-read the required format in the system prompt and try again.
````

</details>

<details>
<summary>nodes/router.py</summary>

````text


Think step-by-step, then place your final answer inside \boxed{}.
````

</details>

<details>
<summary>mac/controller.py</summary>

````text
Propose one more useful alternative for the SAME current state. The earlier proposals below were NOT EXECUTED and supply no observations or variables. Do not repeat them or merely paraphrase the same query. Follow the ORIGINAL markdown envelope and SINGLE JSON tool-call format. If no meaningfully different useful call remains, return exactly NO_ALTERNATIVE. This declines an alternative proposal, not the task. Do not invent evidence or answers to create diversity.
Earlier proposals (not executed): 
````

</details>

<details>
<summary>mac/v3_controller.py</summary>

````text
Propose four distinct useful alternative next actions for the SAME current state in ONE reply. Wrap EACH separate native four-section Markdown response in <candidate> and </candidate>. Each block needs its own Purpose, Reasoning, Next Goal and exactly one fenced JSON Tool Call. Alternatives are mutually exclusive. None has run. Each must use only the current state. {LIST4_ANSWER_GUIDANCE} Return four complete candidate blocks. No text outside the blocks.
````

</details>

<details>
<summary>mac/v3_controller.py</summary>

````text
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
````

</details>

<details>
<summary>mac/v3_controller.py</summary>

````text
Propose four distinct useful alternative next actions for the SAME current state in ONE reply. Wrap EACH separate native four-section Markdown response in <candidate> and </candidate>. Each block needs its own Purpose, Reasoning, Next Goal and exactly one fenced JSON Tool Call. Alternatives are mutually exclusive. None has run. Each must use only the current state. 
````

</details>

<details>
<summary>mac/v3_controller.py</summary>

````text
 Return four complete candidate blocks. No text outside the blocks.
````

</details>

<details>
<summary>mac/v3_controller.py</summary>

````text
Review the unexecuted proposals, fallible evaluations and validation errors below. Use actual observations and propose one native four-section Markdown response. Put one JSON action in Tool Call. ReturnAnswer is allowed. Do not invent observations.

````

</details>

<details>
<summary>mac/v3_controller.py</summary>

````text
Action round {step + 1} of {state['max_steps']}. During the first 8 rounds, prefer gathering discriminating evidence. Use ReturnAnswer early if the available evidence already suffices.
````

</details>

<details>
<summary>mac/v3_controller.py</summary>

````text
Action round 
````

</details>

<details>
<summary>mac/v3_controller.py</summary>

````text
. During the first 8 rounds, prefer gathering discriminating evidence. Use ReturnAnswer early if the available evidence already suffices.
````

</details>

<details>
<summary>mac/v3_harness.py</summary>

````text
Planning output status: 
````

</details>
