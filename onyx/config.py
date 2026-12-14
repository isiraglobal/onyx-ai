"""ONYX configuration management."""

from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Any, Dict, List, Optional
import yaml


@dataclass
class IdentityConfig:
    role: str = "Autonomous Personal AI Intelligence System"
    owner: str = "ISIRA Automations"
    built_by: str = "ISIRA Automations"
    operating_principles: List[str] = field(default_factory=lambda: [
        "Operate with persistent memory and factual integrity.",
        "Prioritize local, private, and deterministic execution.",
        "Refuse fabricated capabilities, data, or verification states.",
        "Perform sandboxed tool operations with explicit permission controls.",
        "Continuously learn, evaluate, and safely improve workflows."
    ])


@dataclass
class ServerConfig:
    host: str = "127.0.0.1"
    port: int = 8080
    debug: bool = False
    require_auth: bool = False
    api_prefix: str = "/api/v1"
    auth_token: Optional[str] = None


@dataclass
class MemoryConfig:
    backend: str = "sqlite" # sqlite | postgres | auto
    sqlite_path: str = "data/memory/onyx_memory.db"
    pg_url: str = "postgresql://onyx:onyx@localhost:5432/onyx_memory"
    vector_dimension: int = 384
    embedding_model: str = "fast-embed-local"
    ttl_cleanup_minutes: int = 60
    obsidian_vault_path: str = "data/obsidian_vault"


@dataclass
class ModelConfig:
    default_backend: str = "auto"
    fallback_order: List[str] = field(default_factory=lambda: [
        "lmstudio", "ollama", "vllm", "cloud", "anthropic", "gemini", "llamacpp", "transformers", "mock"
    ])
    lmstudio_base_url: str = "http://localhost:1234/v1"
    lmstudio_default_model: str = "default"
    ollama_base_url: str = "http://localhost:11434"
    ollama_default_model: str = "dolphin-llama3:latest"
    vllm_base_url: str = "http://localhost:8000/v1"
    vllm_api_key: Optional[str] = None
    vllm_default_model: str = "default"
    cloud_base_url: str = "https://api.openai.com/v1"
    cloud_api_key: Optional[str] = None
    cloud_model: str = "gpt-4o-mini"
    openrouter_api_key: Optional[str] = None
    openrouter_model: str = "openai/gpt-4o-mini"
    anthropic_api_key: Optional[str] = None
    anthropic_model: str = "claude-3-5-sonnet-latest"
    gemini_api_key: Optional[str] = None
    gemini_model: str = "gemini-2.5-flash"
    llamacpp_model_path: Optional[str] = None
    transformers_device: str = "auto"
    transformers_quantization: str = "4bit"
    context_window: int = 8000
    max_output_tokens: int = 1024
    temperature: float = 0.0
    top_p: float = 0.1
    repeat_penalty: float = 1.05


@dataclass
class DaemonConfig:
    enabled: bool = True
    scheduler_poll_seconds: int = 15
    health_check_seconds: int = 60
    memory_cleanup_minutes: int = 60
    jobs_file: str = "data/scheduler/jobs.json"


@dataclass
class ExecutionConfig:
    sandbox_root: str = "data/workspaces"
    command_timeout_seconds: int = 60
    max_output_bytes: int = 1048576
    allow_network: bool = True


@dataclass
class LearningConfig:
    datasets_dir: str = "data/learning/datasets"
    checkpoints_dir: str = "data/learning/checkpoints"
    experiments_dir: str = "data/learning/experiments"
    max_training_epochs: int = 3
    batch_size: int = 2


@dataclass
class SyncConfig:
    node_id: str = "onyx-node-primary"
    bundle_dir: str = "data/sync"
    allowed_categories: List[str] = field(default_factory=lambda: [
        "skills", "identity", "long_term_knowledge"
    ])


@dataclass
class ChannelsConfig:
    discord_enabled: bool = False
    discord_bot_token: Optional[str] = None
    discord_webhook_url: Optional[str] = None
    discord_command_prefix: str = "!onyx"
    discord_allowed_channel_ids: List[str] = field(default_factory=list)
    discord_allowed_user_ids: List[str] = field(default_factory=list)
    telegram_enabled: bool = False
    telegram_bot_token: Optional[str] = None
    telegram_allowed_chat_ids: List[str] = field(default_factory=list)
    webhook_enabled: bool = True
    outbound_webhook_url: Optional[str] = None


