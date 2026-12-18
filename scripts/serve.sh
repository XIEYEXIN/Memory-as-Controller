#!/usr/bin/env bash
# Standalone foreground service. It does not replace any other vLLM worker.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${GPU:?Select one free GPU with GPU=index bash scripts/serve.sh}"
[[ "$GPU" =~ ^[0-9]+$ ]] || { echo "GPU must be a single numeric index" >&2; exit 2; }
MODEL_DIR="${MODEL_DIR:-/data/xyx/models/Qwen3.5-9B}"
VLLM_PYTHON="${VLLM_PYTHON:-/data/xyx/spatialclaw/envs/vllm/bin/python}"
PORT="${PORT:-19860}"
export CUDA_VISIBLE_DEVICES="$GPU" VLLM_NO_USAGE_STATS=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export XDG_CACHE_HOME="$PWD/.cache" TMPDIR="$PWD/.cache/tmp"
mkdir -p "$TMPDIR"
"$VLLM_PYTHON" - "$GPU" "$MODEL_DIR" "$PORT" <<'PY'
import importlib.metadata as md
import os, pathlib, socket, subprocess, sys
index,model,port=sys.argv[1:]
if md.version("vllm") != "0.18.1" or not (pathlib.Path(model)/"chat_template.jinja").is_file():
    raise SystemExit("Expected the Qwen3.5-9B checkpoint and vLLM 0.18.1")
def query(kind, keys):
    return [tuple(w.strip() for w in s.split(",")) for s in subprocess.check_output(
        ["nvidia-smi",f"--query-{kind}={keys}","--format=csv,noheader,nounits"],text=True).splitlines()]
matches = [(uid,free) for i,uid,free in query("gpu","index,uuid,memory.free") if i==index]
if len(matches)!=1 or int(matches[0][1])<36000:
    raise SystemExit("No suitable idle GPU at this index")
owned=set()
for uid,pid in query("compute-apps","gpu_uuid,pid"):
    if uid==matches[0][0]:
        raise SystemExit("GPU is already occupied")
    try:
        if os.stat("/proc/"+pid).st_uid==os.getuid():
            owned.add(uid)
    except FileNotFoundError:
        continue
if len(owned)>=4:
    raise SystemExit("Existing user jobs already occupy four GPUs")
with socket.socket() as sock:
    sock.bind(("127.0.0.1",int(port)))
PY
exec "$VLLM_PYTHON" -m vllm.entrypoints.openai.api_server \
  --model "$MODEL_DIR" --served-model-name Qwen3.5-9B --host 127.0.0.1 --port "$PORT" \
  --tensor-parallel-size 1 --dtype bfloat16 --max-model-len 65536 \
  --attention-backend FLASH_ATTN --mm-encoder-attn-backend FLASH_ATTN \
  --enable-auto-tool-choice --tool-call-parser qwen3_coder --reasoning-parser qwen3 \
  --default-chat-template-kwargs '{"enable_thinking":false}' --enable-prefix-caching \
  --enable-prompt-tokens-details --mm-processor-cache-gb 0 \
  --mm-processor-kwargs '{"size":{"longest_edge":1048576,"shortest_edge":4096}}' \
  --limit-mm-per-prompt '{"image":64,"video":0}' --no-async-scheduling \
  --max-num-seqs 1 --gpu-memory-utilization 0.64 --max-num-batched-tokens 4224 \
  --long-prefill-token-threshold 2112 --enforce-eager
