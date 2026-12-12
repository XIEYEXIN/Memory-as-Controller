# MuSEAgent · 图像问答与 MaC v3

**当前主版本为 `v3-lanes`，基础版本为 `v3-new`。** 两者沿用 MuSEAgent 的原生工具执行、图像引用和历史反馈。本分支还提供 `react` 和 `notool` 两条基线。实验结果与模型保存在本地。

[MuSEAgent 论文](https://arxiv.org/abs/2603.27813) · [作者数据](https://huggingface.co/datasets/ShijianW01/MuSEAgent-Eval) · [CV-Bench](https://huggingface.co/datasets/nyu-visionx/CV-Bench) · [BLINK](https://huggingface.co/datasets/BLINK-Benchmark/BLINK)

## 两种 MaC v3

| 入口 | 首提 | 后续提案 | 遇到 NO_ALTERNATIVE |
|---|---|---|---|
| **v3-lanes** | T=0 | T=1，每次指定一个可能的证据缺口 | 跳过当前方向，继续下一个方向 |
| v3-new | T=0 | T=1，要求提出不同且有用的动作 | 补提阶段停止采样 |

`v3-lanes` 对应 HR-Bench 冻结实验的 `lanes / linear / original / vlm`。按顺序检查目标或缺失观察、其他区域或测量、已有证据能否支持终答、独立复核、尚未尝试的路径。每次追加已提出且尚未执行的候选。每轮最多提案 6 次，收集到 4 个不同的合法动作即停止。一组并列调用算一个候选。

## 从输入到提交

1. 问题与选项、按原顺序编号的图片、工具契约和真实历史进入主模型。前八步偏好检查细节，允许证据足够时提交答案。ReAct 直接执行本轮原生回复，no-tool 在初始图文上直接作答。
2. MaC 解析工具或答案，校验参数、剩余预算与选项范围，按解析后的动作去重。多候选在同一图文前缀上分别计算规范动作后缀的平均 token logprob，即 z。单候选省去基础分请求，仍然评审。
3. 每个工具候选独立评 N 与 G，分别判断证据增益、可执行性和精确重复。每个终答单独评 S，附四组独立问答示例。评审读取问题及相关文字记录和图像引用，原始像素只进入主模型。每轴最多两次尝试，输出分数、评价和建议。
4. F 为可用轴的平均，选择 z + 2F 最大的候选。无可用轴时保留缺分记录，仅靠基础分排序。同分时按提案顺序选取。
5. 无合法候选、所有候选的适用轴均为 −1，或全是终答且每个 S 均为 −1 时，把候选、评审结果及校验错误传回主模型，以 T=0.5 重提一次，合法就直接使用。重提无效时记录错误。
6. 只执行选中的工具组，下一轮在最近两个已评审且已选的工具组之后附执行前短评。主模型提交答案后结束。MaC 耗尽预算时由原始图文 fresh no-tool 作答，单独记录 forced。ReAct 保留原生耗尽处理。异常结束按零分计入总题数。

## 固定评测

Qwen3.5-9B Instruct，关闭 thinking。每题 20 步，11 个离线工具，主回复最多 10,000 tokens，评审最多 4,096，评审及两条基线 T=0.1。HR-Bench 使用解码种子 42–47，VStar、CV-Bench 和 BLINK 使用 42、43、44。按题号、步骤和阶段派生请求种子。相同题单和选项顺序跨种子复用。各组统计逐题准确率及平均动作轮数。

| 基准 | 题数 | 取题方式 |
|---|---:|---|
| HR_Bench | 100 | 作者 evaluation，全量，保留历史实验协议 |
| VStar | 96 | 作者 evaluation，属性 58 题、相对位置 38 题 |
| CV-Bench | 100 | 图像版 test，计数、空间关系、深度顺序、相对距离各 25 题 |
| BLINK | 100 | val，14 类各 7 或 8 题，保留单图或多图的原始顺序 |

后三个基准共 9 组、888 题次，只运行 `v3-lanes`。CV-Bench、BLINK 是固定子集，报告子集准确率。按题型分层，抽题 RNG 固定为 42。S 示例从同一基准的非评测题中选取，排除评测图片和相同题干。原作者的 Zoom_Bench、MME_RealWorld_Lite 读取接口保留。

## 部署与复现

配置模型和本地工具权重路径后，在仓库根目录启动 vLLM。冻结配置为单卡 bfloat16、FlashAttention、前缀缓存、上下文 65536，服务端解析原生工具回复。

```bash
CUDA_VISIBLE_DEVICES=0 MODEL_PATH=/path/to/Qwen3.5-9B PORT=8000 bash scripts/serve_image_model.sh \
    --no-async-scheduling --max-num-seqs 1 --max-num-batched-tokens 4224 \
    --long-prefill-token-threshold 2112 --gpu-memory-utilization 0.60
```

VStar 与 HR_Bench 用原作者的目录。外部基准需要 PyArrow 和 Pillow，从下列版本下载 Parquet，保留子目录结构。脚本核对冻结题单与文件摘要。

```bash
python -m image_mac.data /path/to/muse-data --bench VStar HR_Bench --images
hf download nyu-visionx/CV-Bench --repo-type dataset --revision bc284db50d036958861cb60cdd7b77612052ce0d --include 'test_?d.parquet' --local-dir raw/CV-Bench
hf download BLINK-Benchmark/BLINK --repo-type dataset --revision a3666eb249237ba3d5eca8db21176cc47967e040 --include '*/val-*.parquet' --local-dir raw/BLINK
for b in CV-Bench BLINK; do
  python scripts/prepare_image_cohorts.py "$b" "raw/$b" "/path/to/cohorts/$b"
done
export MUSE_LOCALIZER=spatial-sam3.1
for b in VStar CV-Bench BLINK; do
  root="/path/to/cohorts/$b"
  if [[ "$b" == VStar ]]; then root=/path/to/muse-data; fi
  for s in 42 43 44; do
    python -m image_mac.run --mode v3-lanes --offline-tools --bench "$b" --seed "$s" \
      --data "$root" --url http://127.0.0.1:8000/v1 --out "results/Qwen3.5-9B/$b/decode-seed-$s/v3-lanes"
  done
done
python -m image_mac.report results
```

每组目录独立锁定代码、模型、题目、示例和种子。重复运行相同命令可从已提交题目继续。每题只存结果和压缩的文字轨迹。工具权重路径见 `tool/model_config.py`，本地 SAM3.1 使用配套的 SpatialClaw 环境。

## 逐阶段提示词

下方为固定文本与动态字段。两版采样都使用原生工具消息，基础版补提使用 DIVERSITY，按证据缺口版逐次拼接 ALTERNATIVES 和一条 LANES。ACTION 与 BASE 用于规范动作的基础分请求。


<details>
<summary>ReAct / system</summary>

````text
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
````

</details>

<details>
<summary>ReAct / user</summary>

````text
Available images: {image IDs}

{question and choices}

Think step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line: 
Answer: [single capital letter]

Do not include any text after the answer.
{original image attachments}
````

</details>

<details>
<summary>ReAct / tools</summary>

````text
[
  {
    "type": "function",
    "function": {
      "name": "ocr",
      "description": "Extract text from an image. Returns empty if no text found.",
      "parameters": {
        "type": "object",
        "properties": {
          "image": {
            "type": "string",
            "description": "Image ID (e.g., 'img_0')"
          }
        },
        "required": [
          "image"
        ]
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
        ]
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
        ]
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
        "properties": {
          "expression": {
            "type": "string",
            "description": "The mathematical expression to calculate"
          }
        },
        "required": [
          "expression"
        ]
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
        ]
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
        ]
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
        ]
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
        ]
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
        ]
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
        ]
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
        ]
      }
    }
  }
]
````

