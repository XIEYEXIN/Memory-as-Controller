# HR-Bench · Qwen3.5-9B · 六种子部署

本轮使用 100 道固定 evaluation 题，每题按解码种子 42、43、44、45、46、47 各测一次。每个种子依次运行 8 组，共 4,800 题次。结果保留在本机。

## 1. 资源与隔离

先用 `hostname`、`lsblk -f`、`df -hT`、`df -ih`、`free -h`、`nvidia-smi` 和进程列表核实可写大盘、inode、可用内存、GPU 显存、占用者和调度限制。只用可分配的空卡。把源码、环境、数据、权重、HF 和编译缓存、临时目录、日志及结果放在大盘。使用专用工作树、独立端口和输出目录。长路径可能超过 Unix socket 限制，仓库下的 `deployment/models.sock` 路径应短于 108 字节。

按实际余量安排模型服务和工具服务。保守起点为一张卡一个 Qwen 服务，每服务同时一题，另一张卡放 SAM3.1 与共享工具服务，实测显存足够再合卡。并行时只分配不同的种子或模式，任何时刻每个输出目录只有一个写入者。工具服务串行受理，先检查吞吐、显存和超时。不要让等待工具的任务耗尽 RPC 时限。

## 2. 依赖与模型

先核对已安装环境。以下为参考机各环境读取到的版本，具体 CUDA wheel 需匹配驱动。不要用一个环境混装全部依赖。上游 pyproject 的旧版本约束与下面的组合有差异。

- vLLM 服务使用 Python 3.11、vLLM 0.18.1、torch 2.10.0、torchvision 0.25.0、Transformers 4.57.6。模型为 Qwen/Qwen3.5-9B Instruct。检查 tokenizer、chat_template.jinja、preprocessor_config.json 和所有分片。
- MuSE 评测端和共享工具端使用 Python 3.11、torch 2.10.0、Transformers 5.14.1、qwen-vl-utils 0.0.14、open-clip-torch 3.3.0、jsonschema 4.26.0。还需 API、图像处理、数据和 SpatialClaw 客户端依赖。核对实际导入路径，原环境含绝对路径的 .pth，直接复制 venv 不能保证可用。
- SAM3.1 使用独立的 SpatialClaw 工具端。参考机使用 Python 3.11、torch 2.8.0、torchvision 0.23.0、Transformers 4.57.1。该分支不含 SpatialClaw 的服务端源码。需要兼容的 `spatial_agent` 和 `tools/third_party/sam3`，权重 `weights/sam3.1_multiplex.pt` 和分词资源须可读。新机重建软链接。请勿复制旧服务注册文件、套接字、令牌或其他账号的环境。

将环境变量放在仓库外的私有环境文件中。以下变量均替换为本机实际绝对路径，先创建目标目录。模型权重版本和校验值见 [HR 协议](../../protocol/hr100-seed42.json)。MuSE/SpatialClaw 的 PYTHONPATH 仅在对应进程设置，避免干扰 vLLM。

```bash
export MUSE_PYTHON=/path/to/muse/bin/python
export VLLM_PYTHON=/path/to/vllm/bin/python
export MODEL_PATH=/path/to/Qwen3.5-9B
export MUSE_DATA=/path/to/museagent
export MUSE_OUT=/path/to/results/hr-1mp-png
export TMPDIR=/path/to/scratch
export PREVIEW_DIR=/path/to/preview
export CLIP_PRETRAINED=/path/to/DFN5B-CLIP-ViT-H-14-378/open_clip_pytorch_model.bin
export DEPTH_ANYTHING_PATH=/path/to/Depth-Anything-V2-Large-hf
export PADDLE_OCR_VL_MODEL_PATH=/path/to/PaddleOCR-VL-1.5
export MUSE_ALLOWED_ROOTS="$MUSE_DATA/images:$TMPDIR"
export MUSE_SHARED_GPU=1 MUSE_LOCALIZER=spatial-sam3.1
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
unset CLIENT_PARSER
mkdir -p "$MUSE_DATA" "$MUSE_OUT" "$TMPDIR" "$PREVIEW_DIR"
"$MUSE_PYTHON" -m image_mac.data "$MUSE_DATA" --bench HR_Bench --images
"$MUSE_PYTHON" -m unittest discover -s tests
"$MUSE_PYTHON" -m scripts.preview_react "$MODEL_PATH/chat_template.jinja" "$PREVIEW_DIR"
```

