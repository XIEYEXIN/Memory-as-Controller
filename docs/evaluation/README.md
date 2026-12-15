# 图像实验 · 全种子结果与基准清单

[方法与提示词](../../README.md) · [配对诊断](../diagnosis/README.md) · [题单](../../protocol/)

[全部六种子的历史成绩与代填估算](seeds.md) · [CSV](seeds.csv)

下表记录原协议，仅供历史诊断。后续正式比较统一采用[修订版 ReAct](../../README.md#react-基线)。

截至 2026-12-14，Qwen3.5-9B，10 个基准，42 组基准与解码 seed，三种方法均已完成。共 996 个固定题位、4,176 个配对题次、12,528 次正式运行。历史对照和同种子复跑另列。这里只发布汇总。

## 全种子均值

每格为 **准确率 % ± 跨 seed 样本标准差 / 平均动作轮数**。Δ 为 MaC 减 ReAct 的百分点，胜/负为仅 MaC 正确 / 仅 ReAct 正确。不同种子反复使用相同题目，标准差仅描述解码波动。

| 基准 | 题数 × 种子 | no-tool | ReAct | MaC v3-lanes | Δ | 胜/负 |
|---|---:|---:|---:|---:|---:|---:|
| HR-Bench | 100 × 6 | 52.00 ± 1.90 / 0.00 | 63.33 ± 3.61 / 5.46 | 64.50 ± 1.64 / 3.10 | +1.17 | 85/78 |
| MME-RealWorld-Lite | 100 × 6 | 31.33 ± 1.37 / 0.00 | 41.00 ± 5.29 / 3.88 | 40.33 ± 2.80 / 2.83 | -0.67 | 69/73 |
| VStar | 96 × 6 | 49.31 ± 3.40 / 0.00 | 65.10 ± 2.53 / 5.79 | 62.50 ± 1.98 / 2.85 | -2.60 | 69/84 |
| ZoomBench | 100 × 6 | 36.50 ± 2.43 / 0.00 | 55.83 ± 3.97 / 3.70 | 49.67 ± 2.58 / 2.59 | -6.17 | 75/112 |
| CV-Bench | 100 × 3 | 84.33 ± 0.58 / 0.00 | 81.00 ± 1.00 / 3.17 | 79.00 ± 3.46 / 2.66 | -2.00 | 19/25 |
| BLINK | 100 × 3 | 56.00 ± 1.73 / 0.00 | 55.00 ± 1.00 / 1.68 | 57.00 ± 3.00 / 2.46 | +2.00 | 35/29 |
| MMStar | 100 × 3 | 75.67 ± 4.04 / 0.00 | 70.67 ± 2.31 / 2.18 | 70.00 ± 1.00 / 2.48 | -0.67 | 22/24 |
| 3DSRBench | 100 × 3 | 63.67 ± 4.93 / 0.00 | 62.00 ± 5.00 / 2.54 | 65.33 ± 2.08 / 2.35 | +3.33 | 50/40 |
| SEED-Bench-Image | 100 × 3 | 79.33 ± 1.53 / 0.00 | 79.33 ± 0.58 / 2.08 | 79.00 ± 1.00 / 2.17 | -0.33 | 16/17 |
| MMBench | 100 × 3 | 87.33 ± 0.58 / 0.00 | 84.33 ± 0.58 / 1.51 | 83.33 ± 1.53 / 2.15 | -1.00 | 13/16 |

十个基准各占相同权重，no-tool、ReAct、MaC 的宏平均准确率分别为 61.55%、65.76%、65.07%。合并全部题次后分别为 56.08%、63.05%、61.97%，这种算法对跑了六个种子的基准赋予更大权重。

## 逐种子原始汇总

每格为 **正确数 / 平均动作轮数**，除以该行题数即准确率。未计分列依次为 no-tool、ReAct、MaC 的失败数，均按 0 分计入总题数。limit 是 ReAct 达到工具步上限的次数，单独列出。MaC 本批 fresh 兜底 0 次。一个工具组或一次终答计一轮，以已记录的 react_action 和 selected 事件计数。失败请求本身不加轮，未产生动作记 0。

| 基准 | seed | 题数 | no-tool | ReAct | MaC v3-lanes | 胜/负 | 未计分 | limit |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| HR-Bench | 42 | 100 | 55 / 0.00 | 69 / 4.77 | 64 / 3.16 | 10/15 | 1/4/0 | 8 |
| HR-Bench | 43 | 100 | 52 / 0.00 | 59 / 5.21 | 65 / 2.88 | 18/12 | 0/3/0 | 12 |
| HR-Bench | 44 | 100 | 53 / 0.00 | 64 / 6.01 | 65 / 2.99 | 15/14 | 3/0/0 | 16 |
| HR-Bench | 45 | 100 | 50 / 0.00 | 63 / 5.45 | 67 / 3.24 | 17/13 | 3/2/0 | 12 |
| HR-Bench | 46 | 100 | 50 / 0.00 | 60 / 5.79 | 62 / 3.27 | 13/11 | 1/2/0 | 14 |
| HR-Bench | 47 | 100 | 52 / 0.00 | 65 / 5.54 | 64 / 3.03 | 12/13 | 2/2/0 | 14 |
| MME-RealWorld-Lite | 42 | 100 | 34 / 0.00 | 37 / 3.90 | 43 / 2.77 | 13/7 | 2/2/0 | 6 |
| MME-RealWorld-Lite | 43 | 100 | 31 / 0.00 | 36 / 4.01 | 39 / 2.99 | 16/13 | 3/1/1 | 7 |
| MME-RealWorld-Lite | 44 | 100 | 30 / 0.00 | 40 / 4.36 | 43 / 2.84 | 12/9 | 4/0/0 | 7 |
| MME-RealWorld-Lite | 45 | 100 | 31 / 0.00 | 46 / 3.29 | 39 / 2.78 | 9/16 | 3/0/1 | 3 |
| MME-RealWorld-Lite | 46 | 100 | 31 / 0.00 | 49 / 3.92 | 42 / 2.89 | 11/18 | 1/2/0 | 6 |
| MME-RealWorld-Lite | 47 | 100 | 31 / 0.00 | 38 / 3.82 | 36 / 2.69 | 8/10 | 3/1/0 | 5 |
| VStar | 42 | 96 | 47 / 0.00 | 67 / 5.39 | 62 / 2.90 | 9/14 | 1/0/0 | 10 |
| VStar | 43 | 96 | 46 / 0.00 | 61 / 5.79 | 58 / 2.75 | 14/17 | 0/0/0 | 11 |
| VStar | 44 | 96 | 53 / 0.00 | 62 / 6.27 | 62 / 2.83 | 12/12 | 1/0/0 | 13 |
| VStar | 45 | 96 | 43 / 0.00 | 62 / 5.58 | 59 / 2.92 | 12/15 | 0/0/0 | 10 |
| VStar | 46 | 96 | 47 / 0.00 | 60 / 5.53 | 58 / 2.81 | 14/16 | 1/0/0 | 10 |
| VStar | 47 | 96 | 48 / 0.00 | 63 / 6.17 | 61 / 2.89 | 8/10 | 0/0/0 | 13 |
| ZoomBench | 42 | 100 | 36 / 0.00 | 53 / 3.91 | 50 / 2.61 | 11/14 | 0/0/0 | 4 |
| ZoomBench | 43 | 100 | 37 / 0.00 | 56 / 3.84 | 48 / 2.60 | 16/24 | 0/0/0 | 5 |
| ZoomBench | 44 | 100 | 32 / 0.00 | 52 / 3.51 | 53 / 2.64 | 16/15 | 0/2/0 | 2 |
| ZoomBench | 45 | 100 | 39 / 0.00 | 62 / 3.40 | 46 / 2.57 | 9/25 | 0/1/0 | 2 |
| ZoomBench | 46 | 100 | 37 / 0.00 | 59 / 3.53 | 52 / 2.56 | 11/18 | 0/1/0 | 3 |
| ZoomBench | 47 | 100 | 38 / 0.00 | 53 / 4.03 | 49 / 2.54 | 12/16 | 0/0/0 | 6 |
| CV-Bench | 42 | 100 | 85 / 0.00 | 80 / 3.07 | 83 / 2.75 | 9/6 | 0/1/0 | 0 |
| CV-Bench | 43 | 100 | 84 / 0.00 | 81 / 3.06 | 77 / 2.69 | 6/10 | 0/0/0 | 2 |
| CV-Bench | 44 | 100 | 84 / 0.00 | 82 / 3.37 | 77 / 2.55 | 4/9 | 1/0/0 | 3 |
| BLINK | 42 | 100 | 55 / 0.00 | 55 / 1.67 | 54 / 2.40 | 11/12 | 1/1/0 | 0 |
| BLINK | 43 | 100 | 58 / 0.00 | 56 / 1.78 | 60 / 2.42 | 14/10 | 1/5/0 | 0 |
| BLINK | 44 | 100 | 55 / 0.00 | 54 / 1.58 | 57 / 2.56 | 10/7 | 3/3/0 | 0 |
| MMStar | 42 | 100 | 80 / 0.00 | 68 / 2.07 | 69 / 2.62 | 10/9 | 2/6/0 | 1 |
| MMStar | 43 | 100 | 75 / 0.00 | 72 / 2.25 | 71 / 2.42 | 7/8 | 3/3/1 | 1 |
| MMStar | 44 | 100 | 72 / 0.00 | 72 / 2.23 | 70 / 2.39 | 5/7 | 4/5/0 | 1 |
| 3DSRBench | 42 | 100 | 67 / 0.00 | 57 / 2.49 | 63 / 2.36 | 19/13 | 1/3/0 | 1 |
| 3DSRBench | 43 | 100 | 58 / 0.00 | 67 / 2.39 | 66 / 2.35 | 11/12 | 1/2/0 | 1 |
| 3DSRBench | 44 | 100 | 66 / 0.00 | 62 / 2.73 | 67 / 2.34 | 20/15 | 1/0/0 | 3 |
| SEED-Bench-Image | 42 | 100 | 81 / 0.00 | 79 / 2.07 | 80 / 2.21 | 5/4 | 0/0/0 | 0 |
| SEED-Bench-Image | 43 | 100 | 78 / 0.00 | 80 / 2.04 | 78 / 2.17 | 8/10 | 2/0/0 | 0 |
| SEED-Bench-Image | 44 | 100 | 79 / 0.00 | 79 / 2.13 | 79 / 2.12 | 3/3 | 0/0/0 | 0 |
| MMBench | 42 | 100 | 87 / 0.00 | 84 / 1.50 | 82 / 2.09 | 3/5 | 0/2/0 | 0 |
| MMBench | 43 | 100 | 88 / 0.00 | 84 / 1.53 | 85 / 2.23 | 6/5 | 0/0/0 | 0 |
| MMBench | 44 | 100 | 87 / 0.00 | 85 / 1.50 | 83 / 2.13 | 4/6 | 0/1/0 | 0 |

### 历史对照与协议

- HR-Bench 42 同题另存的基础 `v3-new` 为 63/100、2.89 轮，ReAct 同 seed 独立复跑为 68/100、4.78 轮。主表使用第一次 ReAct，分片按 ID 合并。重复运行不当成新种子。HR 的 `v3-trial-lanes-linear-original-vlm` 对应现行 lanes 决策配置。
- 固定题单跨框架及解码种子复用，保留原选项顺序。HR-Bench 这份作者切分的 100 个正确选项均在 A 位，存在显著位置偏差。历史选定 HR 43–46 时 MaC 领先 3.25 个百分点。MME-Lite 42–44 领先 4.00 点，45–47 落后 5.33 点。分段优势只作探索性观察。追加种子后应一并报告。需要改变选项顺序时，单开同题配对协议。
- VStar 为作者 96 题，HR-Bench 为作者 100 题。MME-Lite 从 960 题、ZoomBench 从 311 题用 Random(42) 固定取 100，按原顺序排列。这里复用 [MuSEAgent 原作者题库](https://huggingface.co/datasets/ShijianW01/MuSEAgent-Eval)，模型、工具服务、样本量和评测口径均可能与论文不同。
- CV-Bench test 四类各 25 题，BLINK val 14 类各 7 或 8 题，保留多图顺序。新增四组使用协议文件所列 TSV，筛除不合法的选项，按 seed 42 打乱、按图像引用去重取前 100。3DSRBench 排除翻转衍生题，MMBench 用英文 dev v1.1，保留 hint，排除循环改选项版本。MMBench 100 题对应 99 个不同图片摘要，来源引用去重无法消掉全部相同像素文件。4 个示例与评测图像摘要分离。以上均为子集逐题准确率。
- MaC 源码快照摘要前十位如下。前后批次若有变化，分别列出 42–44 和 45–47。客户端发布版本合并了调度入口，未改写冻结结果。42 组的题号、题面序列摘要、S 示例摘要和评审配置均已核对。

- HR-Bench　5484a6162a / d2c944fb56
- MME-RealWorld-Lite　e0351788fe / fedc3fe283
- VStar　b0365dda79 / 1b5055c081
- ZoomBench　e0351788fe / fedc3fe283
- CV-Bench　b0365dda79
- BLINK　1b5055c081
- MMStar　51a3d0ff30
- 3DSRBench　51a3d0ff30
- SEED-Bench-Image　51a3d0ff30
- MMBench　51a3d0ff30

## 近期图像理解工作用哪些基准

调研截至 2026-12-14。按视觉工具调用、局部检索与放大、通用图像理解、空间推理检索论文，回查原文实验设置及主表。下面列出与本项目相关的主实验项目，含预印本。覆盖 16 份工作，属于定向调研，未穷尽全部论文。比较的是选测范围，未跨论文合并分数。V* 与 VStar 归为同一系列，HR 的 4K/8K、不同选项轮换协议及 MME 的版本分开记录。

### 最直接相关的视觉工具与细节感知

| 工作与原文 | 图像主实验或指定表格的基准 |
|---|---|
| [DeepEyes，2025-05，表 1–3](https://arxiv.org/html/2505.14362v1) | V*、HR-Bench 4K/8K，另测 RefCOCO 系列、ReasonSeg、POPE 和 MathVista、MathVerse、MathVision、WeMath、DynaMath、LogicVista |
| [Zooming without Zooming，2026-02，主表](https://arxiv.org/html/2602.11858v1) | ZoomBench、HR 4K/8K、VStar、CV-Bench、MME-RealWorld 英/中、CountQA、ColorBench、MMStar、BabyVision |
| [MuSEAgent，2026-03，表 1–2](https://arxiv.org/html/2603.27813v1) | VStar、HR-Bench、MME-RealWorld-Lite、ZoomBench，直接对应本项目原始四套题 |
| [S1-VL，2026-04，图像思考分组](https://arxiv.org/html/2604.21409v1) | HRBench-4K、HRBench-8K、MME-RealWorld-CN、MME-RealWorld-Lite、V* |
| [S-BOED，2026-05，表 1](https://arxiv.org/html/2605.01345v1) | MME-RealWorld-Lite、CV-Bench、V*、HR-Bench 4K/8K |
| [LOCUS，2026-06，表 2–3](https://arxiv.org/html/2606.16586v1) | V*、HR 4K/8K、CV-Bench、MME-RealWorld、POPE、HallusionBench、MMStar、RealWorldQA、OCRBench、AI2D、BabyVision，另测 MathVision、MathVerse、WeMath、LogicVista |
| [LOCI，2026-08，主要对比](https://arxiv.org/html/2608.30959v1) | V*、HR-Bench、VisualProbe-Hard |
| [Visual Parallel Search，2026-09，表 1–2](https://arxiv.org/html/2609.37002v1) | VStar、ZoomBench、HR-Bench 4K/8K。HR 的 CircularEval 要求轮换选项后全部正确 |
| [Zooming without Zooming v2，2026-10，表 1](https://arxiv.org/html/2610.37037v1) | 细节组为 VStar、HR 4K/8K、MME 英/中、ZoomBench、Chartography、PerceptionBench。空间组为 TreeBench、O3-Bench、CountQA、MIMIC、MMSI-Bench、SPAR-Bench。其余为 MMLongBench、MileBench、MemLens、ERQA、ViewSpatial-Bench、MindCube-Tiny、AgentVista、ScreenSpot-Pro、UI-Vision、MMStar、BabyVision |
| [Why Looking Again Works，2026-12，第 4–5 节](https://arxiv.org/html/2612.08138v1) | V* 属性题、ZoomBench、TreeBench，对照返回原图、目标裁图和干扰裁图 |

上表十项工作按基准系列各计一次，VStar 10/10、HR 9/10、MME-RealWorld 各版本合计 6/10、ZoomBench 5/10、CV-Bench 3/10。该频数只描述这组定向选择的论文。

### 通用、空间与效率对照

| 工作与原文 | 主实验中的相关基准 | 可比范围 |
|---|---|---|
| [Qwen2.5-VL，2025-02，通用感知](https://arxiv.org/html/2502.13923v1) | MMBench 系列、MMStar、MME、MuirBench、BLINK、CRPE、HallusionBench | 包含多图与幻觉测试 |
| [InternVL3，2025-04，表 5](https://arxiv.org/html/2504.10479v1) | MME、MMBench 英/中及英文 v1.1、MM-Vet、MM-Vet v2、MMStar、HallusionBench | 题目输出和评测器各异 |
| [Qwen3-VL，2025-11，通用及文档理解](https://arxiv.org/html/2511.21631v1) | MMBench v1.1、RealWorldQA、MMStar、CC-OCR、OmniDocBench、OCRBench、OCRBench v2 | 开放 OCR 需文本匹配指标 |
| [Chain-of-Thought Degrades Visual Spatial Reasoning，ACL 2026，空间结果表](https://aclanthology.org/2026.acl-short.71.pdf) | 3DSRBench、BLINK、CV-Bench、MindCube、MMSI-Bench、MMVP 等 | 单图与多视角应分组 |
| [Structured 3D Scene Representations，2026-11，表 1](https://arxiv.org/html/2611.38360v1) | MMSI-Bench、SPBench-MV、MindCube-Tiny，另含视频 VSI-Bench、VSI-Bench-Debiased | 仅将多视角组列作图像候选 |
| [FOVEA，2026-08，解码效率表](https://arxiv.org/html/2608.22883v1) | MMT、TextVQA、MME、ChartQA、MathVista、OCRBench、ScienceQA、SEED、MMSpec | 测推理解码效率，不能据此推断工具问答收益 |

### 后续选测时要区分的变量

| 目标 | 可选基准 | 协议约束 |
|---|---|---|
| 检查定位、复查与裁图增益 | VStar、HR-Bench、ZoomBench、MME-Lite，另查 VisualProbe-Hard | 优先保留可定位的困难样本，同时报告工具不必要的题目。注明子集、分辨率、选项顺序和原生评分口径 |
| 判断错误能否跨场景缓解 | 未用于改规则的 TreeBench、CountQA、ColorBench、BabyVision、RealWorldQA、AI2D | 先核对题型、授权、图像数、是否有公开标签及独立示例。开放计数或文本需另做答案器验证 |
| 空间与通用迁移 | 3DSRBench、CV-Bench、BLINK、MMStar、MMBench、SEED-Bench-Image，多视角另查 MMSI-Bench | 保留无工具强的对照，区分真实三维关系、图面关系和多图对应。不可把单次原序准确率当作轮换一致性 |
| 分离能力边界 | OCRBench、ChartQA、RefCOCO 系列、ScreenSpot-Pro | 分别需要文本、数值、区域或点击坐标评分，现有字母提交接口无法直接覆盖 |

当前 10 套题均已用于观察。后续方法开发和最终验证应分开，预先固定题单、共同解码种子及扩种规则。相同题目跨种子配对，按题或图像聚类报告区间，同时列全种子和跨基准宏平均。保留 ReAct 及 no-tool，报告动作轮数、实际请求数、token 与耗时，避免仅凭轮数判断推理成本。
