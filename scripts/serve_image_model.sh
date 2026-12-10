#!/usr/bin/env bash
set -eu
: "${CUDA_VISIBLE_DEVICES:?Set the allocated GPU IDs}"
: "${MODEL_PATH:?Set the local Qwen3.5-9B weights path}"
IFS=',' read -ra devices <<< "$CUDA_VISIBLE_DEVICES"
exec "${VLLM_PYTHON:-python}" -m vllm.entrypoints.openai.api_server \
  --model "$MODEL_PATH" --served-model-name "${MODEL_NAME:-Qwen3.5-9B}" \
  --host 127.0.0.1 --port "${PORT:-8000}" --tensor-parallel-size "${#devices[@]}" \
  --dtype bfloat16 --max-model-len 65536 --max-num-seqs 4 --gpu-memory-utilization 0.85 \
  --attention-backend FLASH_ATTN --mm-encoder-attn-backend FLASH_ATTN --enable-prefix-caching \
  --enable-prompt-tokens-details --mm-processor-cache-gb 0 \
  --mm-processor-kwargs '{"size":{"longest_edge":1048576,"shortest_edge":4096}}' \
  --compilation-config '{"mode":0,"cudagraph_mode":"FULL_DECODE_ONLY"}' \
  --enable-auto-tool-choice --tool-call-parser qwen3_coder --reasoning-parser qwen3 \
  --default-chat-template-kwargs '{"enable_thinking":false}' --limit-mm-per-prompt '{"image":64,"video":0}' "$@"
