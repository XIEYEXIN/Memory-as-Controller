# SpatialClaw · ReAct

[仓库首页](https://github.com/XIEYEXIN/Memory-as-Controller) · [模型](protocol/model.json) · [VSI 配置](protocol/dataset.json) · [CVBench 配置](protocol/cv.json) · [完整提示词](#完整提示词)

## 流程

问题与选项 → 初始关键帧和帧映射 → 只看文字和元数据的开头规划 → 主 Agent 读取计划、图片、工具说明与实际历史 → 提交一个 JSON 动作 → 工具反馈或结束。

- Qwen3.5-9B Instruct，关闭 thinking。规划温度 1，主 Agent 温度 0.1，最多 30 个动作轮次。每次回复包含 Purpose、Reasoning、Next Goal、Tool Call。
- ReturnAnswer 对选择题接受单个有效选项字母，对开放题接受数字或非空文本。工具结果由 Jupyter 保留，主 Agent 收到执行状态、具体返回和已展示的图片。格式错误、截断和可恢复的工具错误计一轮并反馈。
- 达到上限或流程无法继续时调用一次独立的 Fresh no-tool。只传原题、选项与初始采样帧。兜底失败记录为未提交。

## 配对评测

本分支默认运行 **ReAct**。与 [四种方法的共同入口](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/v3-fixed) 使用同一套基线逻辑。见 [安装说明](docs/installation.md) 与 [运行说明](docs/running.md)。在 data/ 下准备对应的 OSI-Bench 或 Omni3D-Bench 数据和本地模型服务。 ReAct 还需要感知工具服务。

```bash
python protocol/prepare.py osibench --out work_dir/configs
python protocol/prepare.py omni3d --out work_dir/configs
python -m spatial_agent.entrypoints.run --model protocol/model.json --dataset work_dir/configs/osibench-react-42.json --work_dir work_dir/osibench-react-42 --resume
```

每个基准固定 100 题，解码种子 42、43、44。换方法、题单或种子时使用新的结果目录。只在同一配置下断点续跑。

## 完整提示词

使用合成帧和题目占位展示模型请求。用 `python protocol/render_prompts.py` 重新导出。
