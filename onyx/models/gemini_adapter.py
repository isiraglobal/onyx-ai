"""Google Gemini REST API model adapter (zero extra SDK dependencies)."""

import json
import time
from typing import AsyncIterator, Dict, List, Optional, Any
import httpx
from onyx.models.base import ModelAdapter, ModelCapabilities, ModelResponse, GenerationChunk


class GeminiModelAdapter(ModelAdapter):
    """Adapter for Google Gemini Generative Language API."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(
        self,
        model_name: str = "gemini-2.5-flash",
        config: Optional[Dict[str, Any]] = None,
        api_key: Optional[str] = None,
    ):
        super().__init__(model_name, config)
        cfg = config or {}
        self.api_key = cfg.get("api_key") or api_key or ""
        self.timeout = float(cfg.get("timeout_seconds", 120.0))

    async def load(self) -> bool:
        if not self.api_key:
            self.is_loaded = False
            return False
        self.is_loaded = True
        return True

    async def health_check(self) -> bool:
        return bool(self.api_key) and self.is_loaded

    def _build_payload(
        self,
        prompt: str,
        system_prompt: Optional[str],
        temperature: float,
        max_tokens: int,
        stop: Optional[List[str]],
        top_p: float,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "topP": top_p,
                "maxOutputTokens": max_tokens,
            },
        }
        if system_prompt:
            payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}
        if stop:
            payload["generationConfig"]["stopSequences"] = stop
        return payload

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
            raise RuntimeError("Gemini API key is not configured.")

        start = time.perf_counter()
        url = f"{self.BASE_URL}/models/{self.model_name}:generateContent"
        payload = self._build_payload(prompt, system_prompt, temperature, max_tokens, stop, top_p)

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            res = await client.post(url, params={"key": self.api_key}, json=payload)
            res.raise_for_status()
            data = res.json()

        elapsed = time.perf_counter() - start
        candidates = data.get("candidates", [])
        content = ""
        finish_reason = "stop"
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            content = "".join(p.get("text", "") for p in parts).strip()
            finish_reason = candidates[0].get("finishReason", "STOP")

        usage = data.get("usageMetadata", {})
        return ModelResponse(
            content=content,
            model_name=self.model_name,
            tokens_prompt=usage.get("promptTokenCount", len(prompt) // 4),
            tokens_completion=usage.get("candidatesTokenCount", len(content) // 4),
            total_latency_seconds=elapsed,
            finish_reason=finish_reason,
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
            raise RuntimeError("Gemini API key is not configured.")

        url = f"{self.BASE_URL}/models/{self.model_name}:streamGenerateContent"
        payload = self._build_payload(prompt, system_prompt, temperature, max_tokens, stop, top_p)

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            async with client.stream(
                "POST",
                url,
                params={"key": self.api_key, "alt": "sse"},
                json=payload,
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line or not line.startswith("data: "):
                        continue
                    data_str = line[6:].strip()
                    try:
                        chunk = json.loads(data_str)
                        candidates = chunk.get("candidates", [])
                        if candidates:
                            parts = candidates[0].get("content", {}).get("parts", [])
                            delta = "".join(p.get("text", "") for p in parts)
                            finish = candidates[0].get("finishReason")
                            if delta or finish:
                                yield GenerationChunk(
                                    delta=delta,
                                    is_finished=bool(finish),
                                    finish_reason=finish,
                                )
                    except json.JSONDecodeError:
                        continue

    async def embed(self, texts: List[str]) -> List[List[float]]:
        embeddings = []
        if self.api_key:
            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    for text in texts:
                        res = await client.post(
                            f"{self.BASE_URL}/models/text-embedding-004:embedContent",
                            params={"key": self.api_key},
                            json={"content": {"parts": [{"text": text}]}},
                        )
                        if res.status_code == 200:
                            embeddings.append(res.json().get("embedding", {}).get("values", [0.0] * 384))
                        else:
                            embeddings.append([0.0] * 384)
                    return embeddings
            except Exception:
                pass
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