数据目录应含 file-metadata.json、evaluation 和 exploration 两个 dataset.jsonl、100 张 evaluation 图片。题单固定，六次均使用同一份 ID 清单。种子改变正温度采样，T=0 贪心保持不变。

## 3. 启动与验收

分别在持久会话中启动各服务。参考机使用配套 SpatialClaw 的 `scripts/serve_tools.sh`，它调用 `python -m spatial_agent.entrypoints.launch_gpu_server --num_gpus 1 --reconstruct_backend da3 --host 127.0.0.1 --http_port <空闲端口>`。只需其中的 SAM3.1 定位能力。若启动器同时初始化重建模型，使用独立实例只注册 SAM3 或补齐对应依赖。确保评测端和服务端读取同一份本机注册表，日志确认加载 3.1 multiplex，实际执行一次定位。不要改用 HF SAM3、模型猜测或空结果代替服务。

从仓库根目录启动共享工具服务与 vLLM。各命令的 GPU 号、端口和显存比例按本机实测填写。共享工具端的进程必须恰好可见一张卡，默认进程显存上限为该卡的 30%。运行环境对 OCR、深度和三类相似度启用同一套 GPU 服务。

```bash
CUDA_VISIBLE_DEVICES="$TOOL_GPU" "$MUSE_PYTHON" -u -m deployment.server
```

```bash
CUDA_VISIBLE_DEVICES="$MODEL_GPU" PORT="$PORT" bash scripts/serve_image_model.sh \
  --chat-template "$PREVIEW_DIR/react.jinja" --no-async-scheduling \
  --max-num-seqs 1 --max-num-batched-tokens 4224 \
  --long-prefill-token-threshold 2112 --gpu-memory-utilization 0.60
```

检查 vLLM 日志中语言和视觉侧的 FlashAttention，确认 prefix caching、上下文 65536、enable_thinking=false、Qwen 原生工具解析和末尾输出格式模板。检查模型名、共享 GPU 工具的 health，以及含工具返回图的一次完整多轮请求。使用独立临时目录验证真实模型和工具，不把冒烟题写入正式结果。尤其检查 BG-MaC 的选项概率、工具基础分、评审 JSON 和带图片的输入长度。

所有入口使用同一视觉协议。客户端按 32 像素网格对齐，单图最小 4,096、最大 1,048,576 像素，PNG 无损传输。图片最大约 1,024 个视觉 token。工具本身继续读取原始文件和派生文件。每个请求只传对应角色允许看到的图片。检查协议的 vision 字段以及轨迹的 image_input 事件。不得混用旧 100,352 像素结果。

## 4. 顺序与断点

在评测端导出 MODEL_URL。每个种子内依次为 No-tool、ReAct、v3-lanes、固定方向、程序 G、联合 N、终答复核、BG-MaC。下例串行运行全部。多个独立模型服务可按种子分配工作，先按序派发 42 至 47。每个种子内保持上述顺序。每个评测进程均须连接本机同一套工具后端。

```bash
set -euo pipefail
export MODEL_URL="http://127.0.0.1:$PORT/v1"
for seed in 42 43 44 45 46 47; do
    bash scripts/run_hr100.sh "$seed"
done
"$MUSE_PYTHON" -m image_mac.report "$MUSE_OUT"
```

只运行或恢复某组可用 `bash scripts/run_hr100.sh 42 v3-stop`。脚本校验数据和图片，启动 11 个离线工具的评测配置。BG-MaC 为独立框架。所有结果按模型、基准、解码种子、模式分目录。保持代码、模型、工具服务设备与协议一致，已提交的 sample 和 unscored 记录会跳过。协议不一致时排查并新开目录，禁止改写旧协议强行合并。

每组检查 100 个不同 ID 与固定清单完全一致。报告每种子准确率、平均动作轮数、fresh 次数与得分、失败数。错误结束计零分，保留分母。给出六种子均值、样本标准差和逐题配对变化。保存精简轨迹，勿持久化 base64。作业中断时从断点恢复。结束后释放自己启动的模型和工具服务。
