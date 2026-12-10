#!/usr/bin/env python3
"""Build state-level experience bank using any OpenAI-compatible API via httpx.

Works with GPT-4o (Azure/OpenAI), AWS Bedrock proxies, and any endpoint that
accepts the OpenAI chat-completions format — without depending on the openai SDK.

Usage (OpenAI / generic):
    python scripts/build_state_bank_aws.py \
        --memory_dir memory/exploration \
        --llm_api_key sk-xxx \
        --llm_base_url https://api.openai.com/v1/chat/completions \
        --llm_model gpt-4o \
        --embedding_model Qwen/Qwen3-VL-Embedding-8B \
        --embedding_base_url http://localhost:8001/v1

Usage (Azure):
    python scripts/build_state_bank_aws.py \
        --memory_dir memory/exploration \
        --llm_api_key YOUR_AZURE_KEY \
        --llm_base_url https://YOUR_RESOURCE.openai.azure.com/openai/deployments/gpt-4o/chat/completions?api-version=2024-12-01-preview \
        --embedding_model Qwen/Qwen3-VL-Embedding-8B \
        --embedding_base_url http://localhost:8001/v1
"""

import argparse
import asyncio
import base64
import logging
import mimetypes
import os
import sys
import tempfile
from typing import Any, Dict, List, Optional

import httpx
from PIL import Image

# Add project root to path so imports work when running as script
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mm_memory.embedder import Embedder
from scripts.build_state_bank_vllm import build_state_bank

MAX_LONG_SIDE = 768

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lightweight httpx-based LLM client
# ---------------------------------------------------------------------------

