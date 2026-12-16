# SpatialClaw · Fresh no-tool

[仓库首页](https://github.com/XIEYEXIN/Memory-as-Controller) · [模型](protocol/model.json) · [VSI 配置](protocol/dataset.json) · [CVBench 配置](protocol/cv.json) · [完整提示词](#完整提示词)

## 流程

问题和选项 → 每个视频最多 32 张按时间排列的关键帧 → 独立视觉问答 → 提取最终答案。使用 Qwen3.5-9B Instruct，T=0.1，关闭 thinking。没有开头规划、工具、评审或历史。一次请求，动作轮数为 0。ReAct 和 MaC 的兜底复用这个入口的图文内容和解码种子。

## 配对评测

本分支默认运行 **Fresh no-tool**。与 [四种方法的共同入口](https://github.com/XIEYEXIN/Memory-as-Controller/tree/spatial/v3-fixed) 使用同一套基线逻辑。见 [安装说明](docs/installation.md) 与 [运行说明](docs/running.md)。在 data/ 下准备对应的 OSI-Bench 或 Omni3D-Bench 数据和本地模型服务。

```bash
python protocol/prepare.py osibench --out work_dir/configs
python protocol/prepare.py omni3d --out work_dir/configs
python -m spatial_agent.entrypoints.run --model protocol/model.json --dataset work_dir/configs/osibench-notool-42.json --work_dir work_dir/osibench-notool-42 --resume
```

每个基准固定 100 题，解码种子 42、43、44。换方法、题单或种子时使用新的结果目录。只在同一配置下断点续跑。

## 完整提示词

使用合成帧和题目占位展示模型请求。用 `python protocol/render_prompts.py` 重新导出。

<details>
<summary>01 · Fresh no-tool</summary>

图像占位按输入顺序排列。多视频时每张图附视频来源与帧号。

````text
[system]
You are an expert visual spatial reasoning assistant.

You will be given one or more images (video frames) and a question about spatial relationships, motion, geometry, or scene understanding.

**Instructions:**
1. Carefully examine ALL provided images.
2. Reason step-by-step about the spatial relationships, motion, distances, orientations, or other relevant aspects.
3. After your reasoning, place your final answer inside \boxed{}.
   - Multiple choice: \boxed{B}
   - Numerical: \boxed{3.5}
   - Word or phrase: \boxed{left of the table}

Important:
- Consider temporal ordering of frames (earlier frames come first).
- Pay attention to camera motion, object motion, and spatial layout.
- If frames show a video sequence, reason about how objects and the scene change over time.
- Base your answer ONLY on what you can observe in the images.

[user]
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<image>
<question>

<benchmark answer instruction>
A. <option A>
B. <option B>

Think step-by-step, then place your final answer inside \boxed{}.
````

</details>
