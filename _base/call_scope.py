"""Private request metadata is set by the local runner, never by model arguments."""

import os
from contextvars import ContextVar
from pathlib import Path

_scope = ContextVar("invocation", default=None)


def enter(meta):
    record = meta.model_dump() if meta else {}
    return _scope.set(record.get("videox", {}))


def leave(token):
    _scope.reset(token)


def call_seed():
    return (_scope.get() or {}).get("seed", 42)


def output_dir():
    root = Path(os.environ.get("VIDEOX_OUTPUT_ROOT", Path(__file__).resolve().parents[1] / "output"))
    subdir = (_scope.get() or {}).get("directory", "")
    folder = (root / subdir).resolve()
    if not folder.is_relative_to(root.resolve()):
        raise ValueError("Output outside case directory")
    return folder
