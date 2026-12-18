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

## 多卡部署与断点续测（SpatialClaw，OSI-Bench）

以下是服务器本地调度的实现说明。调度器、环境、权重和结果留在数据盘。新机器需要按下列步骤设置，本仓库不会自动创建 tmux 队列。

1. 在同一数据盘分别建立四个 worktree，使用 spatial/fresh-notool、spatial/react、spatial/v3-lanes、spatial/v3-fixed。记录确切提交与输入哈希。由 v3-fixed 的 `python protocol/prepare.py osibench --out work_dir/configs` 生成配置。检查固定题单 SHA256 为 `e519f4bb34625fc44b350f5c010d446170e44df27024be4c97b91b1f34f29253`，核对控制器、variant、decode_seed、mac_seed 和题序。按 42、43、44 排，每个种子依次 no-tool、ReAct、lanes、fixed。
2. 隔离 Agent/Jupyter、vLLM 0.18.1 和视觉工具环境。四卡时一张常驻 SAM3.1 与 DA3，三张各跑一个 Qwen3.5-9B 服务，每服务单题并发。各组独立本地模型端口、工具代理端口、注册目录、工作目录和结果锁。代理只转发到经身份和 GPU 校验的本机工具后端，保留请求、错误和返回，不做重试。每组 SPATIAL_PAIRED_TOOL_URL 指向自己的代理，工具 VLM 指向自己的模型。定期检查共享后端显存与排队延迟。
3. 每张空卡用 nvidia-smi 连续检查两次，间隔约 12 秒，要求无计算进程、显存占用低于 100 MiB、利用率为零。检查用户总额度，启动前再次核验。模型参数示例如下，先按本机显存验证，保留单请求和原有输出预算。

```bash
CUDA_VISIBLE_DEVICES="$GPU" "$VLLM_PYTHON" -m vllm.entrypoints.openai.api_server \
  --host 127.0.0.1 --port "$PORT" --model "$MODEL_DIR" --served-model-name Qwen3.5-9B \
  --dtype bfloat16 --attention-backend FLASH_ATTN --mm-encoder-attn-backend FLASH_ATTN \
  --enable-prefix-caching --max-model-len 65536 --max-num-seqs 1 \
  --max-num-batched-tokens 4224 --long-prefill-token-threshold 2112 \
  --no-async-scheduling --gpu-memory-utilization 0.64 --enforce-eager \
  --mm-processor-cache-gb 0 --limit-mm-per-prompt '{"image":64,"video":0}' \
  --default-chat-template-kwargs '{"enable_thinking":false}'
```

4. 运行仓库测试和 SPATIAL_TEST_KERNEL=1 的真实内核测试。每组先实测 SAM3、DA3、带图双候选基础分和结构化 N/G/S。核对公共前缀、规范动作后缀边界、真实 token ID 与逐 token logprob。图像占位符的显示解码异常只能在显示层处理。可选的本地 /tokenize 预处理缓存须在同一引擎对比开关前后的 token、概率及延时，任何偏差就停用。禁止缓存生成答案或跳过重复动作。
5. 用 tmux 持久化调度，逐题检查两端健康。故障时暂停分配，重建自己的服务并复检。原工作目录、原冻结配置用 `--concurrency 1 --resume` 续跑，核验已提交及终态失败 ID 不重复，后者计零。新题自动接续，最后释放自己的进程。轨迹不存 base64 和公共前缀全量概率。

已有 server128 实例先查看数据盘下 spatialclaw/osi/README.md、osi/overview.csv 和 `tmux -L osi ls`。在同机接手时不要启动第二套调度器。共享工具、分词缓存和进程接管属于本地部署层，不修改控制器逻辑。