</details>

<details>
<summary>EARLY</summary>

````text
During the first 8 action steps, prefer checking a visual detail that distinguishes the options. If the evidence already suffices, you may submit the answer in the requested format.
````

</details>

<details>
<summary>DIVERSITY</summary>

````text
Propose one different useful next action. The following alternatives have not been executed. Return NO_ALTERNATIVE if there is no useful alternative.
````

</details>

<details>
<summary>ALTERNATIVES</summary>

````text
Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative.
````

</details>

<details>
<summary>LANES</summary>

````text
[
  "Find an executable check that could correct a mistaken target or reveal a missing observation.",
  "Try a different source region, measurement, or reading operation that would resolve a different uncertainty.",
  "Consider whether the original or returned image already supports a final answer. Submit only a defensible option; otherwise seek another observation.",
  "Try an independent way to check the most consequential visual claim.",
  "Use the feedback to propose a useful route still absent from the pool."
]
````

</details>

<details>
<summary>ACTION</summary>

````text
Propose one next action for the current image question as a JSON object with exactly two fields: "tool" and "args". Use one registered tool name with its execution arguments, or ReturnAnswer with {"answer":"<option letter>"}. Image arguments use the available img_N IDs. For a single proposal output only the JSON object. When a list is requested, use the requested outer delimiters.
````

