"""Standalone time-ordered frames, one seeded Instruct response, no agent context."""

import asyncio
import base64
import hashlib
import math
import re

import cv2

from .common import MODEL, PLANNER_OUTPUT

PROFILE = dict(max_frames=64, max_long_edge=768, jpeg_quality=90, temperature=0.1)


def sample(question):
    cap = cv2.VideoCapture(question.video, cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    try:
        fps, count = cap.get(cv2.CAP_PROP_FPS), int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if not cap.isOpened() or not math.isfinite(fps) or fps <= 0 or count < 1:
            raise ValueError(f"Invalid video metadata for {question.qid}")
        duration = count / fps
        n = min(PROFILE["max_frames"], count, max(1, int(duration)))
        stride = count // n
        items = [
            dict(
                type="text",
                text=f"The following {n} video frames are in chronological order. Video duration: {duration:.2f} seconds.",
            )
        ]
        manifest = []
        for i in range(n):
            index = i * stride
            if not cap.set(cv2.CAP_PROP_POS_FRAMES, index):
                raise ValueError(f"Cannot seek frame {index}")
            ok, frame = cap.read()
            if not ok:
                raise ValueError(f"Cannot decode frame {index}")
            h, w = frame.shape[:2]
            scale = PROFILE["max_long_edge"] / max(h, w)
            if scale < 1:
                frame = cv2.resize(frame, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)
            ok, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, PROFILE["jpeg_quality"]])
            if not ok:
                raise ValueError("JPEG encoding failed")
            seconds = index / fps
            manifest.append(
                dict(
                    frame_index=index, timestamp_seconds=seconds, jpeg_sha256=hashlib.sha256(jpeg).hexdigest()
                )
            )
            items.extend(
                [
                    dict(type="text", text=f"Frame {i + 1}, time {seconds:.3f} seconds:"),
                    dict(
                        type="image_url",
                        image_url=dict(url="data:image/jpeg;base64," + base64.b64encode(jpeg).decode()),
                    ),
                ]
            )
        items.append(
            dict(
                type="text",
                text="Question: "
                + question.question
                + "\nOptions:\n"
                + "\n".join(question.options)
                + "\nAnswer with the option's letter from the given choices directly.",
            )
        )
        return items, dict(duration=duration, fps=fps, frames=manifest)
    finally:
        cap.release()


async def direct(wire):
    q = wire.question
    content, meta = await asyncio.to_thread(sample, q)
    wire.trace.emit("frames", **meta)
    output = await wire.complete(
        dict(
            model=MODEL,
            messages=[dict(role="user", content=content)],
            temperature=PROFILE["temperature"],
            max_tokens=PLANNER_OUTPUT,
            tool_choice="none",
            seed=q.seed(wire.master, 1, "planner", 0),
        ),
        "notool",
    )
    choice = output["choices"][0]
    text = (choice["message"].get("content") or "").strip()
    last = text.splitlines()[-1].replace("*", "").strip() if text else ""
    match = re.fullmatch(r"(?:(?:Final )?Answer\s*[:：]\s*(?:Option\s*)?)?\(?([A-H])\)?[.\s]*", last, re.I)
    answer = (
        match[1].upper()
        if choice["finish_reason"] == "stop" and match and match[1].upper() in q.letters
        else None
    )
    wire.trace.emit("direct", content=text, answer=answer)
    return dict(
        answer=answer, turns=0, groups=0, calls=0, invalids=int(answer is None), repairs=0, forced=False
    )
