# Memory-as-Controller

研究多工具视觉问答中，每一轮该取什么证据、何时可以提交答案。各分支包含可执行源码、该版配置和逐阶段英文提示词。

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

**图像理解**　[MuSEAgent · ReAct 与 MaC v3/v4](https://github.com/XIEYEXIN/Memory-as-Controller/tree/image/museagent)。

**本地评测**　成绩和轨迹保存在运行主机。按模型、benchmark、解码种子、方法索引。