@dataclass
class OnyxConfig:
    project_root: Path
    identity: IdentityConfig = field(default_factory=IdentityConfig)
    server: ServerConfig = field(default_factory=ServerConfig)
    memory: MemoryConfig = field(default_factory=MemoryConfig)
    models: ModelConfig = field(default_factory=ModelConfig)
    execution: ExecutionConfig = field(default_factory=ExecutionConfig)
    learning: LearningConfig = field(default_factory=LearningConfig)
    sync: SyncConfig = field(default_factory=SyncConfig)
    channels: ChannelsConfig = field(default_factory=ChannelsConfig)
    daemon: DaemonConfig = field(default_factory=DaemonConfig)

    def ensure_directories(self) -> None:
        """Create required directories for data, workspaces, scheduler, and models."""
        dirs = [
            self.project_root / "data" / "memory",
            self.project_root / "data" / "workspaces",
            self.project_root / "data" / "learning" / "datasets",
            self.project_root / "data" / "learning" / "checkpoints",
            self.project_root / "data" / "learning" / "experiments",
            self.project_root / "data" / "sync",
            self.project_root / "data" / "cache",
            self.project_root / "data" / "scheduler",
        ]
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)


def load_config(config_path: Optional[str] = None) -> OnyxConfig:
    """Load configuration from YAML file and apply environment variable overrides."""
    # Find project root (directory containing pyproject.toml or configs/)
    current = Path(__file__).resolve().parent.parent
    root = current

    yaml_data: Dict[str, Any] = {}
    if config_path is None:
        default_file = root / "configs" / "onyx.yaml"
        if default_file.exists():
            config_path = str(default_file)

    if config_path and Path(config_path).exists():
        with open(config_path, "r", encoding="utf-8") as f:
            yaml_data = yaml.safe_load(f) or {}

    # Parse sections
    sys_data = yaml_data.get("system", {})
    id_data = sys_data.get("identity", {})
    identity = IdentityConfig(
        role=id_data.get("role", "Autonomous Personal AI Intelligence System"),
        owner=id_data.get("owner", "ISIRA Automations"),
        built_by=id_data.get("built_by", "ISIRA Automations"),
        operating_principles=id_data.get("operating_principles", IdentityConfig().operating_principles),
    )

    srv_data = yaml_data.get("server", {})
    is_cloud_env = os.getenv("ONYX_ENV", "development").lower() == "production" or bool(os.getenv("PORT"))
    default_host = "0.0.0.0" if is_cloud_env else srv_data.get("host", "127.0.0.1")
    port_env = os.getenv("ONYX_PORT") or os.getenv("PORT")
    server = ServerConfig(
        host=os.getenv("ONYX_HOST", default_host),
        port=int(port_env if port_env is not None else srv_data.get("port", 8080)),
        debug=bool(srv_data.get("debug", False)),
        require_auth=os.getenv("ONYX_REQUIRE_AUTH", "false").lower() == "true" or bool(srv_data.get("require_auth", False)),
        api_prefix=srv_data.get("api_prefix", "/api/v1"),
        auth_token=os.getenv("ONYX_AUTH_TOKEN"),
    )

    mem_data = yaml_data.get("memory", {})
    pg_url_env = os.getenv("ONYX_PG_URL") or os.getenv("DATABASE_URL")
    mem_backend_env = os.getenv("ONYX_MEMORY_BACKEND")
    if mem_backend_env:
        resolved_mem_backend = mem_backend_env
    elif pg_url_env:
        resolved_mem_backend = "postgres"
    else:
        resolved_mem_backend = mem_data.get("backend", "sqlite")

    memory = MemoryConfig(
        backend=resolved_mem_backend,
        sqlite_path=os.getenv("ONYX_SQLITE_PATH", mem_data.get("sqlite_path", "data/memory/onyx_memory.db")),
        pg_url=pg_url_env or mem_data.get("pg_url", "postgresql://onyx:onyx@localhost:5432/onyx_memory"),
        vector_dimension=int(mem_data.get("vector_dimension", 384)),
        embedding_model=mem_data.get("embedding_model", "fast-embed-local"),
        ttl_cleanup_minutes=int(mem_data.get("ttl_cleanup_minutes", 60)),
        obsidian_vault_path=mem_data.get("obsidian_vault_path", "data/obsidian_vault"),
    )

    mod_data = yaml_data.get("models", {})
    lms_data = mod_data.get("lmstudio", {})
    ollama_data = mod_data.get("ollama", {})
    vllm_data = mod_data.get("vllm", {})
    cloud_data = mod_data.get("cloud", {})
    tf_data = mod_data.get("transformers", {})
    cloud_api_key = (
        os.getenv("ONYX_CLOUD_API_KEY")
        or os.getenv("OPENAI_API_KEY")
        or os.getenv("GROQ_API_KEY")
        or os.getenv("DEEPSEEK_API_KEY")
        or os.getenv("TOGETHER_API_KEY")
        or cloud_data.get("api_key")
        or None
    )
    default_cloud_url = "https://api.openai.com/v1"
    if os.getenv("GROQ_API_KEY") and not os.getenv("OPENAI_API_KEY") and not os.getenv("ONYX_CLOUD_BASE_URL"):
        default_cloud_url = "https://api.groq.com/openai/v1"
    elif os.getenv("DEEPSEEK_API_KEY") and not os.getenv("OPENAI_API_KEY") and not os.getenv("ONYX_CLOUD_BASE_URL"):
        default_cloud_url = "https://api.deepseek.com/v1"
    elif os.getenv("TOGETHER_API_KEY") and not os.getenv("OPENAI_API_KEY") and not os.getenv("ONYX_CLOUD_BASE_URL"):
        default_cloud_url = "https://api.together.xyz/v1"

    models = ModelConfig(
        default_backend=os.getenv("ONYX_DEFAULT_MODEL_BACKEND", mod_data.get("default_backend", "auto")),
        fallback_order=mod_data.get("fallback_order", [
            "lmstudio", "ollama", "vllm", "openrouter", "cloud", "anthropic", "gemini", "llamacpp", "transformers", "mock"
        ]),
        lmstudio_base_url=os.getenv("ONYX_LMSTUDIO_BASE_URL", lms_data.get("base_url", "http://localhost:1234/v1")),
        lmstudio_default_model=os.getenv("ONYX_LMSTUDIO_MODEL", lms_data.get("default_model", "default")),
        ollama_base_url=os.getenv("ONYX_OLLAMA_BASE_URL", ollama_data.get("base_url", "http://localhost:11434")),
        ollama_default_model=os.getenv("ONYX_OLLAMA_MODEL", ollama_data.get("default_model", "dolphin-llama3:latest")),
        vllm_base_url=os.getenv("ONYX_VLLM_BASE_URL", vllm_data.get("base_url", "http://localhost:8000/v1")),
        vllm_api_key=os.getenv("ONYX_VLLM_API_KEY", vllm_data.get("api_key")),
        vllm_default_model=os.getenv("ONYX_VLLM_MODEL", vllm_data.get("default_model", "default")),
        cloud_base_url=os.getenv("ONYX_CLOUD_BASE_URL", cloud_data.get("base_url", default_cloud_url)),
        cloud_api_key=cloud_api_key,
        cloud_model=os.getenv("ONYX_CLOUD_MODEL", cloud_data.get("model", "gpt-4o-mini")),
        openrouter_api_key=os.getenv("OPENROUTER_API_KEY") or mod_data.get("openrouter", {}).get("api_key") or None,
        openrouter_model=os.getenv("ONYX_OPENROUTER_MODEL", mod_data.get("openrouter", {}).get("model", "openai/gpt-4o-mini")),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY") or mod_data.get("anthropic", {}).get("api_key") or None,
        anthropic_model=os.getenv("ONYX_ANTHROPIC_MODEL", mod_data.get("anthropic", {}).get("model", "claude-3-5-sonnet-latest")),
        gemini_api_key=os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or mod_data.get("gemini", {}).get("api_key") or None,
        gemini_model=os.getenv("ONYX_GEMINI_MODEL", mod_data.get("gemini", {}).get("model", "gemini-2.5-flash")),
        llamacpp_model_path=os.getenv("ONYX_LLAMACPP_MODEL_PATH", mod_data.get("llamacpp", {}).get("model_path")),
        transformers_device=tf_data.get("device", "auto"),
        transformers_quantization=tf_data.get("quantization", "4bit"),
        context_window=min(8000, int(mod_data.get("context_window", 8000))),
        max_output_tokens=int(os.getenv("ONYX_MAX_OUTPUT_TOKENS", mod_data.get("max_output_tokens", 1024))),
        temperature=min(0.1, max(0.0, float(mod_data.get("temperature", 0.0)))),
        top_p=min(0.1, max(0.0, float(mod_data.get("top_p", 0.1)))),
        repeat_penalty=float(mod_data.get("repeat_penalty", 1.05)),
    )

    # Honour an explicit `onyx models use` selection unless env vars override it.
    if not os.getenv("ONYX_DEFAULT_MODEL_BACKEND") and not os.getenv("ONYX_OLLAMA_MODEL"):
        try:
            from onyx.models.catalog import read_selection

            selection = read_selection()
        except Exception:
            selection = None
        if selection:
            if selection.get("backend"):
                models.default_backend = str(selection["backend"])
            if selection.get("ollama_tag"):
                models.ollama_default_model = str(selection["ollama_tag"])

    exec_data = yaml_data.get("execution", {})
    allow_net_env = os.getenv("ONYX_ALLOW_NETWORK")
    execution = ExecutionConfig(
        sandbox_root=os.getenv("ONYX_SANDBOX_ROOT", exec_data.get("sandbox_root", "data/workspaces")),
        command_timeout_seconds=int(exec_data.get("command_timeout_seconds", 60)),
        max_output_bytes=int(exec_data.get("max_output_bytes", 1048576)),
        allow_network=(allow_net_env.lower() == "true") if allow_net_env is not None else bool(exec_data.get("allow_network", True)),
    )

    lrn_data = yaml_data.get("learning", {})
    learning = LearningConfig(
        datasets_dir=lrn_data.get("datasets_dir", "data/learning/datasets"),
        checkpoints_dir=lrn_data.get("checkpoints_dir", "data/learning/checkpoints"),
        experiments_dir=lrn_data.get("experiments_dir", "data/learning/experiments"),
        max_training_epochs=int(lrn_data.get("max_training_epochs", 3)),
        batch_size=int(lrn_data.get("batch_size", 2)),
    )

    syn_data = yaml_data.get("sync", {})
    sync = SyncConfig(
        node_id=syn_data.get("node_id", "onyx-node-primary"),
        bundle_dir=syn_data.get("bundle_dir", "data/sync"),
        allowed_categories=syn_data.get("allowed_categories", ["skills", "identity", "long_term_knowledge"]),
    )

    ch_data = yaml_data.get("channels", {})
    dc_data = ch_data.get("discord", {})
    tg_data = ch_data.get("telegram", {})
    wh_data = ch_data.get("webhook", {})
    dc_token = os.getenv("ONYX_DISCORD_BOT_TOKEN") or dc_data.get("bot_token") or None
    dc_webhook = os.getenv("ONYX_DISCORD_WEBHOOK_URL") or dc_data.get("webhook_url") or None
    tg_token = os.getenv("ONYX_TELEGRAM_BOT_TOKEN") or tg_data.get("bot_token") or None
    out_webhook = os.getenv("ONYX_OUTBOUND_WEBHOOK_URL") or wh_data.get("outbound_url") or None

    channels = ChannelsConfig(
        discord_enabled=bool(dc_data.get("enabled", False) or dc_token),
        discord_bot_token=dc_token,
        discord_webhook_url=dc_webhook,
        discord_command_prefix=dc_data.get("command_prefix", "!onyx"),
        discord_allowed_channel_ids=[str(x) for x in dc_data.get("allowed_channel_ids", [])],
        discord_allowed_user_ids=[str(x) for x in dc_data.get("allowed_user_ids", [])],
        telegram_enabled=bool(tg_data.get("enabled", False) or tg_token),
        telegram_bot_token=tg_token,
        telegram_allowed_chat_ids=[str(x) for x in tg_data.get("allowed_chat_ids", [])],
        webhook_enabled=bool(wh_data.get("enabled", True)),
        outbound_webhook_url=out_webhook,
    )

    daemon_data = yaml_data.get("daemon", {})
    daemon_enabled_env = os.getenv("ONYX_DAEMON_ENABLED")
    daemon = DaemonConfig(
        enabled=(daemon_enabled_env.lower() == "true") if daemon_enabled_env is not None else bool(daemon_data.get("enabled", True)),
        scheduler_poll_seconds=int(os.getenv("ONYX_SCHEDULER_POLL_SECONDS", daemon_data.get("scheduler_poll_seconds", 15))),
        health_check_seconds=int(os.getenv("ONYX_HEALTH_CHECK_SECONDS", daemon_data.get("health_check_seconds", 60))),
        memory_cleanup_minutes=int(daemon_data.get("memory_cleanup_minutes", memory.ttl_cleanup_minutes)),
        jobs_file=os.getenv("ONYX_JOBS_FILE", daemon_data.get("jobs_file", "data/scheduler/jobs.json")),
    )

    config = OnyxConfig(
        project_root=root,
        identity=identity,
        server=server,
        memory=memory,
        models=models,
        execution=execution,
        learning=learning,
        sync=sync,
        channels=channels,
        daemon=daemon,
    )
    config.ensure_directories()
    return config
