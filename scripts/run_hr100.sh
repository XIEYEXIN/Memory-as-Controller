#!/usr/bin/env bash
set -euo pipefail
: "${MUSE_DATA:?Set the pinned MuSE data directory}"
: "${MUSE_OUT:?Set a new local result root}"
: "${MODEL_URL:?Set the vLLM endpoint including /v1}"
cd "$(dirname "$0")/.."
python_bin="${MUSE_PYTHON:-python}"
model=Qwen3.5-9B
export MUSE_LOCALIZER=spatial-sam3.1
extra=()
if [[ -n "${CLIENT_PARSER:-}" ]]; then extra+=(--client-parser "$CLIENT_PARSER"); fi
"$python_bin" - "$MUSE_DATA" <<'PY'
from pathlib import Path
import sys, json, hashlib
from image_mac.data import verified, metadata, rows
root=Path(sys.argv[1])
cfg=json.loads(Path('protocol/hr100-seed42.json').read_text())
manifest=root/'data/HR_Bench/evaluation/dataset.jsonl'
assert hashlib.sha256(manifest.read_bytes()).hexdigest()==cfg['dataset_sha256']
items=rows(root,'HR_Bench','evaluation')
assert [r['idx'] for r in items]==cfg['ids']
files=metadata(root)
for r in items:
    for image in r['images']:
        name='images/HR_Bench/images/'+image
        if not verified(root/name,files[name]):raise ValueError('Missing or damaged '+name)
PY
for arm in notool react v3-lanes v3-fixed v3-program-g v3-joint-n v3-stop; do
    "$python_bin" -m image_mac.run --mode "$arm" --offline-tools --bench HR_Bench \
        --model "$model" --url "$MODEL_URL" --seed 42 --data "$MUSE_DATA" \
        --out "$MUSE_OUT/$model/HR_Bench/decode-seed-42/$arm" "${extra[@]}"
done
