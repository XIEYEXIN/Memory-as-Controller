# MuSEAgent · 图像理解 ReAct 与 MaC

[版本总览](https://github.com/XIEYEXIN/Memory-as-Controller) · [MuSEAgent 原始代码](https://github.com/DeepExperience/MuSEAgent/tree/ad1d6c7b209cd68f6336b884eb733856e836b173) · [论文](https://arxiv.org/html/2603.27813v1) · [冻结题单](https://huggingface.co/datasets/ShijianW01/MuSEAgent-Eval/tree/a105b7a11cdf80f18951cb0349441b2b257e2b47)

## 推理流程

问题、选项和原图 → MuSE 的图片 ID 与原始 system → 选择原生工具或提交答案 → MuSE 执行已选调用，工具返回文字、数值或带新 ID 的图片 → 下一轮 → 作者的答案提取与计分。保留原图缩放、工具接口和 20 次动作预算。图像 ReAct 原协议没有视频开头规划器。

| 版本 | 提案 | 评分与恢复 |
|---|---|---|
| ReAct | 每轮一次原生 function calling；同一回复可以包含多工具。直接回答沿用原生 Answer: 格式。 | 工具结果直接进入历史。预算耗尽按原版记录。 |
| MaC v3 | 同一状态先 T=0 提一个原生回复，再以 T=1 补提，最多 6 次取 4 个不同动作。一个原生工具组作为一个候选。 | 工具按 N/G、答案按 S 单独评；按 z+2F 选一个。恢复以 T=0 重提 R，和合法首项按共同可用轴比较，同分取首项。 |
| MaC v4 | T=0.5 在一条回复中输出最多四个可解析的候选块。前八轮偏好取证，证据充分时可提终答。 | 逐候选 N/G 或 S。S 附本基准 exploration 的四组其他图像问答。按 z+4(F+1)/2 选择。恢复只重提一次原生 R，合法即用，其评分用于反馈。支持 VLM 或文字输入的 VideoJEV 选项头。 |

z 是同一图文上下文下规范动作 JSON 后缀 token 的平均 logprob。评估器只读问题、动作字段、实际工具观察和图片引用。N/S 读成功观察，G 读调用、成功失败及参数。缺失轴不参与平均，无可用轴时控制分为零（映射前）。最近两个已选动作的评价只在对应反馈之后附给 Planner。候选工具执行前评审。MaC 预算耗尽时用原图与问题做一次 fresh no-tool，并记录 forced。原生恢复没有生成合法动作时保留错误。

## 基准

| 作者 evaluation 划分 | 题数 | 题型 |
|---|---:|---|
| VStar | 96 | 小物体属性及物体间相对位置 |
| HR_Bench | 100 | 8K 图像的单物体与跨物体细节 |
| Zoom_Bench | 311 | 细小局部证据 |
| MME_RealWorld_Lite | 960 | 真实高分辨率场景中的感知和推理 |

优先级按上表。exploration 仅为 v4 S 提供格式示例，评测使用 evaluation 的全部原生题目。报告按作者表区分逐题准确率与任务聚合。近期图像工具工作也覆盖 V*、HR-Bench；可扩展的计数与空间任务包括 FSC-147、SparBench，后两项需要独立适配输入及计分。[FOVEA](https://arxiv.org/html/2605.01345v3) · [OpenVLHarness](https://openvlharness.github.io/)

## 部署与复现

从仓库根目录运行。作者的完整工具清单共 13 项；使用 SAM3、Depth Anything V2、PaddleOCR-VL、CLIP，并为搜索、方程求解设置 Serper 和 Wolfram Alpha 密钥。模型路径由 tool/model_config.py 中同名环境变量指定。工具仅在显式分配的 CUDA 设备加载。主评测调用本机 OpenAI 兼容的 vLLM 接口。

```bash
python -m image_mac.data /path/to/muse-data --bench VStar --images
CUDA_VISIBLE_DEVICES=0 MODEL_PATH=/path/to/Qwen3.5-9B scripts/serve_image_model.sh
python -m image_mac.run --mode react --bench VStar --seed 42 --data /path/to/muse-data --out results/Qwen3.5-9B/VStar/seed42/react
python -m image_mac.run --mode v3 --bench VStar --seed 42 --data /path/to/muse-data --out results/Qwen3.5-9B/VStar/seed42/v3
python -m image_mac.run --mode v4 --bench VStar --seed 42 --data /path/to/muse-data --out results/Qwen3.5-9B/VStar/seed42/v4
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

<details>
<summary>EARLY</summary>

````text
During the first 8 rounds, prefer gathering discriminating evidence. Use ReturnAnswer early if the available evidence already suffices.
````

</details>

<details>
<summary>DIVERSITY</summary>

````text
Propose one different useful next action. The following alternatives have not been executed. Return NO_ALTERNATIVE if there is no useful alternative.
{unexecuted calls}
````

</details>

<details>
<summary>ACTION</summary>

````text
Propose one next action for the current image question as a JSON object with exactly two fields: "tool" and "args". Use one registered tool name with its execution arguments, or ReturnAnswer with {"answer":"<option letter>"}. Image arguments use the available img_N IDs. For a single proposal output only the JSON object. When a list is requested, use the requested outer delimiters.
Registered functions:
{schemas}
````

</details>

<details>
<summary>LIST4</summary>

````text
Propose four distinct alternative actions for the SAME current state in one reply. Write each separate JSON action inside <candidate> and </candidate>. None has run. When the evidence already supports a particular answer, include ReturnAnswer among the alternatives. Use only currently available images and observations. Write four complete blocks. Each block contains only one JSON object with tool and args. No text outside the blocks.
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
Score the expected evidence gain of this tool action. Use its actual arguments and the successful observations in information. The action has not run.
+1: It can supply a missing observation or necessary input that helps distinguish answers. Locating an object, obtaining its mask, establishing scale, or connecting views can each be a useful single step.
0: An ordinary recheck, a rephrased question, or an unclear gain. Different overlapping crop coordinates do not by themselves add evidence.
-1: The target is already resolved and this repetition adds nothing relevant, the output is unrelated, or the final round cannot use the intermediate result.
A new attribute on the same image or a targeted check of an unreliable observation can earn +1. A query label, successful execution, or an object reference does not establish what the image shows. The main agent saw images; you see text and provenance.
````

</details>

<details>
<summary>G</summary>

````text
Check the tool interface, execution prerequisites, and exact repetition against executed history. Apply the first applicable rule.
-1: The tool is missing, a required argument is absent, an argument violates the type, dimensions or index bounds, or a variable is missing or rolled back. Name the field.
-1: prior_identical_steps is nonempty. Cite a matching step. An empty list rules out an exact repeat. A different image, query, variable expression, number, or image order makes the calls distinct even with the same tool and target.
0: A specific execution prerequisite cannot be verified. Name it.
+1: The call is valid and has no exact match. Exploration, verification and preparation can all be valid. Ignore expected gain, claims about image content, and whether the call alone solves the task.
Tool contract:
{selected function schema(s)}
````

</details>

<details>
<summary>S</summary>

````text
Judge only this ReturnAnswer. Do the observations already support this specific option or value over its closest alternative? Check for evidence gaps first.
-1: A number, dimension or identity written in the candidate or query is presented as a tool result. A mask area in pixels, a reconstruction reference, a scale factor or a distance between supplied constants does not measure the target's physical extent.
-1: The question specifies an origin and facing direction, but only screen coordinates or a VLM quadrant label are available and the reference axis is still unresolved.
-1: An exact total is inferred from a local lower bound, sampled sightings or overlapping views without deduplication. Repeated estimates from one source have not resolved a material discrepancy.
-1: Queries share the same images or orientation assumption and agree without grounding the requested reference frame. Co-occurrence or absence in partial crops is used to establish causality, a global conclusion about the whole image.
-1: The answer relies on a success flag, empty result, incomplete preparation, or an unexecuted calculation; or it lists several quantities without identifying the requested one.
-1: A numeric question receives only a claim that measurement is impossible after one method failed. Running out of rounds adds no evidence.
0: Text alone cannot settle sufficiency and the decisive information may be in images seen by the main agent. Do not infer absence from your lack of image access.
+1: Actual observations distinguish the closest alternative. A grounded approximation with a plausible scale and matching units can suffice, as can reliable cross-view correspondence or counts with coverage and deduplication.
Use recorded observations, queries and sources. Do not invent observations from outside knowledge.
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

{four other question-and-answer examples}
````

</details>

<details>
<summary>V3_FORMAT</summary>

````text
For each ID return -1, 0, or +1 and one complete English sentence giving the decisive reason. Aim for 6-12 words; use at most 18 words and 140 characters. End with a period. Do not use line breaks, lists, or a chain of reasoning. Return only the required JSON.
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
{trigger, candidates, grades, validation}
````

</details>

<details>
<summary>FRESH</summary>

````text
Answer the image question using the supplied original images. Follow the response format in the question.
````

</details>

<details>
<summary>V3 单候选输出补充指令</summary>

````text
This request contains one candidate. Return its score and reason.
````

</details>

<details>
<summary>N/G/S · 每次发送的 user record 样式</summary>

````text
{
  "question": "{question, choices and output instruction}",
  "visual_access": "Planner sees original and returned images. Evaluator sees text and image references.",
  "candidates": [
    {
      "candidate_id": "{id}",
      "call": {
        "tool": "{name}",
        "args": "{execution arguments}"
      }
    }
  ]
}
````

</details>

<details>
<summary>ReAct 工具 OCR 内部模型 · user</summary>

````text
OCR:
````

</details>

<details>
<summary>N/G/S · user 与后端输出</summary>

````text
{
  "common": [
    "question",
    "visual_access",
    "candidates"
  ],
  "N": [
    "information",
    "remaining_action_rounds"
  ],
  "G": [
    "history",
    "prior_identical_steps"
  ],
  "S": [
    "information"
  ],
  "v3_schema": {
    "type": "json_schema",
    "json_schema": {
      "name": "candidate_grade",
      "strict": true,
      "schema": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "score",
          "reason"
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
          "reason": {
            "type": "string",
            "maxLength": 140
          }
        }
      }
    }
  },
  "v4_schema": {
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
}
````

</details>

<details>
<summary>VideoJEV · 选项与固定反馈</summary>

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
      "Check the arguments, available variables, and previous calls before selecting another action."
    ],
    "0": [
      "An execution prerequisite remains uncertain.",
      "Verify the required input or variable before relying on this call."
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

<details>
<summary>VideoJEV · 输入文本</summary>

````text
{axis rubric}
Evaluator record:
{JSON state}
{native three-option template}
````

</details>
