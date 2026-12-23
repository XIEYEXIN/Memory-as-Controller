# Memory-as-Controller

研究视觉问答 Agent 如何利用已有证据，选择下一次工具调用或提交答案。VideoXAgent 面向长视频和多步视觉推理，SpatialClaw 面向视频和空间推理，MuSEAgent 面向图像问答。各实验分支的根 README 展示流程、模型输入输出、英文提示词和运行方法。

## 选择实验分支

| 分支 | 默认方法 | 主要用途 |
| --- | --- | --- |
| [video/videoxagent](https://github.com/XIEYEXIN/Memory-as-Controller/tree/video/videoxagent) | VideoXAgent 四方法对照 | 纯视觉选择题，比较 No-tool、ReAct 和两种 MaC |
| [spatial/fresh-notool](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/fresh-notool) | Fresh no-tool | 只看原题和初始采样帧，独立作答 |
| [spatial/react](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/react) | 改良版 ReAct | 开头规划，每轮执行一个结构化动作 |
| [spatial/v3-lanes](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/v3-lanes) | MaC v3-lanes | 按证据缺口逐次补采，逐候选评审 |
| [spatial/v3-fixed](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/v3-fixed) | MaC v3-fixed | 按工具类别补采，可在同一份代码跑齐四种方法 |
| [image/museagent](https://github.com/XIEYEXIN/Memory-as-Controller/tree/image/museagent) | MuSEAgent | 图像基线、v3-lanes、四种消融和 Belief-Gated MaC |

`main` 提供分支导航和实验汇总。直接检出目标分支即可获取源码与文档。模型、数据集和完整实验轨迹保存在仓库外。

```bash
git clone --single-branch --branch spatial/v3-fixed https://github.com/XIEYEXIN/Memory-as-Controller.git
cd Memory-as-Controller
```

## 视频评测结果（2026-12-23）

### VideoXAgent

Qwen3.5-9B Instruct，关闭思考模式、音频和外部字幕。每个基准固定 100 道选择题，各方法和种子使用相同的视频、题目和选项顺序。共完成 2,000 题次。

MaC v3-fixed 在 Video-MME Long 上比 ReAct 多答对 9 题次，在 PerceptionComp 上多答对 17 题次。在 PerceptionComp 上，v3-fixed 仅比 No-tool 多答对 2 题次。

| 方法 | Video-MME Long 准确率 | 相对 ReAct | PerceptionComp 准确率 | 相对 ReAct |
| --- | ---: | ---: | ---: | ---: |
| No-tool | 43.00%（129/300） | −12.67 个百分点 | 31.50%（63/200） | +7.50 个百分点 |
| ReAct | 55.67%（167/300） | 基线 | 24.00%（48/200） | 基线 |
| MaC v3-lanes | 57.00%（171/300） | +1.33 个百分点 | 30.00%（60/200） | +6.00 个百分点 |
| **MaC v3-fixed** | **58.67%（176/300）** | **+3.00 个百分点** | **32.50%（65/200）** | **+8.50 个百分点** |

各解码种子重复测量同一批题目。未返回可解析选项的题目按错计入分母。平均耗时包含工具调用。

#### Video-MME Long

| 方法 | Seed 42 | Seed 43 | Seed 44 | 无有效答案 | 长度兜底 | 分钟/题 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| No-tool | 43% | 46% | 40% | 64 | 0 | 0.37 |
| ReAct | 54% | 60% | 53% | 0 | 0 | 5.60 |
| MaC v3-lanes | 60% | 54% | 57% | 4 | 0 | 10.33 |
| MaC v3-fixed | 59% | 60% | 57% | 1 | 4 | 15.46 |

按题号和种子配对，v3-fixed 答对而 ReAct 答错的有 41 题次，反过来有 32 题次。

#### PerceptionComp

| 方法 | Seed 42 | Seed 43 | 无有效答案 | 长度兜底 | 分钟/题 |
| --- | ---: | ---: | ---: | ---: | ---: |
| No-tool | 33% | 30% | 44 | 0 | 0.69 |
| ReAct | 23% | 25% | 1 | 1 | 6.34 |
| MaC v3-lanes | 33% | 27% | 2 | 1 | 17.40 |
| MaC v3-fixed | 33% | 32% | 0 | 1 | 18.06 |

按题号和种子配对，v3-fixed 答对而 ReAct 答错的有 40 题次，反过来有 23 题次。

<details>
<summary>题单、输入与代码版本</summary>

- 两套评测都用 `sorted(random.Random(42).sample(range(N), 100))` 从各自的标注序列取题。表中成绩仅适用于这两个固定子集。
- Video-MME Long 从 900 道长视频题中选取 100 题，覆盖 93 个视频。前 496 题次使用 `0916a5a`，其余 704 题次使用 `00b62fa`。切换时保留已完成结果。新版在上下文压缩仍无法继续或必要摘要达到长度上限时，允许一次独立 No-tool 兜底。
- PerceptionComp 从 1,114 道五选一题中选取 100 题，覆盖 75 个视频。仅运行种子 42、43。使用 `00b62fa` 和本地基准注册、AV1 解码适配。
- No-tool 按时间顺序读取最多 64 帧。ReAct 和两种 MaC 的主控只接收文字，通过同一套 14 个工具获取视觉证据。

</details>

### SpatialClaw · OSI-Bench（暂停）

已记录 671/1,200 题次。表中为平均得分，括号内为已记录题次，每组计划 100 题。选择题和数值题按原评估器计分，终态失败按零分计入分母。各组目前覆盖的题目不同，暂不合并排名。

| 方法 | Seed 42 | Seed 43 | Seed 44 |
| --- | ---: | ---: | ---: |
| Fresh no-tool | 0.2920（100） | 0.2990（100） | 0.3818（11） |
| ReAct | 0.2710（100） | 0.3290（100） | 未启动 |
| MaC v3-lanes | 0.2563（96） | 0.3395（38） | 未启动 |
| MaC v3-fixed | 0.2840（100） | 0.3308（26） | 未启动 |

四种方法均使用 `spatial/v3-fixed` 的 `286efbd` 和同一份固定题单。已记录的题次中有 16 次终态失败。

## SpatialClaw 配对实验

沿用 [SpatialClaw](https://github.com/NVlabs/SpatialClaw) 的 StructuredToolCall 接口。初始规划器接收问题、选项、工具说明与帧元数据。主 Agent 接收题目、选项、图片、帧号和来源、初始计划、执行历史与真实反馈。每次回复包含 Purpose、Reasoning、Next Goal 和一个 JSON 动作。

ReAct 直接执行该动作。两种 MaC 在同一轮收集最多四个不同候选，按基础分和评估器分数选出一个。最近两次已执行工具的反馈后可临时附上相应评价和建议。

- N 评估工具增益，S 评估终答证据充分性。两者共用初始关键帧、成功工具反馈与返回图片、剩余轮次。S 不附问答示例。
- G 检查可执行性和历史完全重复。它可见初始帧、调用参数、变量类型及执行诊断，工具返回的图片和数值不进入 G。
- 默认 30 个动作轮次。耗尽预算或流程无法继续时只进行一次独立 Fresh no-tool 回答。同题同种子复用直接 no-tool 的视觉输入与解码方式。

使用 [配对配置生成器](https://github.com/XIEYEXIN/Memory-as-Controller/blob/spatial/v3-fixed/protocol/prepare.py) 可生成 OSI-Bench、Omni3D-Bench 的四方法配置。每个基准固定 100 题，解码种子为 42、43、44。按方法、基准和种子隔离结果目录。

## MuSEAgent 图像实验

[ReAct](https://github.com/XIEYEXIN/Memory-as-Controller/blob/image/museagent/docs/react/README.md) 和 [v3-lanes](https://github.com/XIEYEXIN/Memory-as-Controller/blob/image/museagent/docs/v3-lanes/README.md) 共用图像工具说明、题图与选项、图像编号、执行历史和反馈。ReAct 每轮提交一个 JSON 动作。MaC 主方法为 v3-lanes。每轮可生成多个候选，每个候选只能包含一次原生工具调用或单独一行终答，最终只执行一个动作。恢复时同样限一个动作。

v3-lanes 和 v3-fixed 的 N、G、S 都接收与主 Agent 相同的初始题图。N、S 另接收全部成功工具的文字和返回图片。G 另接收工具契约、可用图片编号、执行记录和诊断，不接收工具返回的观察。N 接收剩余轮次。S 额外接收同一基准中排除评测题目与图片的四组问答示例。

[消融设置](https://github.com/XIEYEXIN/Memory-as-Controller/blob/image/museagent/docs/ablations/README.md) · [Belief-Gated MaC](https://github.com/XIEYEXIN/Memory-as-Controller/blob/image/museagent/docs/belief-gated/README.md) · [历史结果与基准](https://github.com/XIEYEXIN/Memory-as-Controller/blob/image/museagent/docs/evaluation/README.md) · [劣势轨迹审查](https://github.com/XIEYEXIN/Memory-as-Controller/blob/image/museagent/docs/diagnosis/README.md)
