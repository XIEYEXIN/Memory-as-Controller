# MuSEAgent · Memory as Controller

**MaC 主方法为 v3-lanes**。v3-fixed、v3-program-g、v3-joint-n 和 v3-stop 为消融，BG-MaC 为单独框架。

每轮仍可产生多个候选。单个候选只允许调用一个工具或提交一个答案，最终只执行一个动作。恢复也遵循同一限制。ReAct 沿用 JSON，MaC 沿用原生工具格式。多调用提案整项判无效。单个工具仍可按其接口接收多个图片 ID。

模型评估器复用主 Agent 收到的原始题图。N、S 额外接收成功工具返回的图片和文字，G 只接收原图与执行诊断、调用记录和契约。程序 G 校验图片 ID 和参数。普通 S 保留四组问答示例，v3-stop 与 BG-MaC 不使用示例。新评测使用独立目录，协议标记为 `single-tool-originals`。

## 单次请求与失败反馈

ReAct 和全部 MaC 版本共用 20 次动作预算。不同候选和一次策略恢复依旧保留。候选筛选仅作用于普通候选池，恢复动作 R 直接交给工具，允许重复。缺参由工具校验。工具显存不足等执行错误消耗当前步，传回下一轮 Planner 和 G，不自动重试。N 与 S 仅读取成功的观察。无法解析的动作扣一次预算并反馈，无虚构工具记录。每个评估请求只调用一次，缺分保留为空。

达到上限或执行无法继续时，用原题、原图和独立 no-tool 相同的种子与温度请求一次。兜底失败记为未提交，计入分母，继续下一题。独立 no-tool 不再兜底。新协议单独保存，旧协议已完成题不自动重跑。

[历史成绩](docs/evaluation/seeds.md) · [基准与数据](docs/evaluation/README.md) · [配对诊断](docs/diagnosis/README.md) · [轨迹复核](docs/diagnosis/cases.md) · [历史研究分析](docs/analysis/README.md)