</details>

<details>
<summary>BASE</summary>

````text
Represent the next action as compact canonical JSON with sorted keys, using the original image tool name and execution arguments. For a final answer use ReturnAnswer and its answer argument. Omit explanation.
````

</details>

<details>
<summary>N</summary>

````text
Score the expected evidence gain of this proposed action for the image question. Read the tool arguments and the successful observations in information. The candidate has not run.
+1: The action can reveal a needed detail or produce an input for a useful next step. Examples include locating an object to crop, reading characters from a sign, or comparing two specified regions by relative depth.
0: The action rechecks a detail without a clear gain. Small changes to an overlapping crop can still be useful if the first crop cut off the target.
-1: The action repeats a resolved check without adding information, examines an unrelated region, or produces an intermediate result that the remaining budget cannot use.
Distinguish tool inputs from observations. A label supplied to visualize_regions is drawn by the caller. A crop returns pixels to the main agent; its image ID and coordinates alone do not tell you what those pixels show.
````

</details>

<details>
<summary>G</summary>

````text
Check whether this action can execute under its MuSE tool contract and whether it exactly repeats an executed call. Apply the first matching rule.
-1: The function or a required field is missing, a value has the wrong type, a bounding box violates the function's coordinate rules, or the action refers to an image ID known to be unavailable. Identify the field.
-1: prior_identical_steps contains an executed match. Cite its step. The same function on a different image, box, query, or argument list is a distinct call.
0: A necessary input cannot be verified from the record. Identify what is uncertain.
+1: The call meets its contract and has no exact match. Judge a crop's coordinates relative to its named source image. Expected gain and contents of unseen pixels are outside this axis.
````

</details>

<details>
<summary>S_BASIC</summary>

````text
Judge whether the available observations are sufficient to return the submitted answer to this question.
+1: The available observations support the submitted answer.
0: Sufficiency remains uncertain. The main agent may have seen detail unavailable to you.
-1: The submitted answer lacks necessary support or conflicts with the observations.
Reference questions and correct answers from separate images illustrate the answer format. Judge this candidate using only its own evidence.
````

</details>

<details>
<summary>FORMAT</summary>

````text
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.
````

</details>

<details>
<summary>REVIEW</summary>

````text
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
````

</details>

<details>
<summary>NATIVE_RECOVER</summary>

````text
Review the unexecuted proposals, fallible evaluations and validation errors below. Give one original MuSE reply: issue a native tool call or submit your answer in the requested Answer: format. Use only actual observations.
````

</details>

<details>
<summary>FRESH</summary>

````text
Answer the image question using the supplied original images. Follow the response format in the question.
````

</details>

<details>
<summary>RESPONSE_FORMAT</summary>

````text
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
````

</details>

评估器 system 使用对应的 N、G 或 S_BASIC，加 FORMAT。G 追加所用工具契约，S_BASIC 追加四组示例。user 包含 question、visual_access 和一个含 candidate_id、call 的候选。N 还接收 information、remaining_action_rounds，G 接收 history、prior_identical_steps，S 接收 information。历史反馈由 REVIEW 后接该工具组的评分 JSON。恢复时 NATIVE_RECOVER 后接 trigger、candidates、grades、validation。
