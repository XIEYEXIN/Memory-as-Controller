# MuSEAgent · 图像问答 ReAct 与 MaC v3

同一张原图、同一组工具、相同的解码种子。ReAct 每轮直接执行一个原生回复；MaC 在执行前比较若干候选。原生回复中并列发出的工具调用构成一个候选组。历史仅含真实执行结果和最近两组所选工具的执行前短评。

## 基线与组件实验

| 入口 | 普通动作与恢复 |
|---|---|
| no-tool | 原图、题目与选项直接作答，T=0.1。 |
| react | 原图、工具契约和已执行历史 → 原生工具组或终答，T=0.1。 |
| v3-new | 原生 T=0 首项，T=1 逐次补提，最多六次、最多四项。工具分别评 N/G，终答单评 S；逐候选单独请求，S 含四组独立问答示例。按 z+2F 选取动作。 |
| trial | 在同一个 v3 执行器上独立设置 proposal、decision、review 和评审后端。 |

开头八个工具步沿用取证偏好。z 是相同图文前缀下规范动作后缀的平均 token logprob。缺一轴时取其余有效轴，两轴均缺时取中性分。普通池为空或全部适用评估为负时，Planner 收到本轮未执行候选、评语、建议和解析错误，T=0.5 重提一个原生回复 R，合法即执行一次。图像附件及未选动作的假设返回不会进入评审。

| 组件 | 独立变量 |
|---|---|
| 候选 | native 沿用原生逐次采样。lanes 逐次分别检查目标、证据来源、终答机会与独立复核。batch 用 T=0.5 在一次 JSON-schema 约束回复中生成最多四项，支持工具组，完整对象通过工具契约后去重。 |
| 决策 | linear 用 z+2F，工具 F 为 N/G 等权平均，终答 F=S。anchor 仅在纯终答池的首项与常规赢家取得相同有效 S 时采用首项。weighted 用 0.7N+0.3G。geometric 将有效分映到 0.5+0.4s 后取几何平均，再按同一映射还原。 |
| 评审 | original 保留 v3 原文。grounded 补入工具返回类型、手工标签、源图身份、目标覆盖和选项对应的规则；G 加源图 ID，S 接收本题实际提交的选项文本，不附参考示例。Qwen 输出 score、evaluation、suggestion；VideoJev-4B 在相同文字输入上以训练好的选择头选择三档，服务回传完整概率，程序附固定英文反馈。 |

在工具与终答都入池的轮次，另测 typecenter。令每项基础分减去本类别内最大的基础分，再加同一评估项 2F。工具组和单工具同属工具类。纯工具池、纯终答池及恢复条件沿用 linear。这个对照检验规范工具字符串与规范终答字符串的基础分差距是否妨碍跨类型选择。

### 图像版 VisualJev 与 VideoJev

VideoJev-4B 使用纯文字记录和自己的选项头。VisualJev 使用 Qwen3-VL-4B-Instruct 与 visual-jev-4b-answer-sft LoRA，仅替换终答 S。N/G 继续用原来的 Qwen 文字评审。为 S 增设相同缩略图的 Qwen 对照。三个条件固定 batch、linear 和 grounded：文字 Qwen S、图文 Qwen S、图文 VisualJev S。两组图文 S 接收相同的原始图像缩略图（最多 200704 像素）、题目选项、候选及已执行的文字记录；工具生成的图像不作附件。

VisualJev 服务使用作者提交 7d8abfa99f6dbf9caef97143fc19388f32002073 的 VDM.run_independent，在 Answer: 最后一个位置读取三个选项字母的 logits 并归一化。三项依次是 S=-1、0、+1 的英文描述。程序附对应的固定评语及建议。图文 S 都追加以下可见范围说明：

```text
The evaluator sees the supplied thumbnail of the original image, the question, and recorded text. The planner may also see higher-resolution detail or returned pixels unavailable in this thumbnail. Use visible detail when it distinguishes the submitted option. An unresolved detail merits 0.
```

## 固定实验

HR-Bench evaluation 使用原始 100 题、原选项顺序、解码 seed 42、Qwen3.5-9B Instruct、20 步及 11 个本地工具。开发消融使用 exploration 中八张独立图片，排除正式题图、相同题干和四个参考示例，正确位置在开发集中均衡轮换。正式集按原顺序计分。控制器看不到金标。

