# SpatialClaw · MaC v3-fixed

[仓库首页](https://github.com/XIEYEXIN/Memory-as-Controller) · [模型](protocol/model.json) · [VSI 配置](protocol/dataset.json) · [CVBench 配置](protocol/cv.json) · [完整提示词](#完整提示词)

基于修复版 StructuredToolCall ReAct。沿用一次开头规划、关键帧映射、原生工具及 Python 表达式、Jupyter、实际返回值和错误反馈。默认 30 个动作轮次。模型各角色均使用 Instruct，关闭 thinking。

## 每轮决策

题目和选项、初始帧、开头计划、已执行动作及反馈 → 低温首项 → 按固定方向补采 → 校验去重 → 动作基础分 → 逐候选评估 → 选一个动作 → 工具反馈或结束。

- 设 `mac_variant=v3-fixed`。首项 T=0，自由提出工具或答案。后续 T=1，依次限定定位与分割、视图检查、自由动作、重建与测量、视觉阅读与比较。只有自由动作和首项可直接提答案。若已有候选覆盖受限方向，则跳过该位置，保留后续种子编号。越界动作直接拒绝，允许 NO_ALTERNATIVE。最多 6 个位置，收齐 4 个不同动作即停。恢复 R 不限方向。
- 同一图文前缀下对规范 JSON 的真实 token 求平均 logprob，得到 z。工具 F 取 N、G 可用分的均值，终答 F 取 S。选择 z + 2F 最大项，同分保留先入池者。单候选跳过基础分，仍评审。每轴独立请求一次，失败留 null，全缺时仅用基础分。
- ReAct、MaC 候选及恢复动作共用四段式响应规范和校验器。每次请求在历史末尾附上格式，历史里不堆积模板。选择题只接受题目列出的单个选项字母，开放题接受数值和非空文本。
- N、G、S 按原始顺序读取主 Agent 的初始关键帧与来源标签。G 看历史调用、系统诊断、变量类型和工具契约，不收工具返回图片或数值。N、S 共用成功调用、实际反馈、返回附件和剩余轮次。工具附件编号接在初始帧之后。N 判断下一步取证收益，S 判断当前终答的证据充分性。所有基准均不提供问答示例。各请求 T=0.1，评分、评价和建议共三个字段。仅最近两次已执行工具有机会在反馈后临时附短评。
- 空池、所有候选的适用轴均为 −1 或全终答均为 −1 时，带本轮记录 T=0.5 重提一次。合法 R 直接执行或提交，不重评。无法解析的 R 消耗一轮并反馈。已选工具可重复执行。参数错误或工具显存不足消耗当前轮，错误原因传回下一轮，不自动重试。达到上限或无法继续执行时，ReAct 和 MaC 均使用独立 no-tool 的题目、帧和解码种子兜底一次。兜底失败登记未提交，断点恢复跳过该题。
- 正式比较时按相同题单和解码种子配对。

## 配对评测

本分支的默认配置运行 **MaC v3-fixed**。本分支包含共用的 ReAct、独立 no-tool、v3-lanes 和 v3-fixed。使用 `protocol/model.json` 中的 Qwen3.5-9B Instruct 设置，按需修改本地服务地址。将名为 `Omni3D-Bench` 和 `OSI-Bench` 的数据目录放在工作目录的 `data/` 下。先配置依赖和工具服务，见 [安装说明](docs/installation.md) 与 [运行说明](docs/running.md)。

```bash
python protocol/prepare.py omni3d --out work_dir/configs
python protocol/prepare.py osibench --out work_dir/configs
python -m spatial_agent.entrypoints.run --model protocol/model.json --dataset work_dir/configs/osibench-v3-fixed-42.json --work_dir work_dir/osibench-v3-fixed-42 --resume
```

每种方法使用相同的 100 题。OSI 复用已冻结的 ID，Omni3D 对排序后 ID 用独立的抽题种子 42 取样。解码种子分别为 42、43、44。每个配置使用独立结果目录。记录题单时只保留 ID 和输入哈希。用 `python protocol/render_prompts.py` 重新导出下列请求。

## 完整提示词

下列内容按请求顺序展开。使用 VSI 配置和合成的 96 个采样帧示例，展示 32 帧。图像、题目、计划、动态评价使用占位符。已选动作及其反馈为格式示例。补采的每一项均包含完整前缀。G 最后列出按工具变化的接口说明。
