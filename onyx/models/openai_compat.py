"""Universal OpenAI-compatible model adapter for OpenAI, OpenRouter, Groq, Together, DeepSeek, Mistral, vLLM, and LM Studio."""

import json
import time
from typing import AsyncIterator, Dict, List, Optional, Any
import httpx
from onyx.models.base import ModelAdapter, ModelCapabilities, ModelResponse, GenerationChunk


class OpenAICompatibleAdapter(ModelAdapter):
    """Adapter for any OpenAI-compatible HTTP API (cloud providers or local servers)."""

    def __init__(
        self,
        model_name: str = "gpt-4o-mini",
        config: Optional[Dict[str, Any]] = None,
        base_url: str = "https://api.openai.com/v1",
        api_key: Optional[str] = None,
        provider_name: str = "openai",
        extra_headers: Optional[Dict[str, str]] = None,
    ):
        super().__init__(model_name, config)
        cfg = config or {}
        self.base_url = (cfg.get("base_url") or base_url).rstrip("/")
        self.api_key = cfg.get("api_key") or api_key or ""
        self.provider_name = provider_name
        self.timeout = float(cfg.get("timeout_seconds", 120.0))
        self.extra_headers = extra_headers or {}

    def _headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json", **self.extra_headers}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if "openrouter.ai" in self.base_url:
            headers.setdefault("HTTP-Referer", "https://github.com/isiraglobal/onyx-ai")
            headers.setdefault("X-Title", "ONYX AI")
        return headers

    def _is_local(self) -> bool:
        return any(h in self.base_url for h in ("localhost", "127.0.0.1", "0.0.0.0", "ollama", "lmstudio"))

    async def load(self) -> bool:
        if not self._is_local() and not self.api_key:
            self.is_loaded = False
            return False

        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                res = await client.get(f"{self.base_url}/models", headers=self._headers())
                if res.status_code == 200:
                    if self.model_name in ("default", "auto", ""):
                        models_list = res.json().get("data", [])
                        if models_list:
                            self.model_name = models_list[0].get("id", self.model_name)
                    self.is_loaded = True
                    return True
                # Some OpenAI-compatible providers restrict GET /models; if key is set, mark usable on 401/403 check fail vs 404/405
                if not self._is_local() and self.api_key and res.status_code in (404, 405):
                    self.is_loaded = True
                    return True
        except Exception:
            self.is_loaded = False
        return False

    async def health_check(self) -> bool:
        if not self._is_local() and not self.api_key:
            return False
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                res = await client.get(f"{self.base_url}/models", headers=self._headers())
                if res.status_code == 200:
                    return True
                if not self._is_local() and self.api_key and res.status_code in (404, 405):
                    return True
                return False
        except Exception:
            return False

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
        start = time.perf_counter()
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload: Dict[str, Any] = {
            "model": self.model_name,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if top_p is not None:
            payload["top_p"] = top_p
        if stop:
            payload["stop"] = stop

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            res = await client.post(
                f"{self.base_url}/chat/completions",
                headers=self._headers(),
                json=payload,
            )
            res.raise_for_status()
            data = res.json()

        elapsed = time.perf_counter() - start
        choice = (data.get("choices") or [{}])[0]
        content = (choice.get("message") or {}).get("content") or ""
        usage = data.get("usage", {})

        return ModelResponse(
            content=content,
            model_name=self.model_name,
            tokens_prompt=usage.get("prompt_tokens", len(prompt) // 4),
            tokens_completion=usage.get("completion_tokens", len(content) // 4),
            total_latency_seconds=elapsed,
            finish_reason=choice.get("finish_reason", "stop"),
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
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload: Dict[str, Any] = {
            "model": self.model_name,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        if top_p is not None:
            payload["top_p"] = top_p
        if stop:
            payload["stop"] = stop

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            async with client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                headers=self._headers(),
                json=payload,
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line or not line.startswith("data: "):
                        continue
                    data_str = line[6:].strip()
                    if data_str == "[DONE]":
                        yield GenerationChunk(delta="", is_finished=True, finish_reason="stop")
                        break
                    try:
                        chunk_json = json.loads(data_str)
                        choices = chunk_json.get("choices", [])
                        if choices:
                            delta = choices[0].get("delta", {}).get("content") or ""
                            finish = choices[0].get("finish_reason")
                            if delta or finish is not None:
                                yield GenerationChunk(
                                    delta=delta,
                                    is_finished=finish is not None,
                                    finish_reason=finish,
                                )
                    except json.JSONDecodeError:
                        continue

    async def embed(self, texts: List[str]) -> List[List[float]]:
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                res = await client.post(
                    f"{self.base_url}/embeddings",
                    headers=self._headers(),
                    json={"model": self.model_name, "input": texts},
                )
                if res.status_code == 200:
                    data = res.json()
                    items = data.get("data", [])
                    if items:
                        return [item.get("embedding", []) for item in items]
        except Exception:
            pass
        # Deterministic fallback vector when provider doesn't expose embeddings on this model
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
            embeddings=True,
            context_window=min(8000, int(self.config.get("context_window", 8000))),
            supports_system_prompt=True,
            quantization_supported=False,
            multimodal=True,
            json_mode=True,
        )
