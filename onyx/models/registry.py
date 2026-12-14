"""Model registry, lifecycle management, and universal local + cloud fallback router."""

from typing import Dict, List, Optional, Any
from onyx.models.base import ModelAdapter
from onyx.models.detector import detect_hardware, HardwareProfile
from onyx.models.mock import MockModelAdapter
from onyx.models.ollama import OllamaModelAdapter
from onyx.models.llamacpp import LlamaCppModelAdapter
from onyx.models.transformers import TransformersModelAdapter
from onyx.models.vllm import VLLMModelAdapter
from onyx.models.openai_compat import OpenAICompatibleAdapter
from onyx.models.anthropic_adapter import AnthropicModelAdapter
from onyx.models.gemini_adapter import GeminiModelAdapter


class ModelRegistry:
    """Manages active inference backends (local + cloud), model discovery, and fallback routing."""

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.adapters: Dict[str, ModelAdapter] = {}
        self.active_adapter_name: Optional[str] = None
        self.hardware: HardwareProfile = detect_hardware()
        self.fallback_order = self.config.get(
            "fallback_order",
            ["lmstudio", "ollama", "vllm", "openrouter", "cloud", "anthropic", "gemini", "llamacpp", "transformers", "mock"],
        )

    def register(self, name: str, adapter: ModelAdapter) -> None:
        """Register a model adapter under a unique identifier."""
        self.adapters[name] = adapter
        if self.active_adapter_name is None:
            self.active_adapter_name = name

    def get(self, name: Optional[str] = None) -> Optional[ModelAdapter]:
        """Get an adapter by name or the active default."""
        if name and name in self.adapters:
            return self.adapters[name]
        if self.active_adapter_name and self.active_adapter_name in self.adapters:
            return self.adapters[self.active_adapter_name]
        return None

    async def switch_model(self, backend_name: str, model_name: Optional[str] = None) -> ModelAdapter:
        """Switch active model backend (and optionally model_name) at runtime."""
        adapter = self.adapters.get(backend_name)
        if not adapter:
            raise ValueError(f"Unknown backend '{backend_name}'. Registered: {', '.join(self.adapters.keys())}")
        if model_name:
            adapter.model_name = model_name
        if not adapter.is_loaded:
            await adapter.load()
        self.active_adapter_name = backend_name
        return adapter

    async def get_or_fallback(self) -> ModelAdapter:
        """Return the active model adapter, or systematically walk down the fallback chain."""
        if self.active_adapter_name and self.active_adapter_name in self.adapters:
            current = self.adapters[self.active_adapter_name]
            if await current.health_check():
                return current

        for backend_name in self.fallback_order:
            if backend_name in self.adapters:
                adapter = self.adapters[backend_name]
                if await adapter.health_check() or await adapter.load():
                    self.active_adapter_name = backend_name
                    return adapter

        if "mock" not in self.adapters:
            mock = MockModelAdapter()
            await mock.load()
            self.register("mock", mock)
        self.active_adapter_name = "mock"
        return self.adapters["mock"]

    async def auto_configure(self) -> ModelAdapter:
        """Automatically initialize local and cloud model adapters based on environment and config."""
        mock = MockModelAdapter()
        await mock.load()
        self.register("mock", mock)

        preferred = self.config.get("default_backend", "auto")
        if preferred == "mock":
            self.active_adapter_name = "mock"
            return mock

        ctx_cfg = {"context_window": self.config.get("context_window", 8000)}

        # 1. Local OpenAI-compatible servers (LM Studio & vLLM)
        lms_url = self.config.get("lmstudio_base_url", "http://localhost:1234/v1")
        lms_model = self.config.get("lmstudio_default_model", "default")
        lmstudio = OpenAICompatibleAdapter(
            model_name=lms_model,
            base_url=lms_url,
            api_key="lm-studio",
            provider_name="lmstudio",
            config=ctx_cfg,
        )
        if await lmstudio.load():
            self.register("lmstudio", lmstudio)

        vllm_url = self.config.get("vllm_base_url", "http://localhost:8000/v1")
        vllm_model = self.config.get("vllm_default_model", "default")
        vllm_key = self.config.get("vllm_api_key") or "EMPTY"
        if vllm_url and (preferred == "vllm" or vllm_url != lms_url):
            vllm_adapter = VLLMModelAdapter(model_name=vllm_model, base_url=vllm_url, config={**ctx_cfg, "api_key": vllm_key})
            if await vllm_adapter.load():
                self.register("vllm", vllm_adapter)

        # 2. Ollama
        ollama_url = self.config.get("ollama_base_url", "http://localhost:11434")
        ollama_model = self.config.get("ollama_default_model", "dolphin-llama3:latest")
        ollama = OllamaModelAdapter(model_name=ollama_model, base_url=ollama_url, config=ctx_cfg)
        if await ollama.load():
            self.register("ollama", ollama)

        # 3. Cloud Providers (OpenRouter, OpenAI/Groq/DeepSeek/Together/Custom, Anthropic, Gemini)
        openrouter_key = self.config.get("openrouter_api_key")
        if openrouter_key:
            or_adapter = OpenAICompatibleAdapter(
                model_name=self.config.get("openrouter_model", "openai/gpt-4o-mini"),
                base_url="https://openrouter.ai/api/v1",
                api_key=openrouter_key,
                provider_name="openrouter",
                config=ctx_cfg,
            )
            if await or_adapter.load():
                self.register("openrouter", or_adapter)

        cloud_key = self.config.get("cloud_api_key")
        if cloud_key:
            cloud_adapter = OpenAICompatibleAdapter(
                model_name=self.config.get("cloud_model", "gpt-4o-mini"),
                base_url=self.config.get("cloud_base_url", "https://api.openai.com/v1"),
                api_key=cloud_key,
                provider_name="cloud",
                config=ctx_cfg,
            )
            if await cloud_adapter.load():
                self.register("cloud", cloud_adapter)

        anthropic_key = self.config.get("anthropic_api_key")
        if anthropic_key:
            anth_adapter = AnthropicModelAdapter(
                model_name=self.config.get("anthropic_model", "claude-3-5-sonnet-latest"),
                api_key=anthropic_key,
                config=ctx_cfg,
            )
            if await anth_adapter.load():
                self.register("anthropic", anth_adapter)

        gemini_key = self.config.get("gemini_api_key")
        if gemini_key:
            gem_adapter = GeminiModelAdapter(
                model_name=self.config.get("gemini_model", "gemini-2.5-flash"),
                api_key=gemini_key,
                config=ctx_cfg,
            )
            if await gem_adapter.load():
                self.register("gemini", gem_adapter)

        # 4. llama.cpp local GGUF if configured
        llamacpp_path = self.config.get("llamacpp_model_path")
        if llamacpp_path:
            llamacpp = LlamaCppModelAdapter(model_path=llamacpp_path, config=ctx_cfg)
            if await llamacpp.load():
                self.register("llamacpp", llamacpp)

        # 5. Transformers only if explicitly preferred or enabled (avoids accidental downloads in cloud containers)
        if preferred == "transformers" or self.config.get("enable_transformers_auto", False):
            try:
                tf_adapter = TransformersModelAdapter(model_name="Qwen/Qwen2.5-0.5B-Instruct")
                if await tf_adapter.load():
                    self.register("transformers", tf_adapter)
            except Exception:
                pass

        # Respect explicit preferred backend if registered
        if preferred != "auto" and preferred in self.adapters:
            self.active_adapter_name = preferred
            return self.adapters[preferred]

        # Otherwise choose first healthy backend in fallback_order
        self.active_adapter_name = None
        return await self.get_or_fallback()

    def list_models(self) -> List[Dict[str, Any]]:
        """List all registered models and their status."""
        items = []
        for name, adapter in self.adapters.items():
            caps = adapter.get_capabilities()
            items.append({
                "name": name,
                "model_name": adapter.model_name,
                "is_loaded": adapter.is_loaded,
                "is_active": (name == self.active_adapter_name),
                "capabilities": {
                    "streaming": caps.streaming,
                    "embeddings": caps.embeddings,
                    "context_window": caps.context_window,
                    "multimodal": caps.multimodal,
                },
            })
        return items
