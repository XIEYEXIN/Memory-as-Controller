# Memory-as-Controller

研究视觉问答 Agent 如何利用已有证据，选择下一次工具调用或提交答案。SpatialClaw 面向视频和空间推理，MuSEAgent 面向图像问答。各实验分支的根 README 展示流程、模型输入输出、英文提示词和运行方法。

## 选择实验分支

| 分支 | 默认方法 | 主要用途 |
| --- | --- | --- |
| [spatial/fresh-notool](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/fresh-notool) | Fresh no-tool | 只看原题和初始采样帧，独立作答 |
| [spatial/react](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/react) | 改良版 ReAct | 开头规划，每轮执行一个结构化动作 |
| [spatial/v3-lanes](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/v3-lanes) | MaC v3-lanes | 按证据缺口逐次补采，逐候选评审 |
| [spatial/v3-fixed](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/v3-fixed) | MaC v3-fixed | 按工具类别补采，可在同一份代码跑齐四种方法 |
| [image/museagent](https://github.com/XIEYEXIN/Memory-as-Controller/tree/image/museagent) | MuSEAgent | 图像基线、v3-lanes、四种消融和 Belief-Gated MaC |

`main` 只提供导航。直接检出目标分支即可获取源码与文档。模型、数据集和完整实验轨迹保存在仓库外。

```bash
git clone --single-branch --branch spatial/v3-fixed https://github.com/XIEYEXIN/Memory-as-Controller.git
cd Memory-as-Controller
```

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
