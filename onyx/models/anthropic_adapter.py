"""Anthropic Claude REST API model adapter (zero extra SDK dependencies)."""

import json
import time
from typing import AsyncIterator, Dict, List, Optional, Any
import httpx
from onyx.models.base import ModelAdapter, ModelCapabilities, ModelResponse, GenerationChunk


class AnthropicModelAdapter(ModelAdapter):
    """Adapter for Anthropic Messages API (Claude models)."""

    API_URL = "https://api.anthropic.com/v1/messages"
    API_VERSION = "2023-06-01"

    def __init__(
        self,
        model_name: str = "claude-3-5-sonnet-latest",
        config: Optional[Dict[str, Any]] = None,
        api_key: Optional[str] = None,
    ):
        super().__init__(model_name, config)
        cfg = config or {}
        self.api_key = cfg.get("api_key") or api_key or ""
        self.timeout = float(cfg.get("timeout_seconds", 120.0))

    def _headers(self) -> Dict[str, str]:
        return {
            "x-api-key": self.api_key,
            "anthropic-version": self.API_VERSION,
            "content-type": "application/json",
        }

    async def load(self) -> bool:
        if not self.api_key:
            self.is_loaded = False
            return False
        self.is_loaded = True
        return True

    async def health_check(self) -> bool:
        return bool(self.api_key) and self.is_loaded

    async def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.0,
        max_tokens: int = 2048,
        stop: Optional[List[str]] = None,
        top_p: float = 0.1,
        repeat_penalty: float = 1.05,
    ) -> ModelResponse:
        if not self.api_key:
            raise RuntimeError("Anthropic API key is not configured.")

        start = time.perf_counter()
        payload: Dict[str, Any] = {
            "model": self.model_name,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system_prompt:
            payload["system"] = system_prompt
        if stop:
            payload["stop_sequences"] = stop

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            res = await client.post(self.API_URL, headers=self._headers(), json=payload)
            res.raise_for_status()
            data = res.json()

        elapsed = time.perf_counter() - start
        blocks = data.get("content", [])
        content = "".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
        usage = data.get("usage", {})

        return ModelResponse(
            content=content,
            model_name=self.model_name,
            tokens_prompt=usage.get("input_tokens", len(prompt) // 4),
            tokens_completion=usage.get("output_tokens", len(content) // 4),
            total_latency_seconds=elapsed,
            finish_reason=data.get("stop_reason", "end_turn"),
            raw_response=data,
        )

    async def stream_generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.0,
        max_tokens: int = 2048,
        stop: Optional[List[str]] = None,
        top_p: float = 0.1,
        repeat_penalty: float = 1.05,
    ) -> AsyncIterator[GenerationChunk]:
        if not self.api_key:
            raise RuntimeError("Anthropic API key is not configured.")

        payload: Dict[str, Any] = {
            "model": self.model_name,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
        }
        if system_prompt:
            payload["system"] = system_prompt
        if stop:
            payload["stop_sequences"] = stop

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            async with client.stream("POST", self.API_URL, headers=self._headers(), json=payload) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line or not line.startswith("data: "):
                        continue
                    data_str = line[6:].strip()
                    try:
                        event = json.loads(data_str)
                        etype = event.get("type")
                        if etype == "content_block_delta":
                            delta = event.get("delta", {}).get("text", "")
                            if delta:
                                yield GenerationChunk(delta=delta, is_finished=False)
                        elif etype == "message_stop":
                            yield GenerationChunk(delta="", is_finished=True, finish_reason="stop")
                            break
                    except json.JSONDecodeError:
                        continue

    async def embed(self, texts: List[str]) -> List[List[float]]:
        embeddings = []
        for text in texts:
            vec = [0.0] * 384
            for i, c in enumerate(text):
                vec[(ord(c) * 19 + i * 23) % 384] += 1.0
            norm = sum(x * x for x in vec) ** 0.5 or 1.0
            embeddings.append([round(x / norm, 5) for x in vec])
        return embeddings

    async def unload(self) -> None:
        self.is_loaded = False

    def get_capabilities(self) -> ModelCapabilities:
        return ModelCapabilities(
            streaming=True,
            embeddings=False,
            context_window=min(8000, int(self.config.get("context_window", 8000))),
            supports_system_prompt=True,
            quantization_supported=False,
            multimodal=True,
            json_mode=True,
        )
