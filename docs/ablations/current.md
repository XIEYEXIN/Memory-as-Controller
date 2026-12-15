# 当前 v3-lanes

题目、上轮调用、候选与短评为演示数据。图片用 img 编号代替，所有固定英文原文、消息角色、工具参数和用户格式均列出。这里展示 API 消息，不含服务端聊天模板的特殊 token。


## 首提的全部消息

本例是第 2 步，首提 T=0。第 1 步没有已选动作、工具结果、派生图和短评。从第 9 个工具步起移除整个 Action round 消息。一条回复中的多个函数合为一个候选。每次请求均使用下文完整 tools、tool_choice=auto、enable_thinking=false、上限 10000 和 logit_bias={"147926":-100,"151478":-100,"30543":-100}。

### 1 · system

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

### 2 · user

````text
{
  "role": "user",
  "content": [
    {
      "type": "text",
      "text": "Available images: img_0\n\nWhich word appears on the panel?\n(A) OPEN\n(B) EXIT\n(C) HELP\n(D) STOP\n\nThink step-by-step to analyze the question. Provide your final answer in this EXACT format on a new line: \nAnswer: [single capital letter]\n\nDo not include any text after the answer."
    },
    {
      "type": "image_url",
      "image_url": {
        "url": "{image bytes of img_0}"
      }
    }
  ]
}
````

### 3 · assistant

````text
{
  "role": "assistant",
  "content": "",
  "tool_calls": [
    {
      "id": "call_0_0",
      "type": "function",
      "function": {
        "name": "crop",
        "arguments": "{\"bbox_2d\":[0.2,0.2,0.6,0.7],\"image\":\"img_0\"}"
      }
    }
  ]
}
````

### 4 · tool

````text
{
  "role": "tool",
  "content": "Generated img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]",
  "tool_call_id": "call_0_0"
}
````

### 5 · user

````text
{
  "role": "user",
  "content": [
    {
      "type": "text",
      "text": "img_1: Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]"
    },
    {
      "type": "image_url",
      "image_url": {
        "url": "{image bytes of img_1}"
      }
    }
  ]
}
````

### 6 · user

````text
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
{"consistency":{"evaluation":"The crop uses valid coordinates on the original image.","score":1,"suggestion":"Inspect the returned region."},"evidence":{"evaluation":"A closer view may reveal the lettering.","score":1,"suggestion":"Check whether the entire panel is visible."}}
````

### 7 · user

````text
Action round 2. During the first 8 action steps, prefer checking a visual detail that distinguishes the options. If the evidence already suffices, you may submit the answer in the requested format.
````

## 五条补提的完整追加消息

每次 T=1，分别在上面相同的首提消息后追加一条 user，按顺序执行。补提之间只通过下方 JSON 共享本轮已接收动作。示例首提自愿回答 B，补提一和三放弃，二、四、五各补一项。合法不同动作满四即停。以下不要求首提提交答案。

### 补提 1 · user

````text
Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative. Find an executable check that could correct a mistaken target or reveal a missing observation.
[{"args":{"answer":"B"},"tool":"ReturnAnswer"}]
````

### 补提 2 · user

````text
Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative. Try a different source region, measurement, or reading operation that would resolve a different uncertainty.
[{"args":{"answer":"B"},"tool":"ReturnAnswer"}]
````

### 补提 3 · user

````text
Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative. Consider whether the original or returned image already supports a final answer. Submit only a defensible option; otherwise seek another observation.
[{"args":{"answer":"B"},"tool":"ReturnAnswer"},{"args":{"bbox_2d":[0.1,0.1,0.7,0.8],"image":"img_0","zoom_factor":2},"tool":"zoom_in"}]
````

### 补提 4 · user

````text
Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative. Try an independent way to check the most consequential visual claim.
[{"args":{"answer":"B"},"tool":"ReturnAnswer"},{"args":{"bbox_2d":[0.1,0.1,0.7,0.8],"image":"img_0","zoom_factor":2},"tool":"zoom_in"}]
````

### 补提 5 · user

````text
Propose a different next action for this SAME state, using the native tool interface or Answer: format. Earlier proposals are unexecuted. Changing only wording, zoom factor or option letter is insufficient. Return NO_ALTERNATIVE if this approach yields no useful alternative. Use the feedback to propose a useful route still absent from the pool.
[{"args":{"answer":"B"},"tool":"ReturnAnswer"},{"args":{"bbox_2d":[0.1,0.1,0.7,0.8],"image":"img_0","zoom_factor":2},"tool":"zoom_in"},{"args":{"image":"img_1"},"tool":"ocr"}]
````

## 恢复时追加的完整 user

另一种分支示例。空池或全负时，在本轮首提消息后仅追加这一条，T=0.5，自由提案一次，合法即用。此时不拼入五条补提。

````text
Review the unexecuted proposals, fallible evaluations and validation errors below. Give one original MuSE reply: issue a native tool call or submit your answer in the requested Answer: format. Use only actual observations.
{"candidates":[{"args":{"answer":"B"},"tool":"ReturnAnswer"}],"grades":[{"sufficiency":{"evaluation":"The complete lettering remains unreadable in the available record.","score":-1,"suggestion":"Read the full panel before submitting."}}],"trigger":"all_applicable_negative","validation":["duplicate","No alternative for this approach","duplicate","duplicate","duplicate"]}
````

## 回复结构

保留 MuSE 原生 tool_calls，工具参数为 JSON 字符串。下方三种形态互斥。当前版允许正文分析并解析末行答案。NO_ALTERNATIVE 只用于放弃补提。恢复时必须给工具或答案。

````text
{
  "role": "assistant",
  "content": "",
  "tool_calls": [
    {
      "id": "call_0_0",
      "type": "function",
      "function": {
        "name": "ocr",
        "arguments": "{\"image\":\"img_1\"}"
      }
    }
  ]
}
````

````text
{
  "role": "assistant",
  "content": "Answer: B"
}
````

````text
{
  "role": "assistant",
  "content": "NO_ALTERNATIVE"
}
````

## 每次请求的完整 tools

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