分支 `image/museagent` 使用 [MuSEAgent](https://arxiv.org/abs/2603.27813) 的图像工具、图片编号和执行循环。八个入口共用 Qwen3.5-9B Instruct、题单和解码种子。历史结果来自旧协议，不用于表示本次消融的表现。

## 独立框架 · [Belief-Gated MaC 提示词审核稿](docs/belief-gated/README.md)

`bg-mac` 沿用 v3-lanes 的逐次提案，池内仅保留工具。选项概率单独读取。N 与 S 可看到原图和成功返回的图片。第一轮优先保留直接核验和必要中间步骤。补查工具通过程序校验后直接执行，每题最多一次。当前只完成离线验证，已加入新版 HR-Bench 运行入口。下文 v3 决策及恢复公式仅适用于原有版本与消融。

## 三个对照与四个独立消融

- **[No-tool](#no-tool)** · `notool`。原始图片、问题和选项 → 一次作答。T=0.1，动作轮数为 0。
- **[ReAct](docs/react/README.md)** · `react`。每次生成一个 JSON 工具调用或一个答案。T=0.1。
- **[MaC v3-lanes](docs/v3-lanes/README.md)** · `v3-lanes`。根据尚缺的证据逐次补提，五个补提方向均可提出工具、答案或放弃。
- **[消融 1 · 固定方向多采样](docs/ablations/v3-fixed/README.md)** · `v3-fixed`。用固定的工具类别约束四次补提，保留自由首提和一次自由补提。所有候选均由模型提出。
- **[消融 2 · 程序校验 G](docs/ablations/v3-program-g/README.md)** · `v3-program-g`。在 v3-lanes 的候选池上做合法性与重复过滤，只让模型评 N 和 S。
- **[消融 3 · 联合四档 N 与加权决策](docs/ablations/v3-joint-n/README.md)** · `v3-joint-n`。在 v3-lanes 的候选池上联合评 N，保留逐项模型 G 和 S，提高工具评审的决策权重。
- **[消融 4 · 终答复核](docs/ablations/v3-stop/README.md)** · `v3-stop`。用证据缺口检查替换普通候选的 S。混合池逐个复核答案。纯答案池先用基础分选出一个答案，再决定是否单独提一次工具。

四个消融分别与 v3-lanes 比较，互不叠加。消融 3 将联合输入、四档评分和调权放在一组，不能据此单独估计其中任一项的效果。

## No-tool

system 使用 FRESH，user 包含原始图片、图片编号、问题、选项和答案格式。无历史、工具或评语。[完整原文](#逐阶段提示词)与 ReAct 耗尽预算后的独立作答一致。

## ReAct 基线

工具说明 → 图片和题目 → 已执行历史与真实反馈 → 单动作格式要求。允许工具前有简短说明，末行必须是单个 JSON 对象。提交答案使用 `{"tool":"ReturnAnswer","args":{"answer":"B"}}`。截断或非法回复不执行，消耗一轮并向下一轮反馈失败。20 步耗尽后使用与 No-tool 相同的题目、图片和派生种子独立作答。完整请求与输出见 [ReAct](docs/react/README.md)。

## MaC 的提案与决策

五个 v3 版本的首提 T=0，之后 T=1。每次只提一项，最多六次提案，四个不同合法候选即停。放弃当前方向不会终止整轮。未选候选不执行。

**v3-lanes** 的五次补提依次检查目标或缺失观察、换区域或测量、是否足以作答、独立核验、其他遗漏路径。

**v3-fixed** 按固定顺序补提。

1. 定位，限 `localize_objects`。
2. 局部查看，限 `crop`、`zoom_in`、`visualize_regions`。
3. 自由补充，允许工具或终答。
4. 读取与测量，限 `ocr`、`estimate_region_depth`、`estimate_object_depth`、`calculator`。
5. 相似度比较，限 `get_image2images_similarity`、`get_image2texts_similarity`、`get_text2images_similarity`。

本轮池中已包含某类工具则跳过对应受限方向。候选函数越类即拒绝。跳过不补位，后续请求沿用原方向编号派生种子。恢复仍允许提交答案或任意合法工具。程序只做校验、去重和跳过，不生成裁剪或其他候选。

### 基本流程与评审分支

1. **输入**　11 个工具定义和说明 → 原图、题目和选项 → 完整已选调用、调用前说明、文字与图片反馈 → 本轮提案要求和输出格式。最近两次已选工具的反馈之后临时附执行前短评。
2. **提案**　每次只使用已经执行的历史。本轮已入池候选另列为未执行动作。跳过方向和短评不改变实际工具步数。
3. **解析与过滤**　无工具的回复从末尾 `Answer: A` 等取选项，内部表示为 `ReturnAnswer`。检查工具名、参数 JSON Schema、调用数量与选项范围。一次提出多个函数或混合工具和答案时，整项拒绝。按解析后的动作去重。消融 2 在提案结束后额外检查历史重复与执行前提，排除整项后不补采。
4. **同前缀重算基础分**　多候选时，在相同图文消息后接 ACTION、函数说明和 BASE。逐候选将规范 JSON 作为未结束的 assistant 尾部，用 `prompt_logprobs` 一次读取该动作各位置真实 token 的条件 logprob。核验切分边界、前缀 token 完全一致、数值有限。取后缀均值，排除解释、补提方向和其余候选。K 个候选发 K 条评分请求，单候选令 z=0 并照常评审。
5. **评审**　v3-lanes、v3-fixed 对每项工具分别请求 N 和 G。v3-program-g 只对通过程序校验的工具逐项请求 N。v3-joint-n 一次向 N 提交所有工具，模型 G 仍逐项请求。每个工具调用独立获得评价。以上四种方法对每个答案单独请求 S。v3-stop 沿用逐项 N/G，答案走缺口检查。每个评审项只请求一次，失败记 null。评审并发上限 2。
6. **初选、恢复、执行**　按下式排序。如果触发恢复，给原生模型本轮候选、评审与校验错误，T=0.5 只重提一次。合法 R 直接执行，不和旧候选比较、不重评、不递归。无法执行的 R 占一轮并写回错误。只执行最后选中的动作。下一轮仅在最近两次已选工具的实际反馈后临时附对应短评。恢复工具调用占一个位置且无短评。
7. **预算**　环境最多 20 个工具步，一个动作最多调用一个工具。记录的动作轮数按一次工具调用或一次终答计 1。ReAct 和 MaC 达到上限或无法继续时用 FRESH 和初始用户消息另答一次，标记 forced。恢复终答计正常提交。兜底失败保留在分母，跳过该题。

### 决策函数

令 $P(x)$ 是重算动作时的公共前缀，$t_{i,\ell}$ 是第 $i$ 个规范动作的第 $\ell$ 个 token。基础分是长度归一化的对数似然。

$$
z_i=\frac{1}{L_i}\sum_{\ell=1}^{L_i}\log p_\theta(t_{i,\ell}\mid P(x),t_{i,<\ell}),\qquad
\pi_0(a_i\mid x)=\frac{\exp z_i}{\sum_j\exp z_j}.
$$

v3-lanes 和 v3-fixed 的工具用 N、G，答案用 S，取值为 $-1,0,1$。$F_i$ 为可用轴的算术平均。全部缺失时该项对排序贡献为 0，日志仍保留 null。控制强度 $\beta=2$。

$$
\pi(a_i\mid x)=\frac{\pi_0(a_i\mid x)\exp(2F_i)}{\sum_j\pi_0(a_j\mid x)\exp(2F_j)},\qquad
i^*=\arg\max_i(z_i+2F_i).
$$

**消融 2** 对工具执行额外的程序校验。成功调用和明确的非瞬时失败均不能原样重复。唯一一次完全匹配发生在上一次工具调用且明确为瞬时故障时允许 Planner 再次主动提出该项。调用不合格即拒绝该项，拒绝原因提供给恢复请求。校验通过的工具得分为 $z_i+2N_i$。程序 G 只筛普通池。恢复工具直接交给执行器。模型不收到 G 请求。

**消融 3** 把 N 的等级 $l_i\in\{0,1,2,3\}$ 映射为 $N_i=(2l_i-3)/3$，保留原模型 G。工具的排序分为

$$
d_i=z_i+3(0.75N_i+0.25G_i)=z_i+2.25N_i+0.75G_i.
$$

某轴失败时只计有效项，不重新分配缺失权重。上述四种方法的普通答案使用 $z_i+2S_i$。例如 N=−1 且 G=+1 时，原版对工具的修正量为 0，消融 3 为 −1.5。N=G=+1 时，修正量由 +2 提至 +3。权重为开发初值。

代码直接取最大值，修正量相同看基础分，总分再同分取先提出的一项。普通轮可以只有一个合法动作。恢复按代码顺序检查空池、全池所有适用轴都有效且均为 −1、纯终答池且每项至少一个 −1。当前答案只有 S，第三项已经被第二项覆盖。缺分不会满足全负。

**消融 4** 用无示例的缺口评估器替换 S，保留 v3-lanes 原生提案和 N、G。

- 混合池逐项复核答案。要求补查的答案不参加本轮排序。允许提交时按 $z_i+2$ 参与排序，复核缺失时只用 $z_i$。若所有答案均被否决且所有工具均为双负，沿用普通恢复。该自由恢复可直接返回答案。
- 纯答案池只在已入池答案中取 $z_i$ 最高项。允许提交或复核缺失时保留它。要求补查时强制 Planner 生成一个工具，经 N、G 双 +1 才执行，否则提交暂定答案。每题最多额外提一次工具，已补查或剩余不足两步时跳过纯答案复核。该路径不触发自由恢复。
- 纯工具池和空池沿用普通选择与恢复。完整输入、输出和算例见[终答复核](docs/ablations/v3-stop/README.md)。

### 复核与配置

- [控制器](image_mac/controller.py) · [完整提示词常量](image_mac/prompts.py) · [请求、随机种子和 logprob](image_mac/wire.py) · [运行入口及四组示例](image_mac/run.py) · [工具及图像历史](agent/mm_agent.py) · [题单与摘要](protocol/)
- [原作者数据](https://huggingface.co/datasets/ShijianW01/MuSEAgent-Eval) 中 VStar、HR_Bench 跑完整 evaluation，Zoom_Bench、MME_RealWorld_Lite 默认固定抽取 100 题，`--full-split` 可改为全量。其余 6 个基准各 100 题。四组示例选自同一基准的 exploration，检查图片摘要与题干，保留单一匹配的正确选项。前三项消融展示 HR-Bench 的四组独立提示示例。v3-stop 不加载参考问答。评测题面和权重保留在本地。
- 解码 seed 与抽样 seed 分开。请求种子取 `SHA256(canonical([seed,...parts]))` 的前 4 字节大端无符号整数。题标识为 `bench:idx`，步号从 0 起。提案追加 `step,"proposal",i`（恢复 i=6），独立评审追加 `step,"normal",i,axis,attempt`，联合 N 追加 `step,"normal","joint_evidence",attempt`，缺口复核追加 `step,"normal",i,"answer_gap",attempt`，强制补查提案追加 `step,"gap_tool"`，补查评审追加 `step,"gap_tool",0,axis,attempt`，ReAct 追加 `step,"react"`，直接回答与兜底都只追加 `"notool"`，评审 attempt 固定为 0。T=0 首提用贪心，正温度请求按种子采样。
- 主回复及恢复上限 10,000 tokens，N/G/S 为 4,096，T=0.1。`enable_thinking=false`。请求预算实际为 `min(上限,65536−256−输入长度)`，可用空间小于 1,024 就报错。带工具的请求走 `tool_choice=auto`，`logit_bias={147926:-100,151478:-100,30543:-100}`。模型聊天模板由服务端渲染。


## 部署与复现

**[HR-Bench 六种子部署指南](docs/deployment/hr-bench.md)** · `bash scripts/run_hr100.sh 42` 按序运行八组，指定单组可用 `bash scripts/run_hr100.sh 42 react`。支持解码种子 42–47。

八个入口共用 4,096–1,048,576 像素的单图预算。Qwen3.5 按 32 像素网格对齐，原图和工具返回图经一次缩放后用 PNG 传输。每题在内存复用已编码的图片，模型端 token 计数和生成使用相同像素限制。图片可见范围仍遵循各角色的提示词。工具的源文件与原生视觉后端不变。protocol.json 的 vision 记录配置，轨迹 image_input 记录发送尺寸与来源，不保存图片。旧实验为 100,352 像素上限和 JPEG 再编码。分析文档与历史结果沿用旧口径，跨协议差异不可直接归因于控制器。

配置模型和本地工具权重路径后，在仓库根目录启动 vLLM。冻结配置为单卡 bfloat16、FlashAttention、前缀缓存、上下文 65536，服务端解析原生工具回复。

```bash
export MODEL_PATH=/path/to/Qwen3.5-9B
export PREVIEW_DIR=/path/to/preview
python -m scripts.preview_react "$MODEL_PATH/chat_template.jinja" "$PREVIEW_DIR"
CUDA_VISIBLE_DEVICES=0 PORT=8000 bash scripts/serve_image_model.sh --chat-template "$PREVIEW_DIR/react.jinja" \
    --no-async-scheduling --max-num-seqs 1 --max-num-batched-tokens 4224 \
    --long-prefill-token-threshold 2112 --gpu-memory-utilization 0.60
```

六个 MaC 入口启动前会校验聊天模板。ReAct 和 No-tool 也能复用同一服务。每次调用 `python -m image_mac.run` 只运行指定的一个模式。更换模式时同步更换输出目录。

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

ReAct 的 JSON 终答会先转换成统一答案格式。判分从最后一个 Answer: 后取第一行，按选项标识或文本匹配，详见 [判分逻辑](runner/runner.py)。每组目录独立锁定代码、模型、题目、示例和种子。重复运行相同命令可从已提交题目继续。每题只存结果和压缩的文字轨迹。工具权重路径见 `tool/model_config.py`，本地 SAM3.1 使用配套的 SpatialClaw 环境。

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

下方给出固定文本与输出约束。完整拼接示例见 [ReAct](docs/react/README.md)、[v3-lanes](docs/v3-lanes/README.md) 和[四个消融](docs/ablations/README.md)。J 表示按键排序的紧凑 JSON。

- No-tool 使用 FRESH 和 No-tool / user。两个 Planner 都将答题格式放在历史之后。ReAct 用纯文本工具定义和单 JSON 指令。MaC 常规提案通过原生 tools 接口传入相同工具定义。v3-stop 的强制补查单独使用纯文本工具定义和单工具 JSON 约束。
- MaC 每次提案先写当前步号，再写提案指令，补提时附本轮未执行的动作列表，末尾给出输出要求。受限请求不含终答格式，补提允许 NO_ALTERNATIVE。恢复只有一次，使用本轮的候选、评分和错误。
- 计算基础分时，在相同历史后追加 ACTION、Registered functions 和完整函数定义，再接 BASE 和规范动作后缀。评审不接收补提方向或基础分。只有联合 N 能同时看到其他工具候选。

**工具与历史的固定格式**

```text
assistant.tool_calls = [{"id":"call_{step}_{i}","type":"function","function":{"name":"{name}","arguments":"{J(args)}"}}]
tool (tool_call_id 对应上项) = Generated {output_id}: {description}. {formatted_data}
user = {output_id}: {description}
       {returned image}
user = REVIEW + "\n" + J(该动作评审)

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

**逐项评审与恢复包的动态模板**

消融 2 省略 G。消融 3 的 N 改用下方联合输入，G、S 沿用逐项模板。消融 4 替换 S，输入见下方独立模板。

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
     | {"args":{"answer":"{letter}"},"tool":"ReturnAnswer"}
成功记录 = {"call":{call},"group":{动作步号},"step":{工具步号},"success":true,"observation":"{实际文字反馈}","attachments":[返回图在本次附件中的序号...]}
执行记录 = {"call":{call},"group":{动作步号},"step":{工具步号},"success":{true|false},"error":"{错误}","warning":"{警告}","warnings":[警告...]}
candidate = {"call":{call},"candidate_id":"{从0起的序号}"}
附件 = 主 Agent 的原图 + 按成功调用顺序排列的所有工具返回图，序号从 1 开始。无图时仅发送 JSON 文本。

N.user = 附件 + J({"original_image_count":原图数量,"candidates":[candidate],"information":[全部成功记录...],"question":题干与选项,"remaining_action_rounds":20-step})
G.user = 原图 + J({"original_image_count":原图数量,"available_image_ids":[可用图片编号...],"candidates":[candidate],"history":[全部执行记录...],"prior_identical_steps":[完全匹配的步号...],"question":题干与选项,"system_feedback":[其他系统反馈...]})
S.user = 附件 + J({"original_image_count":原图数量,"candidates":[candidate],"information":[全部成功记录...],"question":题干与选项})

grade = {"evaluation":"{sentence}","score":{-1|0|1},"suggestion":"{sentence}"} | null
评审 = {"consistency":grade,"evidence":grade} | {"sufficiency":grade}
恢复包 = {"candidates":[call,...],"grades":[评审,...],"trigger":"{trigger}","validation":["{错误或重复说明}",...]}
```

G 对照历史逐次比较函数名及参数。错误和警告字段按实际情况提供。N、S 在原图之外只接收成功调用的反馈。成功但未检测到对象的结果也保留。无返回图时省略该条记录的 attachments。短评只在该动作的工具消息和相应图片之后插入。

**消融 3 的联合 N**

system 为 JOINT_N。user 与单项 N 共用同一批历史附件和文字，candidates 仅列工具项，沿用池内 ID。纯终答池跳过此请求。返回等级按 ID 回填，不按数组顺序。漏评、重复 ID 或格式无效的项单独补评一次。只有选中工具的 level、映射后的 score、评价及建议与该工具的 G 短评一起出现在后续两组历史里。

**消融 4 的缺口检查与补查提案**

新 S 不使用 FORMAT 或参考示例。补查时将 11 个工具契约以文本放在原 system 的前面。保留原图、题目和本轮前已执行的真实历史。补查输出约束随工具注册表生成。[完整评审请求与输出约束](docs/ablations/v3-stop/README.md#3-逐项评审) · [强制提案拼接与完整 Schema](docs/ablations/v3-stop/README.md#7-强制补查)

```text
S.system = GAP_REVIEW
S.user = 附件 + J({"original_image_count":原图数量,"question":题干与选项,"candidates":[candidate],"information":[全部成功记录...],"available_image_ids":[可用图片编号...],"available_tools":[各 function 对象...],"remaining_action_rounds":20-step})
gap = {"check":true|false,"evaluation":"{sentence}","gap":"{sentence}"|null,"tool":"{name}"|null}
补查末条 user = "Action round {step+1}." + "\n\n" + GAP_FORCE + "\n\n" + J({"evaluation":评价,"gap":待查事实,"suggested_tool":建议工具名}) + "\n\n" + GAP_OUTPUT
```

<details>
<summary>GAP_REVIEW</summary>

````text
Decide whether to delay this proposed answer for one concrete tool check.
Use the question, options, proposed answer, successful calls and their feedback, available image IDs, tool contracts and remaining steps.
Inspect what the original and returned views actually show, including whether the relevant target is visible and legible.
Request a check only if a specific unresolved visual fact could change the answer and one available tool can use the current inputs to test it before the budget runs out.
Allow submission if the evidence suffices, no useful check is feasible, or the proposed check would merely repeat an observation. Missing text alone does not establish a visual gap. A partial view does not invalidate observations from other views.
The first original_image_count attachments are the original question images, in order from img_0. Attachment positions start at 1. Image IDs start at 0.
The information array contains successful calls and their actual feedback in execution order. Tool images follow the originals. Attachment positions in information count from 1 across the entire request. Inspect the original and returned images with the source calls and text. An empty detection does not establish absence. A caller-supplied label or box is not independent visual evidence.
Never recommend another answer or assume an unexecuted result. Return exactly one JSON object with check, evaluation, gap and tool.
Give one concise English sentence in evaluation. For check=true, state one testable fact in gap as one concise English sentence and name one registered function in tool. For check=false, set gap and tool to null. Each sentence must end with a period and use at most 18 words and 140 characters.
````

</details>

<details>
<summary>GAP_FORCE</summary>

````text
## One additional observation

A reviewer requested a check. The review may be mistaken and is not an observation.
Use the question, images and actual results to propose exactly one tool call testing the missing fact. The suggested tool is optional. Use only available inputs.
````

</details>

<details>
<summary>GAP_OUTPUT</summary>

````text
## Response format

Return only one JSON object with exactly two fields: "tool" and "args".
Use a registered function name and its execution arguments. Do not give a final answer, a list, an explanation or NO_ALTERNATIVE.
````

</details>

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
<summary>No-tool / user</summary>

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
The first original_image_count attachments are the original question images, in order from img_0. Attachment positions start at 1. Image IDs start at 0.
The information array contains successful calls and their actual feedback in execution order. Tool images follow the originals. Attachment positions in information count from 1 across the entire request. Inspect the original and returned images with the source calls and text. An empty detection does not establish absence. A caller-supplied label or box is not independent visual evidence.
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
The first original_image_count attachments are the original question images, in order from img_0. Attachment positions start at 1. Image IDs start at 0.
History contains every executed call, its execution status and any system diagnostics. Check image references against available_image_ids. Use system_feedback for additional execution errors or warnings. Use the originals only for input references and argument constraints. Tool result text and returned pixels are withheld. Their absence is not an execution failure.
````

</details>

<details>
<summary>S_VISUAL</summary>

````text
Judge whether the available observations are sufficient to return the submitted answer to this question.
+1: The available observations support the submitted answer.
0: Sufficiency remains uncertain after inspecting the supplied images and observations.
-1: The submitted answer lacks necessary support or conflicts with the observations.
The first original_image_count attachments are the original question images, in order from img_0. Attachment positions start at 1. Image IDs start at 0.
The information array contains successful calls and their actual feedback in execution order. Tool images follow the originals. Attachment positions in information count from 1 across the entire request. Inspect the original and returned images with the source calls and text. An empty detection does not establish absence. A caller-supplied label or box is not independent visual evidence.
Reference questions and correct answers from separate images illustrate the answer format. Judge this candidate using only its own evidence.
````

</details>

<details>
<summary>FRESH</summary>

````text
Answer the image question using the supplied original images. Follow the response format in the question.
````

</details>

<details>
<summary>REVIEW</summary>

````text
Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output.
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
<summary>FORMAT</summary>

````text
Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.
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
<summary>ReAct / output</summary>

````text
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

Do not combine a tool call with an answer. Do not use action lists, XML tags or Markdown fences. Write nothing after the JSON object.
````

</details>

<details>
<summary>ReAct / invalid</summary>

````text
The previous action failed validation. No tool was executed and no answer was submitted. Return exactly one valid JSON action for this turn.
````

</details>

<details>
<summary>ReAct / length</summary>

````text
The previous action failed because the response reached the generation length limit. No tool was executed and no observation was produced. Choose the next action using the existing evidence. Keep your response concise.
````

</details>

<details>
<summary>MaC / first</summary>

````text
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

Do not include any text after the answer.
````

</details>

<details>
<summary>MaC / recovery</summary>

````text
Action round 1.

## Revise the next action

The previous proposals were not executed. Review the validation errors and the evaluations and suggestions below. They may be mistaken. Each grade refers to the proposal at the same position. Use only the question, images and actual tool results as evidence.

{"candidates":[],"grades":[],"trigger":"no_legal_candidates","validation":["{validation error}"]}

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

Do not include any text after the answer.
````

</details>

<details>
<summary>v3-fixed / restricted</summary>

````text
Propose one useful next check in the assigned tool family.

Choose a check that can resolve a specific missing observation using inputs already available.

Use exactly one function from the assigned family.

Earlier proposals are unexecuted. Do not assume their results.

If this family cannot provide useful additional evidence, return NO_ALTERNATIVE alone.

Do not submit an answer.
````

</details>

<details>
<summary>v3-fixed / free</summary>

````text
Propose one distinct next action.

Use one native tool call to check a useful unresolved detail, or submit an answer if the available evidence is sufficient.

Earlier proposals are unexecuted. Do not assume their results.

Return NO_ALTERNATIVE alone if there is no useful alternative.
````

</details>

<details>
<summary>v3-fixed / 1</summary>

````text
Assigned family: Object localization.

Use localize_objects to locate or re-identify the target.

After an empty detection, try a different visible description only if it can still identify the requested target.
````

</details>

<details>
<summary>v3-fixed / 2</summary>

````text
Assigned family: Regional inspection.

Use crop, zoom_in, or visualize_regions to inspect a relevant region or its surrounding context.

A new drawing alone does not reveal additional visual detail.
````

</details>

<details>
<summary>v3-fixed / 4</summary>

````text
Assigned family: Reading, measurement, and computation.

Use ocr, estimate_region_depth, estimate_object_depth, or calculator.

Choose an operation that can provide a useful observation or intermediate result using existing inputs.
````

</details>

<details>
<summary>v3-fixed / 5</summary>

````text
Assigned family: Visual and textual comparison.

Use get_image2images_similarity, get_image2texts_similarity, or get_text2images_similarity.

Specify a comparison relevant to the question through the arguments.
````

</details>

<details>
<summary>JOINT_N</summary>

````text
Evaluate the expected evidence gain of the proposed tool actions for this image question.
You receive the question, options, successful historical tool calls and their feedback, remaining action budget, and unexecuted tool candidates.
Score each candidate independently against the same history. Several candidates may deserve the same level. Never assume that another proposal will run.

3 = Directly checks a decisive unresolved detail with a suitable input or a clearly better view.
2 = Supplies a necessary intermediate observation that a later step can still use.
1 = A relevant recheck with uncertain additional value.
0 = Irrelevant, already resolved, purely decorative, or unusable within the remaining steps.

A detector query, a supplied label and a similarity score do not establish what an unseen image says. Do not penalize a useful intermediate step for failing to solve the entire question.
The first original_image_count attachments are the original question images, in order from img_0. Attachment positions start at 1. Image IDs start at 0.
The information array contains successful calls and their actual feedback in execution order. Tool images follow the originals. Attachment positions in information count from 1 across the entire request. Inspect the original and returned images with the source calls and text. An empty detection does not establish absence. A caller-supplied label or box is not independent visual evidence.

Return one JSON object with a reviews array. Include each candidate_id exactly once, unchanged. Each item must contain candidate_id, level, evaluation and suggestion.
Give the decisive assessment in evaluation and one actionable next step in suggestion. Write each text field as one concise English sentence ending with a period, at most 18 words and 140 characters. Base advice on the current state; never predict a tool result.
````

</details>

<details>
<summary>JOINT_N_SCHEMA · 工具 ID 0 和 2</summary>

````text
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
                  "2"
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
````

</details>
