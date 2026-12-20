# VideoXAgent · ReAct 与 MaC v3

本分支在 [VideoXAgent 原生代码 c707639](https://github.com/go-agent-x/VideoXAgent/tree/c7076397fb89ef5819085e144ad8454dabe2430d) 上保留 DeepAgents、LangGraph 与 MCP 接口。主控只使用文字，视觉工具读取视频或图片。三种方法共用同一套 14 个函数、题目、主系统提示、预算和执行器。默认 Qwen3.5-9B Instruct，关闭思考模式。

- [首轮完整模型输入](docs/QWEN.md) 包括 Qwen 聊天模板、原生工具定义、系统提示、示意题和回答起始位置。
- [逐轮提示词、评审、恢复、预算和摘要](docs/PROMPTS.md) 按请求顺序展开每一轮的全部角色消息。评审有完整输出 schema。
- [14 个工具的入参、实际返回、视觉模型提示词](docs/TOOLS.md) 说明每个 JSON 字段怎样传给下一步。
- [验证记录与适用范围](docs/VALIDATION.md) 区分接口验证、真实模型短验证及尚未验证的部分。

## 按需视觉输入

主控、基础打分与 G 始终只读文字。N、S 按动作轮接收成功工具输出的图片。工具返回的秒数、图像路径和视觉描述随历史传递。初始帧不进入提案、基础打分、评审或恢复请求。

- `moment_retrieve(video_path, query)` 在请求区间内均匀抽取最多 32 张小图，默认 16 张，长边上限 384。视觉模型返回最多三个样本编号，程序映射为对应秒数和邻近搜索窗口。可将窗口交给 `query_segment_detail` 复查。采样漏检不能证明目标不存在。
- `ocr_frame_text(video_path, time_sec)` 读取一个时刻的画面，可用原图像素框 `bbox` 先裁剪再转写。两项扩展各使用一次本地 Qwen 视觉请求，沿用工具的解码种子和输出上限。未加载上游的 CLIP、Moment-DETR 或 PaddleOCR。

## 1. 原生 ReAct

视频路径、问题与选项 → 主控先规划再决定动作 → 一条回复含一组工具调用或一个答案 → MCP 分别执行所选调用 → 各项的工具消息交回主控 → 继续或以 `Answer: X` 收尾。

- 主控首轮就看见原题、所有选项、视频的绝对路径、14 个工具定义、三阶段调查策略。它可以在调用前写一段计划，后续按反馈修订。没有额外的开头规划请求，没有 Jupyter、Python 表达式或持久变量。
- 原生主控可以在一条 assistant 回复中携带多个 OpenAI `tool_calls`。这些调用共享执行前状态，LangGraph 分发给各个工具，等实际结果返回后才进入下一轮。某项失败不撤销已成功的同组调用。模型希望利用本组返回的文件时必须等到下一轮。
- 例如首轮可同时取视频时长和抽帧。若返回 `{"output_path":"/example/frame.jpg"}`，下一轮将实际字符串 `"/example/frame.jpg"` 作为 `inspect_image.image_path`。多帧取 `output_paths` 数组供 `concat_images.image_paths`，再把合成图的路径交给读图工具。文件名和时间本身不证明画面内容。
- 主控回复带工具时按工具组处理。无工具时判断末行的单个合法选项，支持 `Answer: A`、单独的字母、常见 Markdown 加粗和括号。只接受该题实际存在的选项。无独立 ReturnAnswer 工具。
- `inspect_image`、`query_segment_detail` 发起视觉模型请求。前者读取一张已生成的图片，后者按照指定秒数抽样，最多 32 帧，逐帧标注实际采样时间。模型返回直接观察、回答和不确定性。其余非视觉模型工具在本地处理媒体，不需要常驻的 SAM3、DA3 或外部 API。

### 与上游和历史配置的差异

上游目录含 43 个 MCP 服务、71 个函数。这里沿用本机原有的 10 函数轻量配置，加入同服务内的直接时间帧差与区间相机运动，再加两个本地视觉扩展，共 11 个服务、14 个函数。保留原生图与预算中间件。关掉文件系统、待办列表、子智能体等通用工具。沿用存档中的轻量视觉版系统提示，移除对音频、字幕、场景描述等已关闭功能的推荐。更新工具字段描述和样本路径约束。

ReAct 的主控温度采用 0.1，以便随机解码。旧 35B 配置使用过 0。原批处理器的 API 重试与连续五次工具失败中断未启用。原系统提示限制连续调用同一个工具五次，这条是文字指导。三种方法均按下方统一的执行、错误与收尾规则处理。这里复现的是原生接口与控制流程，未复现原论文全部模型、工具和分数。

## 2. MaC 改动

本轮可见的原生上下文 → 首项与补采 → 解析、去重 → 同一前缀的动作基础分 → 逐候选独立评审 → 选择一个完整回复 → 原生工具节点或原生答案。

### 候选提出

同一状态最多 6 个位置，得到 4 个不同候选即停。首项 T=0，直接用当前 ReAct 请求，不附方向指令。其余位置 T=1，逐次提出一条完整的备选回复。只展示已入池的本轮未执行动作，不展示其计划，不把未执行提案当作观察。可以回复 `NO_ALTERNATIVE`，该位置跳过。

**v3-lanes** 依次询问五种证据缺口。依次检查易误认的事件、主体或区间，改换时间或视图，考虑已有证据是否足够作答，独立复核重点判断，最后寻找此前遗漏的途径。五个位置都可作答。

**v3-fixed** 的首项和第 4 个位置自由提出工具组或答案。其他四个位置只允许所属类别内的一组调用。已有候选含该类工具时，跳过这个位置并保留后续种子编号。

| 位置 | 方向 | 可调用函数 |
| --- | --- | --- |
| 1 | 原生首项 | 任意工具组或答案 |
| 2 | 时间定位 | get_video_duration、generate_thumbnail_grid、scene_change_detect、moment_retrieve |
| 3 | 准备视图 | extract_frame、spatial_crop、concat_images |
| 4 | 自由选择 | 任意工具组或答案 |
| 5 | 变化与运动 | diff_two_frames、diff_video_timestamps、detect_camera_motion_type、analyze_camera_motion |
| 6 | 读取画面 | inspect_image、query_segment_detail、ocr_frame_text |

一条回复如果包含三次调用，它占一个候选，整组评分，选中后全部执行。不会拆成三个候选。去重保留调用顺序，补齐工具 schema 声明的默认值，统一相等的整型数值，去掉调用 ID 和计划。最终仍执行模型原始调用。参数格式合法但缺参的提案可以进入 G 检查，选中后由同一校验器返回具体错误。固定方向越界、不可解析的调用、截断和越界答案不入池。

### 评估器

每个评估器每次只读一个候选。共同输入有原题、选项、视频路径和本候选的执行字段。看到的历史截至本轮开始。没有主控自由文本、其他候选、历史评分、未来返回、正确选项或问答样例。N 和 S 在同一份成功调用记录上评审。按动作轮分别收集成功生成的网格、抽帧、裁剪和拼图，同轮多个工具合并计算，按输出路径去重。每轮最多两张且每张不超过 8 MiB 时全部附上，标明轮次、调用位置和路径。某轮超过两张、图片缺失或无法读取时，仅该轮保留完整文字。历史各轮可以累计，例如 2、3、1 张的三轮会附第 1 和第 3 轮共 3 张。服务单次请求硬上限为 64 张，优先容纳最近的完整轮次。请求上下文不足时先在分词阶段去掉整组附件，再检查完整文字和输出预算，只生成一次。运行日志只保存附件数量和哈希。视觉工具内部抽样未作为图片文件返回时，仅保留实际文字反馈和时间信息。

例如网格从左到右、从上到下第 k 张对应 timestamps[k-1] 秒。主控调用 inspect_image 取得位置描述，再用秒数调用 extract_frame 或 query_segment_detail。G 保留所有已执行调用的参数、成功或失败状态、错误、警告及可用文件清单。

| 评审 | 附加输入 | −1 | 0 | +1 |
| --- | --- | --- | --- | --- |
| N，整个工具组的预期增益 | 成功调用、实际查询、返回文本和来源、可附的工具产图、剩余图步 | 重复已解决检查、无关、产物来不及用 | 复核或增益不明 | 有望补到缺失观察或必要中间输入 |
| G，整个工具组的可执行性与重复 | 候选所用契约、原视频和已存在文件、全部历史调用与状态、错误警告、相同参数的历史位置 | 违反契约、依赖尚未生成的文件、整组重复或组内完全重复 | 执行条件待核实 | 合法且不同 |
| S，单个终答的证据充分性 | 与 N 相同的成功记录、来源、反馈及剩余图步 | 缺必要证据或与观察冲突 | 有相关观察，仍不能确认 | 证据支持该选项 |

三个输出都是 `score`、`evaluation`、`suggestion`。评分只取 −1、0、1。提示词要求评价和建议各一句英文，程序校验非空、单行、每项最多 140 字符。多帧调用部分成功时，G 收到逐帧错误和 partial 状态，N、S 保留实际成功数据和错误明细。一次失败保留 null 和原因，成功轴继续生效。只有最近两个已执行工具组可临时附已选评价和建议，放在相应整组真实反馈之后。历史压缩掉的组不再附评价。普通下一轮看不到未选评分，评审本身也看不到这些短评。

### 决策

令 P 为同一历史、已选短评和统一动作序列化指令形成的前缀。工具组表示为有序的 `tool_calls`，终答表示为 `final_answer`。只对规范 JSON 动作后缀的真实 token 做平均。该值是统一表示下的动作偏好，和原生 XML 与自由计划整段的采样概率有区别。

$$
z_i=\frac{1}{L_i}\sum_{j=1}^{L_i}\log p_\theta(t_{i,j}\mid P,t_{i,<j}),\qquad
\pi_0(a_i\mid x)=\frac{e^{z_i}}{\sum_k e^{z_k}}.
$$

工具的 F 是可用 N、G 的算术平均。终答的 F 取 S。全部适用轴缺失时只用 z，记录中 F 仍为 null。正常选择使用下式，完全同分时取先入池者。

$$
m_i=e^{2F_i},\qquad
\pi(a_i\mid x)=\frac{\pi_0(a_i\mid x)m_i}{\sum_k\pi_0(a_k\mid x)m_k},\qquad
i^*=\arg\max_i(z_i+2F_i).
$$

每个不同动作发一次 teacher-forcing 请求，取整段 prompt_logprobs。新生成的一个 token 不计分。每个动作核对全序列 token、后缀边界、同一轮的公共前缀和真实 token 的 logprob。不会逐 token 发推理请求，也不假定一次请求已算完四个候选。单候选省略基础评分，仍执行适用评审。

### 恢复与结束

1. 空池，或所有候选的全部适用轴都明确为 −1，触发一次重提。全终答且所有 S 都为 −1 属于后一种情况。缺分不会触发全负分判定。N、G 一正一负正常平均。
2. 主控在本轮真实历史后收到动作、各候选编号、评价、建议、校验错误和重复或放弃状态，T=0.5 重提一条不受类别限制的原生回复。合法 R 直接执行或提交，不重评，不再比较。重复调用允许执行。
3. ReAct 或 R 的无效回复消耗一轮并给出系统错误反馈。缺参、非法路径、超时、工具显存错误和空或截断的视觉工具输出按该次工具失败处理。有效的同组结果保留。N 和 S 不采信失败内容，G 收到诊断。每个独立请求只发一次。
4. 原生预算为 125 个 LangGraph 图步骤。65%、80%、90% 阈值逐级提醒，剩余图步不超过 4 时三种方法都关闭工具，基于已有历史直接作答一次。强制收尾不再补采、评分和恢复。若该次失败则记未提交并计零分。图步耗尽本身不触发独立 no-tool。
5. ReAct、v3-lanes 和 v3-fixed 共用长度兜底。先保留原生历史摘要机会。摘要后主控输入仍超限、摘要输入超限、摘要输出因 `length` 截断，或其他必需请求因上下文预算无法发出且整题无法继续时，执行一次独立 no-tool。它只接收题目、选项和按时间排序的最多 64 帧，沿用相同题目和主种子的独立 no-tool 解码设置。工具输出、历史、摘要和评审意见均不传入。兜底自身超长、调用失败或没有合法答案时记零分，随后继续下一题。单轮无效回复、工具错误和可继续的评审缺分不触发这条规则。
6. 逐题记录保留原有轮数和工具调用数，`forced` 仍指图步预算强制收尾。长度兜底另记 `fallback=notool`、`fallback_reason` 和 `fallback_error`。汇总分别统计 `length_fallbacks` 和 `length_fallback_correct`。断点恢复遇到已开始的兜底时，读取轨迹中已有答案，没有返回则记未提交，禁止再次生成。
7. 主服务不可用、基础分校验失败等其他运行故障仍保留诊断并暂停。新旧源码哈希不同，请使用独立结果目录，保留已有冻结评测。

## 3. 运行配置

| 角色 | 温度 | 最大输出 |
| --- | --- | ---: |
| ReAct、预算强制回答 | 0.1 | 10000 |
| MaC 首项、补采、恢复 | 0、1、0.5 | 10000 |
| N、G、S | 0.1 | 4096 |
| 视觉工具 | 0.2 | 2048 |
| DeepAgents 摘要 | 0.1 | 2048 |
| 动作基础分 | 0 | 1，仅读取输入概率 |

每次请求的 seed 由实验 seed、基准、题号、轮次和角色位置经 SHA-256 派生，候选与工具位置独立。T=0 为贪心，其余使用采样。首项与 ReAct 同位置共享派生规则。每个样本独立创建图和短评缓存，复用本进程的 MCP 子进程。vLLM 使用单卡 BF16、FlashAttention、前缀缓存、65536 上下文，预留 256 tokens 安全余量。DeepAgents 按主控输入容量 55280 的 85% 触发摘要，目标保留近期约 10%。摘要不替代评估器读取的执行记录。

### 本地入口

Python 3.11、ffprobe、独立的 vLLM 0.18.1 环境和本地 Qwen3.5-9B 权重。模型、题库、密钥、媒体和结果不进入 Git。数据沿用本机 data/crossbench 下三份已冻结的 manifest.json 和 cohort.json。每份有 100 题，题目和选项与旧输入逐字比较，标准答案只在主控结束后用于统计。

```bash
test -x .venvs/base/bin/python || uv venv .venvs/base --python 3.11
uv pip sync --python .venvs/base/bin/python requirements.lock
source .venvs/base/bin/activate
python -m videox.run --benchmark lvbench --check
python -m pytest -q
python -m scripts.render_prompts --check
```

专用服务需要原生工具解析。指定一张空卡，在单独终端运行。启动脚本检查已有用户占卡总数和端口，使用本机已有的 vLLM 环境。模型目录与可执行文件可通过 MODEL_DIR 和 VLLM_PYTHON 设置。

```bash
GPU="${IDLE_GPU_INDEX}" bash scripts/serve.sh
```

下列命令各跑一份冻结题单。仅增量跑一道可加 `--limit 1`。另两份题单的参数名为 `videomme-long` 和 `videomme-v2`。

```bash
python -m videox.run --benchmark lvbench --mode react --seed 42
python -m videox.run --benchmark lvbench --mode v3-lanes --seed 42
python -m videox.run --benchmark lvbench --mode v3-fixed --seed 42
```

结果按 `results/Qwen3.5-9B/<benchmark>/<mode>/seed-<seed>/` 隔离。配置、版本指纹和题单一致才允许续跑。每题落盘前先写临时文件，完成后原子替换。断点恢复跳过已写入题，包括强制回答失败的题。turns 统计主控决策轮，含终答、无效回复和强制收尾。groups 是已选的工具组数，calls 是这些组的工具调用项数，含参数校验失败项。repairs 记录触发恢复的轮数。评分、补采和恢复不另计动作轮。压缩轨迹保留分析字段、实际工具反馈、分数和耗时，不写 base64，临时媒体随题清理。

### LVBench 四组同题评测

固定题单 100 题，主种子 42。用同一台本地服务依次运行，单个方法可用 `--limit` 限制本批新增题数。进程按已提交题目续跑。

```bash
for method in notool react v3-lanes v3-fixed; do
  python -m videox.run --benchmark lvbench --mode "$method" --seed 42
done
```

独立 no-tool 取视频帧数和平均帧率估算时长，按整数步长从第 0 帧开始抽取，最多 64 帧，长边不超过 768 像素，JPEG 质量 90。按时序交错输入序号、秒数和图片，最后附题目和选项。无系统提示、工具、历史、字幕或音频。仅生成一次，使用与 ReAct 首轮相同的种子派生规则和温度 0.1，最多 10000 tokens。未提交合法选项计零分。此配置区别于旧版 35B 的贪心解码。

## 多卡快速部署与恢复（四组同题）

四个方法共用一份冻结题单和视觉输入文件。只在不同方法之间并行。每张空卡运行一个本地 vLLM 服务，一个方法一次处理一题，主控、视觉工具和评审共用本服务。CPU 常驻 MCP 子进程跨题复用，按题清理临时媒体。这里不需要 SpatialClaw 的 SAM3 或 DA3 服务。不要给模型请求加重试，也不要缓存生成结果、并行改写逐次提案或降低预算。

### 准备

- 在数据盘建立独立工作树、缓存、日志和结果目录，记录 git rev-parse HEAD。把主环境和 ffprobe 放进 PATH，按上文安装锁定依赖。VLLM_PYTHON 指向独立 vLLM 0.18.1 的 Python，MODEL_DIR 指向本地 Qwen3.5-9B。以下从项目根目录执行。
- Video-MME long 使用 lmms-lab/Video-MME 的 ead1408f75b618502df9a1d8e0950166bf0a2a0b 版本。读取 videomme/test-00000-of-00001.parquet，按 duration 等于 long 过滤并重置行号，900 行中取 `sorted(random.Random(42).sample(range(900), 100))`。100 个 question_id 用换行连接且末尾无换行，SHA256 应为 `582fca60e9b82dee1e6030267bc52dea12fea8ec0b78583e46072007e593d58b`。只需 93 个原始视频，可从分卷 ZIP 读取中央目录后按范围下载目标成员，校验 CRC、解码和绝对路径。关闭外部字幕和音频。
- 在 data/crossbench/videomme-long 下，manifest.json 包含 benchmark 与 samples，各项提供 question_id、video_path、query、options、answer_index（从零开始）。cohort.json 为按序的 question_id 和 Question.prompt() 列表。答案只供本地离线评分。LVBench 使用自己的冻结题单，禁止混用两份输入。

```bash
export BENCH=videomme-long  # 使用 LVBench 时改为 lvbench
python -m pytest -q
python -m scripts.render_prompts --check
python -m videox.run --benchmark "$BENCH" --check
"$VLLM_PYTHON" scripts/check_cli.py
"$VLLM_PYTHON" scripts/check_qwen.py "$MODEL_DIR" runtime/schemas.json --check
```

### 调度与加速

1. 用 tmux 和调度锁保持单个队列。每隔十几秒按 GPU UUID 检查占用，连续两次无进程、低于 100 MiB 且利用率为零再分配。避开其他队列预留卡。遵守 scripts/serve.sh 的用户总卡数和显存保护。每卡使用独立端口和日志，启动前再次检查。每个工作进程只终止自己创建的服务。
2. 每个方法冻结同一提交、环境版本、参数和题单哈希。服务保留 BF16、双 FLASH_ATTN、65536 上下文、前缀缓存、qwen3_coder 自动解析、Instruct 和原生 seed。服务就绪后验证 /health、版本、工具渲染与真实调用。以下两个终端使用相同 PORT，在没有调度器托管时手动运行。

```bash
# 服务端
GPU="$IDLE_GPU_INDEX" PORT="$PORT" MODEL_DIR="$MODEL_DIR" VLLM_PYTHON="$VLLM_PYTHON" bash scripts/serve.sh
# 评测端
URL="http://127.0.0.1:$PORT/v1"
python -m scripts.check_live --url "$URL"
run_mode() {
  python -m videox.run --benchmark "$BENCH" --mode "$1" --seed 42 --url "$URL" "${@:2}"
}
# 全新单卡队列首题验证，已有结果时请跳过冒烟循环
for mode in notool react v3-lanes v3-fixed; do run_mode "$mode" --limit 1 || exit 1; done
for mode in notool react v3-lanes v3-fixed; do run_mode "$mode" || exit 1; done
```

3. 多卡时按同样顺序给各空卡分配不同方法，四组首题全部通过后再续跑。首题计入正式结果。`--limit 1` 表示新增一道。续跑时使用原冻结目录和原命令，省略 limit。检查每题 JSON、protocol.json 和压缩轨迹，已落盘的空答案也跳过。服务故障暂停并复核未提交题，禁止重发已提交请求。只保留必要的分析数据。四组完成即回收服务。

server128 的本地运维目录为数据盘下 vx，已有队列先查看该目录的 RUNBOOK.md 和 `tmux -L vx ls`。本节描述调度流程，本地队列脚本和评测产物均不入库。