class AsyncLLMClient:
    """Async LLM client using httpx, compatible with OpenAI and Azure endpoints."""

    def __init__(
        self,
        api_key: str,
        api_url: str,
        model: Optional[str] = None,
        concurrency: int = 10,
        max_retries: int = 3,
        timeout: int = 120,
    ):
        self.api_url = api_url
        self.api_key = api_key
        self.model = model
        self.max_retries = max_retries
        self._semaphore = asyncio.Semaphore(concurrency)
        self._timeout = httpx.Timeout(timeout)
        self._client: Optional[httpx.AsyncClient] = None

        # Auto-detect auth style from URL
        self._is_azure = "azure" in api_url.lower() or "api-version" in api_url.lower()

    async def __aenter__(self):
        headers = {"Content-Type": "application/json"}
        if self._is_azure:
            headers["api-key"] = self.api_key
        else:
            headers["Authorization"] = f"Bearer {self.api_key}"
        self._client = httpx.AsyncClient(headers=headers, timeout=self._timeout)
        return self

    async def __aexit__(self, *exc):
        if self._client:
            await self._client.aclose()

    @staticmethod
    def _encode_image(path: str) -> str:
        mime, _ = mimetypes.guess_type(path)
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        return f"data:{mime or 'image/jpeg'};base64,{b64}"

    async def call(
        self,
        system: str,
        user_content: Any,
        image_paths: Optional[List[str]] = None,
        temperature: float = 0.2,
        max_tokens: int = 2000,
    ) -> str:
        """Send a chat completion request and return the response text."""
        # Build content array
        content: list = []
        for p in image_paths or []:
            if os.path.exists(p):
                content.append({
                    "type": "image_url",
                    "image_url": {"url": self._encode_image(p)},
                })
        if isinstance(user_content, str):
            content.append({"type": "text", "text": user_content})
        else:
            content.append({"type": "text", "text": str(user_content)})

        payload: Dict[str, Any] = {
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": content},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if self.model:
            payload["model"] = self.model

        async with self._semaphore:
            return await self._request(payload)

    async def _request(self, payload: dict) -> str:
        last_err: Optional[Exception] = None
        for attempt in range(self.max_retries):
            try:
                resp = await self._client.post(self.api_url, json=payload)
                if resp.status_code != 200:
                    body = resp.text[:500]
                    logger.error("HTTP %d: %s", resp.status_code, body)
                    if "content_filter" in body.lower():
                        raise RuntimeError(f"Content filter rejected request: {body}")
                resp.raise_for_status()
                return resp.json()["choices"][0]["message"]["content"]
            except Exception as e:
                last_err = e
                if attempt < self.max_retries - 1:
                    delay = min(0.5 * (1.5 ** attempt), 5.0)
                    logger.warning(
                        "Retry %d/%d: %s — wait %.1fs",
                        attempt + 1, self.max_retries, e, delay,
                    )
                    await asyncio.sleep(delay)
                else:
                    logger.error("Failed after %d retries: %s", self.max_retries, e)
        raise RuntimeError(f"All {self.max_retries} retries exhausted") from last_err


# ---------------------------------------------------------------------------
# Adapter: make AsyncLLMClient look like APIPool for build_state_bank()
# ---------------------------------------------------------------------------

class _APIPoolAdapter:
    """Thin adapter so `annotate_single` can call `api_pool.execute("qa", ...)`."""

    def __init__(self, client: AsyncLLMClient):
        self._client = client

    async def execute(self, method_name: str, **kwargs) -> Dict[str, Any]:
        if method_name != "qa":
            raise ValueError(f"Unsupported method: {method_name}")

        system = kwargs.get("system", "")
        messages = kwargs.get("messages", [])
        temperature = kwargs.get("temperature", 0.2)
        max_tokens = kwargs.get("max_tokens", 2000)

        # Extract user content and image paths from messages
        user_content = ""
        image_paths: List[str] = []
        for msg in messages:
            if msg.get("role") != "user":
                continue
            content = msg.get("content", "")
            if isinstance(content, str):
                user_content = content
            elif isinstance(content, list):
                for item in content:
                    if isinstance(item, dict):
                        if item.get("type") == "text":
                            user_content = item.get("text", "")
                        elif item.get("type") == "image":
                            path = item.get("image", "")
                            if path:
                                image_paths.append(path)

        # Resize large images to reduce payload size
        resized_paths, tmp_files = _resize_images(image_paths)
        try:
            answer = await self._client.call(
                system=system,
                user_content=user_content,
                image_paths=resized_paths,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        finally:
            for tmp in tmp_files:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass

        return {"answer": answer}


def _resize_images(image_paths: List[str]):
    """Resize images so the long side <= MAX_LONG_SIDE."""
    resized = []
    tmp_files = []
    for p in image_paths:
        if not os.path.exists(p):
            continue
        try:
            img = Image.open(p)
            w, h = img.size
            if max(w, h) > MAX_LONG_SIDE:
                scale = MAX_LONG_SIDE / max(w, h)
                img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
                tmp = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
                img.save(tmp.name, format="JPEG", quality=85)
                tmp.close()
                resized.append(tmp.name)
                tmp_files.append(tmp.name)
            else:
                resized.append(p)
        except Exception:
            resized.append(p)
    return resized, tmp_files


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

async def main():
    parser = argparse.ArgumentParser(
        description="Build state-level experience bank using any OpenAI-compatible API (httpx)."
    )
    parser.add_argument(
        "--memory_dir", type=str, required=True,
        help="Root memory directory containing tasks/*/trace.json",
    )

    # LLM
    parser.add_argument(
        "--llm_api_key", type=str, required=True,
        help="API key for the LLM service",
    )
    parser.add_argument(
        "--llm_base_url", type=str, required=True,
        help="Full chat completions URL (e.g. https://api.openai.com/v1/chat/completions)",
    )
    parser.add_argument(
        "--llm_model", type=str, default=None,
        help="Model name to include in request payload (e.g. gpt-4o). "
             "Can be omitted for Azure deployments where the model is in the URL.",
    )
    parser.add_argument(
        "--concurrency", type=int, default=10,
        help="Max concurrent LLM calls (default: 10)",
    )

    # Embedding
    parser.add_argument(
        "--embedding_model", type=str, required=True,
        help="Name of the embedding model deployed on vLLM",
    )
    parser.add_argument(
        "--embedding_base_url", type=str, required=True,
        help="vLLM embedding endpoint (e.g. http://host:8001/v1)",
    )
    parser.add_argument(
        "--embedding_api_key", type=str, default="dummy",
        help="API key for the embedding service (default: dummy)",
    )
    parser.add_argument(
        "--batch_size", type=int, default=32,
        help="Batch size for embedding API calls (default: 32)",
    )

    # Output
    parser.add_argument(
        "--mode", type=str, default="both",
        choices=["correct", "incorrect", "both"],
        help="Which traces to include (default: both)",
    )
    parser.add_argument(
        "--bank_dir_name", type=str, default="state_bank",
        help="Name of the output bank subfolder (default: state_bank)",
    )

    args = parser.parse_args()

    auth_style = "Azure (api-key header)" if (
        "azure" in args.llm_base_url.lower() or "api-version" in args.llm_base_url.lower()
    ) else "Bearer token"

    logger.info(f"Memory dir:  {args.memory_dir}")
    logger.info(f"LLM URL:     {args.llm_base_url}")
    logger.info(f"LLM model:   {args.llm_model or '(from URL)'}")
    logger.info(f"Auth style:  {auth_style}")
    logger.info(f"Concurrency: {args.concurrency}")
    logger.info(f"Embedding:   {args.embedding_model}")
    logger.info(f"Trace mode:  {args.mode}")

    client = AsyncLLMClient(
        api_key=args.llm_api_key,
        api_url=args.llm_base_url,
        model=args.llm_model,
        concurrency=args.concurrency,
    )

    embedder = Embedder(
        model_name=args.embedding_model,
        base_url=args.embedding_base_url,
        api_key=args.embedding_api_key,
    )

    async with client:
        api_pool = _APIPoolAdapter(client)
        await build_state_bank(
            memory_dir=args.memory_dir,
            api_pool=api_pool,
            embedder=embedder,
            batch_size=args.batch_size,
            concurrency=args.concurrency,
            trace_mode=args.mode,
            bank_dir_name=args.bank_dir_name,
        )

    logger.info("Done!")


if __name__ == "__main__":
    asyncio.run(main())
