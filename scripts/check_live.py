"""Run the three real graphs against a dedicated local vLLM server on one synthetic clip."""

import argparse
import asyncio
import json
import tempfile
from pathlib import Path
from time import time_ns

from tests.support import clip
from videox.common import MODEL, MODES, ROOT, Trace
from videox.controller import execute
from videox.run import preflight
from videox.services import services
from videox.wire import Wire, local_endpoint


async def check(url):
    dest = ROOT / "runtime" / "verification" / str(time_ns())
    dest.mkdir(parents=True)
    with tempfile.TemporaryDirectory(dir=dest) as folder:
        q = clip(folder)
        async with services(url, MODEL, Path(folder) / "media") as tools:
            print(await preflight(url, tools), flush=True)
            for mode in MODES:
                w = Wire(url, Trace(dest / (mode + ".jsonl.gz")), q, 42)
                try:
                    result = await execute(mode, w, tools)
                    print(json.dumps(dict(mode=mode, **result)), flush=True)
                finally:
                    await w.client.aclose()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--url", default="http://127.0.0.1:19860/v1", type=local_endpoint)
    asyncio.run(check(cli.parse_args().url))
