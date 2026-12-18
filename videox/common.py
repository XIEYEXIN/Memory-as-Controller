"""Stable public video input, protocol constants and compact local telemetry."""

import gzip
import hashlib
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL = "Qwen3.5-9B"
MODES = ("react", "v3-lanes", "v3-fixed")
MAX_CONTEXT = 65536
MARGIN = 256
GRAPH_LIMIT = 125
PLANNER_OUTPUT = 10000
REVIEW_OUTPUT = 4096
SUMMARY_OUTPUT = 2048
VLM_OUTPUT = 2048
THINK = {"enable_thinking": False}
BUILTINS = ["write_todos", "ls", "read_file", "write_file", "edit_file", "glob", "grep", "execute", "task"]
TOOLS = (
    "get_video_duration",
    "generate_thumbnail_grid",
    "extract_frame",
    "spatial_crop",
    "concat_images",
    "inspect_image",
    "query_segment_detail",
    "scene_change_detect",
    "diff_two_frames",
    "diff_video_timestamps",
    "detect_camera_motion_type",
    "analyze_camera_motion",
    "moment_retrieve",
    "ocr_frame_text",
)
SYSTEM = (ROOT / "SYSTEM_PROMPT.md").read_text(encoding="utf-8")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


@dataclass(frozen=True)
class Question:
    benchmark: str
    qid: str
    video: str
    question: str
    options: tuple[str, ...]

    def __post_init__(self):
        if not 2 <= len(self.options) <= 8 or not all(
            text.startswith(k + ".") for k, text in zip(self.letters, self.options)
        ):
            raise ValueError("Expected ordered options labeled A. through H.")
        if not self.question.strip() or not self.video:
            raise ValueError("Missing question or video")

    @property
    def letters(self):
        return "ABCDEFGH"[: len(self.options)]

    def prompt(self):
        return (
            f"Given a video: {self.video}\nQuestion: {self.question}\nOptions:\n"
            + "\n".join(self.options)
            + "\nPlease answer the question based on the video and options. Give an analysis and a final answer with format: \nAnswer: X"
        )

    def seed(self, master, step, *parts):
        return int(digest([master, self.benchmark, self.qid, step, *parts])[:8], 16)

    def review_input(self):
        return dict(video=self.video, question=self.question, options=list(self.options))


class Trace:
    """Record the selected history once. Requests use hashes, never pixels or credentials."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, event, **fields):
        encoded = canonical(dict(event=event, time=time.time(), **fields))
        if re.search(r"data:[^,]{1,80};base64,", encoded):
            raise ValueError("Refusing embedded media in trace")
        with gzip.open(self.path, "at", encoding="utf-8", compresslevel=3) as out:
            out.write(encoded + "\n")
