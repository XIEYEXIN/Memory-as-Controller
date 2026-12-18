"""Native MCP stdio clients. One owning task per server and one graph per case."""

import asyncio
import os
import sys
from contextlib import asynccontextmanager
from contextvars import ContextVar

from langchain_mcp_adapters.sessions import create_session
from langchain_mcp_adapters.tools import load_mcp_tools

from scripts.tool_catalog import load_catalog

from .common import ROOT, TOOLS

invocation = ContextVar("invocation")


class ScopedSession:
    def __init__(self, session):
        self.session = session

    def __getattr__(self, name):
        return getattr(self.session, name)

    async def call_tool(self, name, arguments, **kwargs):
        return await self.session.call_tool(name, arguments, meta={"videox": invocation.get()}, **kwargs)


@asynccontextmanager
async def services(url, model, output_root):
    """Reuse stdio servers between questions, without reusing media or tool state."""
    finished = asyncio.Event()
    loop = asyncio.get_running_loop()

    async def owner(spec, ready):
        env = dict(
            PATH=os.environ["PATH"],
            PYTHONPATH=str(ROOT),
            CUDA_VISIBLE_DEVICES="",
            PYTHONDONTWRITEBYTECODE="1",
            MCP_ALLOW_MODEL_DOWNLOAD="0",
            VIDEOX_DISABLE_SUBTITLES="1",
            VLM_API_URL=url + "/chat/completions",
            VLM_MODEL_NAME=model,
            VLM_API_KEY="local-unauthenticated",
            VLM_REPORT_USAGE="true",
            VIDEOX_OUTPUT_ROOT=str(output_root.resolve()),
            OMP_NUM_THREADS="1",
            OPENBLAS_NUM_THREADS="1",
            OPENCV_FOR_THREADS_NUM="1",
            OPENCV_FFMPEG_THREADS="1",
            QSD_TOOL_CONCURRENCY="1",
            QSD_TOOL_TIMEOUT="960",
        )
        connection = dict(
            transport="stdio",
            command=sys.executable,
            cwd=str(ROOT),
            args=[str(ROOT / "scripts/mcp_runtime.py"), spec["entrypoint"]],
            env=env,
        )
        try:
            async with create_session(connection) as session:
                await session.initialize()
                tools = await load_mcp_tools(ScopedSession(session))
                ready.set_result(tools)
                await finished.wait()
        except BaseException as exc:
            if not ready.done():
                ready.set_exception(exc)
            raise

    specs = list(load_catalog().values())
    pending = [loop.create_future() for _ in specs]
    tasks = [asyncio.create_task(owner(spec, f)) for spec, f in zip(specs, pending)]
    try:
        groups = await asyncio.wait_for(asyncio.gather(*pending), 120)
        tools = {tool.name: tool for group in groups for tool in group}
        yield [tools[name] for name in TOOLS]
    finally:
        finished.set()
        for task, ready in zip(tasks, pending):
            if not ready.done() or ready.cancelled():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
