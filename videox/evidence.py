"""Attach a complete, small set of image outputs to evidence reviews only."""

import base64
import hashlib
from pathlib import Path

import cv2
import numpy as np

from .protocol import output_paths

MAX_IMAGES = 2
MAX_BYTES = 8 * 1024 * 1024
PRODUCERS = {"generate_thumbnail_grid", "extract_frame", "spatial_crop", "concat_images"}


def prepare(history):
    sources = {}
    for row in history.successes:
        if row["call"]["name"] in PRODUCERS:
            for path in output_paths(row["feedback"]):
                sources.setdefault(path, (row["turn"], row["call_index"]))
    meta = dict(available=len(sources), attached=0)
    if not sources or len(sources) > MAX_IMAGES:
        return [], dict(meta, reason="image_limit" if sources else "no_outputs")
    blocks, hashes = [], []
    for name, (turn, index) in sources.items():
        path = Path(name)
        if name not in history.files:
            return [], dict(meta, reason="missing_output")
        try:
            if path.stat().st_size > MAX_BYTES:
                return [], dict(meta, reason="file_limit")
            raw = path.read_bytes()
            if raw.startswith(b"\xff\xd8\xff"):
                kind = "jpeg"
            elif raw.startswith(b"\x89PNG\r\n\x1a\n"):
                kind = "png"
            else:
                return [], dict(meta, reason="unknown_format")
            image = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
            if image is None or max(image.shape[:2]) > 100 * min(image.shape[:2]):
                return [], dict(meta, reason="invalid_image")
        except (OSError, cv2.error):
            return [], dict(meta, reason="unreadable_output")
        hashes.append(hashlib.sha256(raw).hexdigest())
        blocks.extend(
            [
                dict(type="text", text=f"Successful output (turn {turn}, call_index {index}): {name}"),
                dict(
                    type="image_url",
                    image_url=dict(url=f"data:image/{kind};base64," + base64.b64encode(raw).decode("ascii")),
                ),
            ]
        )
    return blocks, dict(meta, attached=len(hashes), reason="complete", sha256=hashes)
