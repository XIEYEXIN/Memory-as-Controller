# MuSEAgent · Memory as Controller

[全种子结果与近期论文基准清单](docs/evaluation/README.md) · [配对诊断](docs/diagnosis/README.md) · [137 条劣势记录](docs/diagnosis/cases.md) · [完整英文提示词](#逐阶段提示词)

**方案审核**　[ReAct 单动作 JSON 输入输出](docs/react/README.md) · [v3-lanes 新版 Planner、逐候选评审和恢复完整输入输出](docs/v3-lanes/README.md) · [五组独立 v3 消融与英文提示词](docs/ablations/README.md) · [Belief-Gated MaC](docs/belief-gated/README.md) · [六种子历史成绩和代填估算](docs/evaluation/seeds.md)

本分支 `image/museagent` 的 v3 对照入口为 **`python -m image_mac.run --mode v3-lanes --offline-tools`**。在 [MuSEAgent](https://arxiv.org/abs/2603.27813) 的图像工具循环中，MaC 让同一模型逐次提出动作，依据历史反馈独立评审候选，再执行其中一个。`v3-new` 是早期对照。`run_muse_agent.py` 等上游入口保留供查阅。正式实验使用 Qwen3.5-9B Instruct，评估器同模型，未使用 JEV 或经验库检索。

## ReAct 与 v3-lanes 共用的新版提示词

新版按工具说明、题目与图片、完整历史、本轮输出要求排列。v3-lanes 保留选中工具的原始文字，并在最近两组真实反馈后临时附评分、评价与建议。两种输入顺序下，v3-lanes 都取消了前八步查证偏好。N、S 接收所有成功调用的图文反馈，G 接收所有调用及系统反馈。已发布的历史结果沿用当时的文字评审。

两组均用 `--schema-last` 启用新版并指定独立输出目录。ReAct 每轮只接受一个 JSON 动作，直接使用标准 Qwen 服务。v3-lanes 保留原生工具组接口。用 `python -m scripts.preview_react "$MODEL_PATH/chat_template.jinja" "$PREVIEW_DIR"` 生成 ReAct 预览和 v3-lanes 所需的模板。运行新版 v3-lanes 时为 vLLM 增加 `--chat-template "$PREVIEW_DIR/react.jinja"`。未开启开关时沿用原 Planner 消息顺序。

[第一组消融 v3-History](docs/ablations/v3-History/README.md) 在新版 v3-lanes 上追加 `--history-tokenizer "$MODEL_PATH"`，单独指定结果目录。它只改变 Planner 的历史展示，基础分和评审的输入保持一致。

## ReAct 基线

`--mode react` 统一使用修订协议。单次 `length` 丢弃整个残缺回复，不执行函数，记失败一步。把以下 user 反馈交给下一轮，步号与请求种子一起更新。第 20 步后只用原题和原图走一次独立 no-tool，提示、解码种子及温度和 no-tool 一致。工具组最多执行剩余步数。兜底本身截断仍记失败。`--paper` 只覆盖常规生成的温度及长度，也采用这两项处理。

```text
The previous action failed because the response reached the generation length limit. No tool was executed and no observation was produced. Choose the next action using the existing evidence. Keep your response concise.
```

后续正式基线只认 `on_length=failed_step_feedback` 与 `on_limit=fresh_with_notool_seed` 同时存在的协议。历史实测和 no-tool 代填估算仅供诊断，使用新目录重跑。MaC v3-lanes 对照保持原样。五组消融与 BG-MaC 目前是供审核的设计。

## 一道题怎么运行

| 入口 | 每次决策 | 终止 |
|---|---|---|
| `notool` | 原图与题目一次生成，T=0.1 | 提取 `Answer:` 后的答案，动作轮数记 0 |
| `react` | 原生图文历史 → T=0.1 生成 → 工具反馈回到下一轮 | 默认截断反馈后继续，预算耗尽用同种子 no-tool。旧表保留原始 limit |
| `v3-lanes` | 同一状态下首提 T=0，后续各 T=1，分五个方向尝试补证 | 只提交最终选中的终答，恢复也可直接提交 |
| `v3-new` | 同样的温度和上限，补提统一用 DIVERSITY，补提返回 NO_ALTERNATIVE 即停 | 同上 |

1. **输入**　题干与选项按原顺序排列，附答题格式、图像编号及原图。主模型看到 11 个工具的原生函数契约、历次已执行动作、文字返回及派生图。首轮由模型自行分析，无单独规划模型。
2. **逐次提案**　首提与后续都走原生接口。补提按目标或缺失观察、另一视野或测量、现有证据可否作答、独立复核、其他路径依次引导，并带上本轮未执行候选。`v3-lanes` 收到 `NO_ALTERNATIVE` 继续下一方向。最多 6 次，凑满 4 个不同动作即停。
3. **解析**　无工具的回复从末尾 `Answer: A` 等取选项，内部表示为 `ReturnAnswer`。检查工具名、参数 JSON Schema、组大小与选项范围。多个原生函数合成一个 `ToolGroup`，禁止组中混入 ReturnAnswer。按解析后整项相等去重，组内顺序有影响。合法只代表通过这层校验。
4. **同前缀重算基础分**　多候选时，在相同图文消息后接 ACTION、函数说明和 BASE。逐候选将规范 JSON 作为未结束的 assistant 尾部，用 `prompt_logprobs` 一次读取该动作各位置真实 token 的条件 logprob。核验切分边界、前缀 token 完全一致、数值有限。取后缀均值，排除解释、补提方向和其余候选。K 个候选发 K 条评分请求，单候选令 z=0 并照常评审。
5. **逐候选评审**　工具单项或整组各评一次 N（证据增益）和 G（合法性及精确重复），答案只评 S（充分性）。每次只看一个候选，互不可见。每轴独立检查 JSON 与句子约束，失败最多尝试两次，失败轴记 null。评审并发上限 2。
6. **初选、恢复、执行**　按下式排序。如果触发恢复，给原生模型本轮候选、评审与校验错误，T=0.5 只重提一次。合法 R 直接执行，不和旧候选比较、不重评、不递归。无有效 R 记失败。只执行最后选中的动作。下一轮仅在最近两组已选工具的实际反馈后临时附对应短评。恢复组占一个位置且无短评。
7. **预算**　环境最多 20 个工具步，一次组调用消耗组内函数数目。记录的动作轮数按一次提交的一组调用或一次终答计 1。MaC 耗尽工具预算才以 FRESH 和初始用户消息另答，标记 forced。恢复终答计正常提交。网络或服务故障应从断点恢复，题级错误保留在分母。

### 决策函数

令 $P(x)$ 是重算动作时的公共前缀，$t_{i,\ell}$ 是第 $i$ 个规范动作的第 $\ell$ 个 token。基础分是长度归一化的对数似然。

$$
z_i=\frac{1}{L_i}\sum_{\ell=1}^{L_i}\log p_\theta(t_{i,\ell}\mid P(x),t_{i,<\ell}),\qquad
\pi_0(a_i\mid x)=\frac{\exp z_i}{\sum_j\exp z_j}.
$$

工具用 N、G，答案用 S，取值为 $-1,0,1$。$F_i$ 为可用轴的算术平均。全部缺失时该项对排序贡献为 0，日志仍保留 null。控制强度 $\beta=2$。

$$
\pi(a_i\mid x)=\frac{\pi_0(a_i\mid x)\exp(2F_i)}{\sum_j\pi_0(a_j\mid x)\exp(2F_j)},\qquad
i^*=\arg\max_i(z_i+2F_i).
$$

代码直接取最大值，评审同分看基础分，总分再同分取先提出的一项。普通轮可以只有一个合法动作。恢复按代码顺序检查空池、全池所有适用轴都有效且均为 −1、纯终答池且每项至少一个 −1。当前答案只有 S，第三项已经被第二项覆盖。缺分不会满足全负。

### 复核与配置

- [控制器](image_mac/controller.py) · [完整提示词常量](image_mac/prompts.py) · [请求、随机种子和 logprob](image_mac/wire.py) · [运行入口及四组示例](image_mac/run.py) · [工具及图像历史](agent/mm_agent.py) · [题单与摘要](protocol/)
- 最新四个基准的 12 组 MaC 源码摘要均为 `51a3d0ff30803979a04da7c7c97228a72e525c46da99d0370614f28940d923fb`。发布前逐文件比对了控制器、wire、提示词、原生循环和英文模板。发布入口合并了各队列的选题与失败记录逻辑，共享服务的目录及 GPU 可配置，因此整仓摘要会变。历史快照见结果页。
- [原作者数据](https://huggingface.co/datasets/ShijianW01/MuSEAgent-Eval) 中 VStar、HR_Bench 跑完整 evaluation，Zoom_Bench、MME_RealWorld_Lite 默认固定抽取 100 题，`--full-split` 可改为全量。其余 6 个基准各 100 题。四组示例选自同一基准的 exploration，检查图片摘要与题干，保留单一匹配的正确选项。消融文档展示 HR-Bench 的四组独立提示示例。评测题面和权重保留在本地。
- 解码 seed 与抽样 seed 分开。请求种子取 `SHA256(canonical([seed,...parts]))` 的前 4 字节大端无符号整数。题标识为 `bench:idx`，步号从 0 起。提案追加 `step,"proposal",i`（恢复 i=6），评审追加 `step,"normal",i,axis,attempt`，ReAct 追加 `step,"react"`，直接回答或兜底只追加 `"notool"` 或 `"fresh"`。T=0 首提用贪心，正温度请求按种子采样。
- 主回复及恢复上限 10,000 tokens，N/G/S 为 4,096，T=0.1。`enable_thinking=false`。请求预算实际为 `min(上限,65536−256−输入长度)`，可用空间小于 1,024 就报错。带工具的请求走 `tool_choice=auto`，`logit_bias={147926:-100,151478:-100,30543:-100}`。模型聊天模板由服务端渲染。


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

模型回答从最后一个 Answer: 后取第一行，按选项标识或文本匹配，详见 [判分逻辑](runner/runner.py)。每组目录独立锁定代码、模型、题目、示例和种子。重复运行相同命令可从已提交题目继续。每题只存结果和压缩的文字轨迹。工具权重路径见 `tool/model_config.py`，本地 SAM3.1 使用配套的 SpatialClaw 环境。

### 补充题单与工具服务

四个 TSV 来源及校验值在对应的 `protocol/*.json`。分别把原始文件保存为 `MMStar.tsv`、`3DSRBench.tsv`、`SEEDBench_IMG.tsv`、`MMBench_DEV_EN_V11.tsv`。脚本验证原始文件、题序、示例及输出摘要。上面的运行命令替换 bench、数据根目录、seed 和模式即可，输出目录也要区分模式。

```bash
for b in MMStar 3DSRBench SEED-Bench-Image MMBench; do
  python scripts/prepare_tsv_cohort.py "$b" raw /path/to/cohorts
done
python -m unittest discover -s tests
```

本次定位使用已注册的 SpatialClaw SAM3.1 服务，需将提供 `spatial_agent` 的环境加入 PYTHONPATH。默认 `hf-sam3` 是另一后端。最近批次用 [同机 GPU 服务](deployment/server.py) 串行处理 OCR、区域深度和三种相似度，OCR 开启生成缓存。按机器实际路径设置只允许读取的图片与临时目录，服务与客户端共享文件系统、临时目录和仓库。可在一个终端启动服务，另一个终端给测评设置同一 TMPDIR 和 `MUSE_SHARED_GPU=1`。不开此开关则在进程内加载。

```bash
export TMPDIR=/path/to/scratch
export MUSE_ALLOWED_ROOTS="/path/to/muse-data/images:/path/to/cohorts:$TMPDIR"
CUDA_VISIBLE_DEVICES=7 python -m deployment.server
```

## 逐阶段提示词

以下为发给聊天接口的应用层文本、工具定义和输出约束。下文折叠框是固定原文。这里先给出拼接顺序。`+` 表示字符串拼接，`\n` 表示换行，`J` 表示递归按键排序、ASCII 转义、无额外空格的紧凑 JSON。动态内容仅用占位符展示。可运行 [提示词一致性测试](tests/test_documented_prompts.py)。

| 请求 | 消息顺序与额外参数 |
|---|---|
| 初始 H | system = ReAct / system，user = ReAct / user，然后接已执行历史。题面若已有 prompt 则原样使用，否则为题干、空行和每行 `(A) {choice}` 等。原图按 img_0、img_1 顺序附在用户消息中 |
| ReAct | H + 原生 tools 参数，保留模型回复与调用。MaC 历史只回填已选工具函数，assistant 正文为空 |
| no-tool / 预算兜底 | system = FRESH，user = 初始 ReAct / user 含图。无其他消息，无 tools |
| MaC 首提 | H 含临时短评，记为 H′。传原生 tools |
| 第 i 次补提，i=1…5 | H′ 后追加 user = ALTERNATIVES + 空格 + LANES[i−1] + `\n` + J(本轮已接受候选)，传原生 tools。基础版改用 DIVERSITY + `\n` + J(候选) |
| 基础分 | H 含临时短评，追加 user = ACTION + `\nRegistered functions:\n` + J(11 个 function 对象)。再接 user = BASE，assistant = J(动作)，`continue_final_message=true`。不传 tools |
| N / G / S | system 与 user 见下方，传 RESPONSE_FORMAT。N、S 仅附成功调用的返回图片。三者都不接收题目原图、Planner 解释、旧短评或其他候选 |
| 恢复 | H′ 后追加 user = NATIVE_RECOVER + `\n` + J(恢复包)，传原生 tools |

**工具与历史的固定格式**

```text
assistant.tool_calls = [{"id":"call_{step}_{i}","type":"function","function":{"name":"{name}","arguments":"{J(args)}"}}]
tool (tool_call_id 对应上项) = Generated {output_id}: {description}. {formatted_data}
user = {output_id}: {description}
       {returned image}
user = REVIEW + "\n" + J(该组评审)

description ∈
Zoomed in {img} at bbox_2d {bbox_2d} by {factor}x
Cropped {img} at bbox_2d {bbox_2d}
Localized {objects_str} in {img}
Visualized {num_regions} regions on {img}
```

无额外数据时省略末尾的 `. {formatted_data}`。纯文字调用只返回格式化数据，键首字母大写，`{Key}: {value}` 之间用逗号和空格连接。错误可为 `Error: {error}` 或下列形式。完整分支见 [base_agent](agent/base_agent.py) 和 [mm_agent](agent/mm_agent.py)。OCR 子模型的识别指令为 `OCR:`。

```text
An error occurred when calling tool `{tool_name}`:
{exception_type}: {exception_message}
Traceback:
{traceback_info}
```

**评审与恢复包的完整动态模板**

```text
N.system = N_VISUAL + "\n" + FORMAT
G.system = G_STATUS + "\nTool contract:\n" + J([本候选使用的各 function 对象]) + "\n" + FORMAT
S.system = S_VISUAL + "\n\n" + "\n\n".join(四组独立示例) + "\n" + FORMAT

每组示例
{stem}
(A) {choice A}
(B) {choice B}
{其余选项逐行}
Correct answer: ({letter}) {choice text}

call = {"args":{...},"tool":"{name}"}
     | {"args":{"calls":[{call},...]},"tool":"ToolGroup"}
     | {"args":{"answer":"{letter}"},"tool":"ReturnAnswer"}
成功记录 = {"call":{call},"group":{组首步号},"step":{工具步号},"success":true,"observation":"{实际文字反馈}","attachments":[返回图在本次附件中的序号...]}
执行记录 = {"call":{call},"group":{组首步号},"step":{工具步号},"success":{true|false},"error":"{错误}","warning":"{警告}","warnings":[警告...]}
candidate = {"call":{call},"candidate_id":"{从0起的序号}"}
附件 = 按成功调用顺序排列的所有工具返回图，序号从 1 开始。无图时仅发送 JSON 文本。

N.user = 附件 + J({"candidates":[candidate],"information":[全部成功记录...],"question":题干与选项,"remaining_action_rounds":20-step})
G.user = J({"available_image_ids":[可用图片编号...],"candidates":[candidate],"history":[全部执行记录...],"prior_identical_steps":[完全匹配的步号...],"question":题干与选项,"system_feedback":[其他系统反馈...]})
S.user = 附件 + J({"candidates":[candidate],"information":[全部成功记录...],"question":题干与选项})

grade = {"evaluation":"{sentence}","score":{-1|0|1},"suggestion":"{sentence}"} | null
评审 = {"consistency":grade,"evidence":grade} | {"sufficiency":grade}
恢复包 = {"candidates":[call,...],"grades":[评审,...],"trigger":"{trigger}","validation":["{错误或重复说明}",...]}
```

G 对组动作按历史同组有序调用整体比较。错误和警告字段按实际情况提供。N、S 按单次调用的执行状态筛选，同组中失败的调用不影响成功项。成功但未检测到对象的结果也保留。无返回图时省略该条记录的 attachments。短评只在历史组的最后一个工具消息和相应图片之后插入。

### 固定原文与接口定义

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
<summary>N_VISUAL</summary>

````text
Score the expected evidence gain of this proposed action for the image question. Read the tool arguments and the successful observations in information. The candidate has not run.
+1: The action can reveal a needed detail or produce an input for a useful next step. Examples include locating an object to crop, reading characters from a sign, or comparing two specified regions by relative depth.
0: The action rechecks a detail without a clear gain. Small changes to an overlapping crop can still be useful if the first crop cut off the target.
-1: The action repeats a resolved check without adding information, examines an unrelated region, or produces an intermediate result that the remaining budget cannot use.
Distinguish tool inputs from observations. A label supplied to visualize_regions is drawn by the caller. A crop returns pixels to the main agent; its image ID and coordinates alone do not tell you what those pixels show.
The information array contains every successful tool call and its actual feedback in execution order. Attachment numbers start at 1 and refer to the returned images in this request, in order. Inspect those images together with their source calls and text. The original question images are visible to the Planner but are not separately attached here. An empty detection does not establish absence. A caller-supplied label or box is not independent visual evidence.
````

</details>

<details>
<summary>G_STATUS</summary>

````text
Check whether this action can execute under its MuSE tool contract and whether it exactly repeats an executed call. Apply the first matching rule.
-1: The function or a required field is missing, a value has the wrong type, a bounding box violates the function's coordinate rules, or the action refers to an image ID known to be unavailable. Identify the field.
-1: prior_identical_steps contains an executed match. Cite its step. The same function on a different image, box, query, or argument list is a distinct call.
0: A necessary input cannot be verified from the record. Identify what is uncertain.
+1: The call meets its contract and has no exact match. Judge a crop's coordinates relative to its named source image. Expected gain and contents of unseen pixels are outside this axis.
History contains every executed call, its execution status and any system diagnostics. Check image references against available_image_ids. Use system_feedback for additional execution errors or warnings. Tool result text and pixels are withheld. Their absence is not an execution failure.
````

</details>

<details>
<summary>S_VISUAL</summary>

````text
Judge whether the available observations are sufficient to return the submitted answer to this question.
+1: The available observations support the submitted answer.
0: Sufficiency remains uncertain. The main agent may have seen detail unavailable to you.
-1: The submitted answer lacks necessary support or conflicts with the observations.
The information array contains every successful tool call and its actual feedback in execution order. Attachment numbers start at 1 and refer to the returned images in this request, in order. Inspect those images together with their source calls and text. The original question images are visible to the Planner but are not separately attached here. An empty detection does not establish absence. A caller-supplied label or box is not independent visual evidence.
Reference questions and correct answers from separate images illustrate the answer format. Judge this candidate using only its own evidence.
````

</details>

下方 EARLY、N、G、S_BASIC 为早期 v3-new 对照模板。v3-lanes 使用上方三段评审提示词。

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
