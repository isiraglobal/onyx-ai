"""Curated model catalog: size tiers, hardware requirements, and download planning.

The catalog ships inside the ``onyx-ai`` package (``onyx/models/model_catalog.json``)
so every install exposes the same set of downloadable model sizes, their
hardware requirements, and tier-specific quick-training defaults.
"""

from dataclasses import dataclass, field, asdict
from functools import lru_cache
import json
from pathlib import Path
import time
from typing import Any, Dict, List, Optional

from onyx.models.detector import HardwareProfile

CATALOG_FILE = Path(__file__).with_name("model_catalog.json")


@dataclass(frozen=True)
class ModelOption:
    id: str
    name: str
    tier: str
    family: str
    params_b: float
    license: str
    gated: bool
    context_window: int
    ollama_tag: Optional[str]
    hf_repo: Optional[str]
    download_gb: float
    disk_gb: float
    ram_gb: float
    vram_gb: float
    train_ram_gb: float
    train_vram_gb: float
    speed_class: str
    quality: int
    best_for: List[str] = field(default_factory=list)
    notes: str = ""
    quick_train: Dict[str, Any] = field(default_factory=dict)
    tier_label: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@lru_cache(maxsize=1)
def _load_raw() -> Dict[str, Any]:
    with open(CATALOG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def catalog_version() -> str:
    raw = _load_raw()
    return str(raw.get("updated", "unknown"))


def list_tiers() -> List[Dict[str, Any]]:
    """Return tier metadata in display order."""
    return list(_load_raw().get("tiers", []))


def default_tier() -> str:
    return str(_load_raw().get("default_tier", "core"))


def list_models(tier: Optional[str] = None) -> List[ModelOption]:
    """Return catalog models, optionally filtered by tier id."""
    raw = _load_raw()
    tier_labels = {t["id"]: t.get("label", t["id"]) for t in raw.get("tiers", [])}
    tier_order = {t["id"]: i for i, t in enumerate(raw.get("tiers", []))}
    options = []
    for item in raw.get("models", []):
        if tier and item.get("tier") != tier:
            continue
        option = ModelOption(**item, tier_label=tier_labels.get(item.get("tier"), item.get("tier", "")))
        options.append(option)
    options.sort(key=lambda m: (tier_order.get(m.tier, 99), m.params_b))
    return options


def get_model(identifier: str) -> ModelOption:
    """Resolve a model by id, tier name, Ollama tag, or HuggingFace repo id."""
    key = identifier.strip().lower()
    models = list_models()
    for m in models:
        if key in (m.id.lower(), m.name.lower()):
            return m
        if m.ollama_tag and key == m.ollama_tag.lower():
            return m
        if m.hf_repo and key == m.hf_repo.lower():
            return m

    # Fall back to the first model in a named tier (e.g. "pro" -> apex-pro)
    for m in models:
        if key == m.tier.lower():
            return m

    known = ", ".join(m.id for m in models)
    raise KeyError(f"Unknown model '{identifier}'. Available options: {known}")


def _device_budget(hw: HardwareProfile) -> Dict[str, Any]:
    """Describe usable inference memory for a hardware profile."""
    discrete_gpu = bool(hw.has_cuda and hw.cuda_vram_gb)
    unified = bool(hw.apple_silicon or hw.has_mps)
    return {
        "ram_gb": float(hw.ram_gb or 0.0),
        "vram_gb": float(hw.cuda_vram_gb or 0.0) if discrete_gpu else 0.0,
        "unified": unified,
        "discrete_gpu": discrete_gpu,
        "disk_free_gb": float(hw.disk_free_gb or 0.0),
    }


def evaluate_fit(model: ModelOption, hw: HardwareProfile) -> Dict[str, Any]:
    """Check whether a model can run (and train) on the given hardware."""
    budget = _device_budget(hw)
    reasons: List[str] = []

    if budget["ram_gb"] < model.ram_gb:
        reasons.append(f"needs {model.ram_gb:g} GB RAM (have {budget['ram_gb']:g} GB)")
    if budget["discrete_gpu"] and model.vram_gb > 0 and budget["vram_gb"] < model.vram_gb:
        reasons.append(f"needs {model.vram_gb:g} GB VRAM (have {budget['vram_gb']:g} GB)")
    if budget["disk_free_gb"] < model.disk_gb:
        reasons.append(f"needs {model.disk_gb:g} GB free disk (have {budget['disk_free_gb']:g} GB)")

    can_train = (
        budget["ram_gb"] >= model.train_ram_gb
        and (not budget["discrete_gpu"] or budget["vram_gb"] >= model.train_vram_gb or model.train_vram_gb == 0)
    )

    ram_headroom = budget["ram_gb"] - model.ram_gb
    return {
        "model_id": model.id,
        "eligible": len(reasons) == 0,
        "reasons": reasons,
        "can_train": can_train,
        "ram_headroom_gb": round(ram_headroom, 2),
    }


def recommend_models(
    hw: Optional[HardwareProfile] = None,
    limit: int = 3,
    training: bool = False,
) -> List[Dict[str, Any]]:
    """Rank catalog models for the host hardware, best fit first.

    Picks the highest-quality model that fits with comfortable headroom; falls
    back to the smallest model when nothing fits so the user still gets a path.
    """
    if hw is None:
        from onyx.models.detector import detect_hardware

        hw = detect_hardware()

    evaluated = []
    for model in list_models():
        fit = evaluate_fit(model, hw)
        if training and not fit["can_train"]:
            continue
        evaluated.append((model, fit))

    if not evaluated:
        # Nothing fits for the requested mode; surface the smallest option.
        smallest = list_models()[0]
        fit = evaluate_fit(smallest, hw)
        return [{
            "model": smallest.to_dict(),
            "fit": fit,
            "recommended": True,
            "verdict": "below_minimum",
        }]

    fitting = [(m, f) for m, f in evaluated if f["eligible"]]
    if not fitting:
        fitting = [(m, f) for m, f in evaluated if not f["eligible"]]
        # pick the least demanding one
        fitting.sort(key=lambda pair: (pair[0].ram_gb, pair[0].params_b))
        model, fit = fitting[0]
        return [{
            "model": model.to_dict(),
            "fit": fit,
            "recommended": True,
            "verdict": "below_minimum",
        }]

    def _score(pair):
        model, fit = pair
        # Prefer higher quality; break ties with more RAM headroom.
        comfortable = 1 if fit["ram_headroom_gb"] >= max(2.0, model.ram_gb * 0.25) else 0
        return (model.quality, comfortable, fit["ram_headroom_gb"], -model.params_b)

    fitting.sort(key=_score, reverse=True)
    results = []
    for idx, (model, fit) in enumerate(fitting[:limit]):
        results.append({
            "model": model.to_dict(),
            "fit": fit,
            "recommended": idx == 0,
            "verdict": "recommended" if idx == 0 else "also_fits",
        })
    return results


def project_root() -> Path:
    """Locate the ONYX project root for runtime state files."""
    cwd = Path.cwd().resolve()
    for parent in (cwd, *cwd.parents):
        if (parent / "configs" / "onyx.yaml").exists():
            return parent
    return Path(__file__).resolve().parents[2]


def selection_path() -> Path:
    return project_root() / "data" / "models" / "active_model.json"


def read_selection() -> Optional[Dict[str, Any]]:
    path = selection_path()
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def write_selection(model: ModelOption, backend: Optional[str] = None) -> Path:
    """Persist the user's model choice so the runtime picks it up."""
    chosen_backend = backend or ("ollama" if model.ollama_tag else "transformers")
    path = selection_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "model_id": model.id,
                "name": model.name,
                "tier": model.tier,
                "backend": chosen_backend,
                "ollama_tag": model.ollama_tag,
                "hf_repo": model.hf_repo,
                "ram_gb": model.ram_gb,
                "vram_gb": model.vram_gb,
                "selected_at": time.time(),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return path


def clear_selection() -> bool:
    path = selection_path()
    if path.exists():
        path.unlink()
        return True
    return False


def download_plan(model: ModelOption, backend: str = "auto") -> Dict[str, Any]:
    """Return the concrete download instructions for a model option."""
    backend = (backend or "auto").lower()
    if backend == "auto":
        backend = "ollama" if model.ollama_tag else "hf"

    if backend == "ollama":
        if not model.ollama_tag:
            raise ValueError(f"{model.id} has no Ollama tag; use --backend hf")
        return {
            "backend": "ollama",
            "model_id": model.id,
            "command": ["ollama", "pull", model.ollama_tag],
            "display": f"ollama pull {model.ollama_tag}",
            "estimated_download_gb": model.download_gb,
            "notes": "Requires the Ollama runtime (https://ollama.com/download).",
        }

    if backend in ("hf", "huggingface", "transformers"):
        if not model.hf_repo:
            raise ValueError(f"{model.id} has no HuggingFace repo; use --backend ollama")
        note = "Requires `pip install onyx-ai[download]` (huggingface_hub)."
        if model.gated:
            note += " This repo is gated: accept its license on HuggingFace and set HF_TOKEN."
        return {
            "backend": "hf",
            "model_id": model.id,
            "command": [
                "python", "-c",
                f"from huggingface_hub import snapshot_download; snapshot_download('{model.hf_repo}')",
            ],
            "display": f"snapshot_download('{model.hf_repo}')",
            "estimated_download_gb": model.download_gb,
            "notes": note,
        }

    raise ValueError(f"Unsupported backend '{backend}'. Use ollama or hf.")