先运行八个单因素配置及组合，再用 scripts/muse_visual_screen.py 增补有无图像、VisualJev 后端的配对控制。扩展筛选按开发正确数、错误结束数、平均动作轮、工具与终答同池比例和每轮候选数排序；独立公式若在冻结普通轮未改变过选择，单独使用该公式的组排除。两组 Qwen 自评覆盖不同候选或评审机制，第三组在 JEV 路线内选择。只将真实跑过八题的配置投入百题；单种子小开发集用于筛选。

## 基准

| 作者 evaluation 划分 | 题数 | 题型 |
|---|---:|---|
| VStar | 96 | 小物体属性及物体间相对位置 |
| HR_Bench | 100 | 8K 图像的单物体与跨物体细节 |
| Zoom_Bench | 311 | 细小局部证据 |
| MME_RealWorld_Lite | 960 | 真实高分辨率场景中的感知和推理 |

优先级按上表。exploration 用于独立开发筛选以及原版 S 的格式示例，评测使用 evaluation 的全部原生题目。报告按作者表区分逐题准确率与任务聚合。近期图像工具工作也覆盖 V*、HR-Bench；可扩展的计数与空间任务包括 FSC-147、SparBench，后两项需要独立适配输入及计分。[FOVEA](https://arxiv.org/html/2605.01345v3) · [OpenVLHarness](https://openvlharness.github.io/)

## 部署与复现

从仓库根目录运行。作者的完整工具清单共 13 项；使用 SAM3、Depth Anything V2、PaddleOCR-VL、CLIP，并为搜索、方程求解设置 Serper 和 Wolfram Alpha 密钥。模型路径由 tool/model_config.py 中同名环境变量指定。工具仅在显式分配的 CUDA 设备加载。主评测调用本机 OpenAI 兼容的 vLLM 接口。

```bash
python -m image_mac.data /path/to/muse-data --bench VStar --images
CUDA_VISIBLE_DEVICES=0 MODEL_PATH=/path/to/Qwen3.5-9B scripts/serve_image_model.sh
python -m image_mac.run --mode react --bench VStar --seed 42 --data /path/to/muse-data --out results/Qwen3.5-9B/VStar/seed42/react
python -m image_mac.run --mode v3-new --bench VStar --seed 42 --data /path/to/muse-data --out results/Qwen3.5-9B/VStar/seed42/v3-new
```

- 原版作者入口为 `run_react.py`。本分支的 `--paper` 保留该入口 ReAct 的 T=0.7 和 40000 输出预算，并明确记录解码种子；严格对照 32B 还应配对应骨干。默认对齐部署采用 9B Instruct、ReAct T=0.1、主回复 10000、评审 4096、上下文 65536，禁用 thinking。服务启用 FlashAttention 与前缀缓存。
- 支持解码种子 42、43、44，按题和阶段派生实际请求 seed。T=0 仍为贪心。使用同一题单、工具集合、图像预处理与轮次比较各框架。可复用既有模型服务；缺少服务端工具解析器时，`--client-parser /path/to/Qwen3.5-9B` 使用 vLLM 官方解析器，并验证工具 prompt 的 token 完全一致。
- `--jev-url http://127.0.0.1:18723` 指定 GPU VideoJEV 服务。服务器入口在 `deployment/serve_jev_evaluator.py`。默认后端为主模型自评。`--local-tools` 是仅裁剪、缩放、标框与计算器的接口诊断，结果须与 13 工具正式组单列。
- 输出目录用协议清单锁定数据、模型、代码、种子和题号；同协议重复运行会跳过已提交题。磁盘只保存轻量决策事件和逐题终态，临时图片在每题结束后释放。

本地结果按模型、基准、解码种子和方法分目录。运行 `python -m image_mac.report results` 汇总已提交题的逐题准确率和平均动作轮，各协议单列。

## 逐阶段提示词

以下展示固定英文内容、原始函数定义以及运行时填入的位置。当前题及工具结果以占位符表示。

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
      "name": "solve_math_equation",
      "description": "Solve mathematical equations and problems using WolframAlpha. Supports algebra, calculus, and symbolic/numeric math queries.",
      "parameters": {
        "type": "object",
        "properties": {
          "query": {
            "type": "string",
            "description": "A mathematical question or equation to solve"
          }
        },
        "required": [
          "query"
        ]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "web_search",
      "description": "Search the web for information using a text query. Returns the top-k results, each with a title and snippet.",
      "parameters": {
        "type": "object",
        "properties": {
          "query": {
            "type": "string",
            "description": "Search query text"
          },
          "top_k": {
            "type": "integer",
            "description": "Number of results to return (1-5, default: 3)"
          }
        },
        "required": [
          "query"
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


开发筛选与正式运行使用同一个命令。各服务由调用者提供，结果只写本地目录。

```bash
python scripts/muse_component_trials.py --work /path/to/local-screen --data /path/to/muse-data --full-root /path/to/local-hr100 --url http://127.0.0.1:18746/v1 --jev-url http://127.0.0.1:18747 --workers 2
```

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
<summary>BATCH</summary>

````text
Return a JSON object containing an actions array of up to four alternative next actions for this single image state. Put your best independent choice first. Each entry is one registered tool with its real arguments, a ToolGroup of native calls, or ReturnAnswer with a supported option letter. Seek genuinely different evidence sources or operations. Include a meaningful check when doubt remains and an answer when justified. Omit redundant actions and unsupported guesses. None has been executed.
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
<summary>EVIDENCE_RULES</summary>

````text
+1: A returned box, text string or measured value would resolve a missing observation or provide the input for a specific follow-up.
0: A guessed crop can explore an area, but its target is uncertain. Drawing a caller-supplied label can guide inspection without confirming the label.
-1: The actual return type cannot answer the question or provide a useful intermediate. Depth does not read text or identify material. A tool that rejects the given coordinates cannot inspect that region.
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
<summary>CONTRACT_RULES</summary>

````text
-1: An executed match in prior_identical_steps is an exact repeat. Check the coordinate convention and required fields of this particular tool.
+1: A generated image listed in known_image_ids is a valid source. A normalized full-image rectangle is valid when the contract permits it.
0: Identify a genuinely unresolved execution prerequisite. The contents of unseen pixels do not determine whether an image ID exists.
````

</details>

<details>
<summary>S</summary>

````text
Judge whether the available observations are sufficient to return the submitted answer to this question.
+1: The available observations support the submitted answer.
0: Sufficiency remains uncertain. The main agent may have seen detail unavailable to you.
-1: The submitted answer lacks necessary support or conflicts with the observations.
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
<summary>ANSWER_RULES</summary>

````text
-1: The returned count, text, relation or unit contradicts the submitted option text. Count distinct targets in the requested scope. A local lower bound cannot establish a global exact count.
0: A crop reference, generic person box, empty detector return or caller-drawn label alone cannot verify a visual attribute. The planner also sees the original pixels.
+1: A matching observed string, count of distinct targets, or grounded relationship directly supports the submitted option in the requested scope.
````

</details>

<details>
<summary>FORMAT</summary>

````text
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.
````

</details>

<details>
<summary>REVIEW_STYLE</summary>

````text
Return score, evaluation, suggestion. Write one brief English sentence per text field, at most 18 words each. In evaluation name the decisive observation or missing prerequisite. In suggestion name one feasible check or submission step. Never describe the result of an unexecuted check.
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

<details>
<summary>FEEDBACK</summary>

````text
{
  "evidence": {
    "-1": [
      "This call offers little relevant new evidence.",
      "Check the evidence chain and choose a tool that targets a missing observation."
    ],
    "0": [
      "The expected evidence gain is uncertain.",
      "Identify what this check could establish beyond the existing observations."
    ],
    "1": [
      "This call can provide relevant missing evidence.",
      "Check whether the returned observation actually resolves the gap."
    ]
  },
  "consistency": {
    "-1": [
      "The call appears invalid or exactly repeats a previous call.",
      "Check the arguments, available image IDs, and previous calls before selecting another action."
    ],
    "0": [
      "An execution prerequisite remains uncertain.",
      "Verify the required image or argument before relying on this call."
    ],
    "1": [
      "The call appears executable and distinct from earlier calls.",
      "Inspect its actual result before using it in the answer."
    ]
  },
  "sufficiency": {
    "-1": [
      "The recorded observations do not sufficiently support this answer.",
      "Check which evidence is missing and gather it before submitting."
    ],
    "0": [
      "The available record leaves support for this answer uncertain.",
      "Recheck the relevant visual detail or obtain a targeted observation."
    ],
    "1": [
      "The recorded observations support this answer.",
      "Submit the supported answer if it matches the requested quantity or option."
    ]
  }
}
````

</details>

评估器 user 消息包含 question、visual_access 及单个候选的 ID、调用和实参。N 另收 information 与 remaining_action_rounds；G 另收 history、prior_identical_steps，system 附真实签名；S 收 information。grounded 在上述字段之外传 G 的 known_image_ids 和 S 的 submitted_option_text。VideoJev 使用相同字段，在文字问题末尾附三档英语选项。
