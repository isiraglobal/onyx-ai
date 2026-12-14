"""Quick, tier-aware self-training on the data already inside the ONYX repo.

The goal is a fast feedback loop: pick a model size from the shipped catalog,
point the trainer at local documents, and get a LoRA adapter in minutes instead
of hours. Hyperparameters come from the model tier, the wall-clock budget is
enforced, and nothing is ever marked as "trained" unless the optimizer actually
ran.
"""

from dataclasses import dataclass, field, asdict
import json
import os
from pathlib import Path
import re
import time
import zipfile
from typing import Any, Callable, Dict, List, Optional, Tuple

from onyx.learning.dataset import DatasetBuilder, TrainingExample
from onyx.learning.finetune import CheckpointManager
from onyx.models.catalog import ModelOption, get_model
from onyx.models.detector import detect_hardware

DEFAULT_DATA_SOURCES = [
    "Training Data",
    "data/learning/extracted_books",
    "qla-ai-architecture.md",
    "qla-implementation-guide.md",
    "qla-quick-reference.md",
]

TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".rst", ".csv"}
DOC_SUFFIXES = {".pdf", ".docx"}
SKIP_DIR_NAMES = {".git", ".venv", "__pycache__", "node_modules", ".pytest_cache"}

SUMMARY_INSTRUCTION = (
    "Using the ONYX source material below, rewrite the passage as actionable doctrine. "
    "Preserve every name, number, step, and rule exactly."
)


# ---------------------------------------------------------------------------
# Text extraction (stdlib-first so training works without extra dependencies)
# ---------------------------------------------------------------------------


def _read_docx(path: Path) -> str:
    """Extract paragraph text from a .docx file without python-docx."""
    with zipfile.ZipFile(path) as archive:
        xml = archive.read("word/document.xml").decode("utf-8", errors="ignore")
    xml = xml.replace("</w:p>", "\n")
    text = re.sub(r"<[^>]+>", "", xml)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _read_pdf(path: Path, max_pages: int = 40) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        return ""
    try:
        reader = PdfReader(str(path))
        pages = reader.pages[: max(1, max_pages)]
        return "\n\n".join((page.extract_text() or "").strip() for page in pages)
    except Exception:
        return ""


def extract_document_text(path: Path, max_pages: int = 40) -> str:
    """Best-effort text extraction for supported local document types."""
    suffix = path.suffix.lower()
    try:
        if suffix == ".pdf":
            return _read_pdf(path, max_pages=max_pages)
        if suffix == ".docx":
            return _read_docx(path)
        if suffix in TEXT_SUFFIXES or suffix == "":
            return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""
    return ""


def chunk_text(text: str, chunk_size: int = 1200, overlap: int = 100) -> List[str]:
    """Split text into overlapping, paragraph-aligned chunks."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: List[str] = []
    buffer: List[str] = []
    length = 0

    for para in paragraphs:
        if length + len(para) > chunk_size and buffer:
            chunks.append("\n\n".join(buffer))
            tail = buffer[-1] if len(buffer[-1]) <= overlap else ""
            buffer = [tail] if tail else []
            length = len(tail)
        buffer.append(para)
        length += len(para)

    if buffer:
        chunks.append("\n\n".join(buffer))
    return [c for c in chunks if len(c.strip()) >= 120]


def _iter_files(source: Path) -> List[Path]:
    if source.is_file():
        return [source] if source.suffix.lower() in (TEXT_SUFFIXES | DOC_SUFFIXES) else []
    files: List[Path] = []
    for root, dirs, names in os.walk(source):
        dirs[:] = [d for d in dirs if d not in SKIP_DIR_NAMES]
        for name in names:
            candidate = Path(root) / name
            if candidate.suffix.lower() in (TEXT_SUFFIXES | DOC_SUFFIXES):
                files.append(candidate)
    return sorted(files)


def build_examples_from_corpus(
    sources: List[str],
    max_examples: int = 400,
    max_chars_per_doc: int = 24000,
    max_pages_per_pdf: int = 40,
) -> Tuple[List[TrainingExample], List[Dict[str, Any]]]:
    """Turn local documents into supervised rewrite/apply examples."""
    examples: List[TrainingExample] = []
    report: List[Dict[str, Any]] = []

    for source in sources:
        path = Path(source)
        if not path.exists():
            continue
        files = _iter_files(path)
        chunks_for_source = 0
        for file_path in files:
            if len(examples) >= max_examples:
                break
            text = extract_document_text(file_path, max_pages=max_pages_per_pdf)
            if not text:
                continue
            text = text[:max_chars_per_doc]
            for chunk in chunk_text(text):
                if len(examples) >= max_examples:
                    break
                examples.append(
                    TrainingExample(
                        instruction=SUMMARY_INSTRUCTION,
                        output=chunk,
                        input=f"Source: {file_path.name}",
                        source=f"corpus:{file_path.name}",
                    )
                )
                chunks_for_source += 1
        if chunks_for_source:
            report.append({"source": str(path), "chunks": chunks_for_source, "files": len(files)})

    return examples, report


def load_curated_examples(datasets_dir: str, max_examples: int = 400) -> List[TrainingExample]:
    """Load previously generated chatml/alpaca/sharegpt datasets."""
    root = Path(datasets_dir)
    if not root.exists():
        return []

    examples: List[TrainingExample] = []
    for jsonl in sorted(root.glob("*/*.jsonl")):
        if len(examples) >= max_examples:
            break
        try:
            lines = jsonl.read_text(encoding="utf-8", errors="ignore").splitlines()
        except Exception:
            continue
        for line in lines:
            if len(examples) >= max_examples:
                break
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "messages" in row:
                messages = row["messages"]
                user = next((m.get("content", "") for m in messages if m.get("role") == "user"), "")
                assistant = next((m.get("content", "") for m in messages if m.get("role") == "assistant"), "")
                if user and assistant:
                    examples.append(TrainingExample(instruction=user, output=assistant, source=f"dataset:{jsonl.parent.name}"))
            elif "conversations" in row:
                convs = row["conversations"]
                user = next((c.get("value", "") for c in convs if c.get("from") == "human"), "")
                assistant = next((c.get("value", "") for c in convs if c.get("from") == "gpt"), "")
                if user and assistant:
                    examples.append(TrainingExample(instruction=user, output=assistant, source=f"dataset:{jsonl.parent.name}"))
            elif row.get("instruction") and row.get("output"):
                examples.append(
                    TrainingExample(
                        instruction=row["instruction"],
                        input=row.get("input", ""),
                        output=row["output"],
                        source=f"dataset:{jsonl.parent.name}",
                    )
                )
    return examples


# ---------------------------------------------------------------------------
# Plan + execution
# ---------------------------------------------------------------------------


@dataclass
class QuickTrainPlan:
    model_id: str
    base_model: str
    dataset_name: str
    train_file: str
    val_file: str
    train_count: int
    val_count: int
    epochs: int
    batch_size: int
    max_seq_len: int
    lora_r: int
    lora_alpha: int
    learning_rate: float
    max_steps: int
    minutes: int
    device: str
    data_report: List[Dict[str, Any]] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _pick_device(requested: str = "auto") -> str:
    if requested and requested != "auto":
        return requested
    hw = detect_hardware()
    if hw.has_cuda:
        return "cuda"
    if hw.has_mps:
        return "mps"
    return "cpu"


def build_quick_dataset(
    model_id: str,
    data_sources: Optional[List[str]] = None,
    datasets_dir: str = "data/learning/datasets",
    max_examples: int = 400,
    include_curated: bool = True,
) -> Dict[str, Any]:
    """Build (or reuse) a compact SFT dataset from local ONYX material."""
    sources = data_sources or DEFAULT_DATA_SOURCES
    corpus_examples, report = build_examples_from_corpus(sources, max_examples=max_examples)

    curated: List[TrainingExample] = []
    if include_curated:
        curated = load_curated_examples(datasets_dir, max_examples=max(40, max_examples // 2))

    examples = curated + corpus_examples
    if not examples:
        raise RuntimeError(
            "No training data found. Add documents to 'Training Data/' or run a dataset "
            "generator first (scripts/generate_writing_dataset.py)."
        )

    builder = DatasetBuilder(output_dir=datasets_dir)
    meta = builder.create_dataset(
        name=f"quick_{model_id.replace('.', '_')}",
        examples=examples,
        format_type="chatml",
        val_split=0.1,
    )
    meta["sources"] = report
    meta["curated_examples"] = len(curated)
    meta["corpus_examples"] = len(corpus_examples)
    return meta


def plan_quick_train(
    model_id: str,
    data_sources: Optional[List[str]] = None,
    datasets_dir: str = "data/learning/datasets",
    epochs: Optional[int] = None,
    max_steps: Optional[int] = None,
    minutes: Optional[int] = None,
    device: str = "auto",
    max_examples: int = 400,
) -> QuickTrainPlan:
    """Resolve the model tier, build the dataset, and return a concrete plan."""
    model = get_model(model_id)
    defaults = dict(model.quick_train or {})
    dataset = build_quick_dataset(
        model_id=model.id,
        data_sources=data_sources,
        datasets_dir=datasets_dir,
        max_examples=max_examples,
    )

    hw = detect_hardware()
    warnings: List[str] = []
    batch_size = int(defaults.get("batch_size", 1))
    max_seq_len = int(defaults.get("max_seq_len", 512))

    if not hw.has_cuda and not hw.has_mps:
        batch_size = 1
        max_seq_len = min(max_seq_len, 384)
        warnings.append("CPU-only host: batch size forced to 1 and sequence length capped at 384.")

    if model.train_ram_gb > hw.ram_gb:
        warnings.append(
            f"{model.id} recommends {model.train_ram_gb:g} GB RAM for training; "
            f"this host reports {hw.ram_gb:g} GB. Expect swapping or failure."
        )

    plan = QuickTrainPlan(
        model_id=model.id,
        base_model=model.hf_repo or "",
        dataset_name=dataset["name"],
        train_file=dataset["train_file"],
        val_file=dataset["val_file"],
        train_count=dataset["train_count"],
        val_count=dataset["val_count"],
        epochs=int(epochs if epochs is not None else defaults.get("epochs", 2)),
        batch_size=batch_size,
        max_seq_len=max_seq_len,
        lora_r=int(defaults.get("lora_r", 8)),
        lora_alpha=int(defaults.get("lora_alpha", 16)),
        learning_rate=2e-4,
        max_steps=int(max_steps if max_steps is not None else defaults.get("max_steps", 50)),
        minutes=int(minutes if minutes is not None else defaults.get("minutes", 15)),
        device=_pick_device(device),
        data_report=dataset.get("sources", []),
        warnings=warnings,
    )
    return plan


def _missing_training_deps() -> List[str]:
    missing = []
    for module in ("torch", "transformers", "peft", "accelerate"):
        try:
            __import__(module)
        except ImportError:
            missing.append(module)
    return missing


def _as_id_list(encoded: Any) -> List[int]:
    """Normalize apply_chat_template output across transformers versions."""
    if hasattr(encoded, "input_ids"):
        encoded = encoded.input_ids
    if isinstance(encoded, dict):
        encoded = encoded.get("input_ids", [])
    if encoded and isinstance(encoded[0], list):
        encoded = encoded[0]
    return list(encoded)


def _encode_example(example: Dict[str, Any], tokenizer: Any, max_len: int) -> Tuple[List[int], List[int]]:
    messages = example.get("messages") or []
    user = next((m.get("content", "") for m in messages if m.get("role") == "user"), "")
    assistant = next((m.get("content", "") for m in messages if m.get("role") == "assistant"), "")

    if getattr(tokenizer, "chat_template", None):
        prompt_ids = _as_id_list(
            tokenizer.apply_chat_template(
                [{"role": "user", "content": user}],
                tokenize=True,
                add_generation_prompt=True,
            )
        )
        full_ids = _as_id_list(
            tokenizer.apply_chat_template(
                [{"role": "user", "content": user}, {"role": "assistant", "content": assistant}],
                tokenize=True,
            )
        )
    else:
        prompt = f"### Instruction:\n{user}\n\n### Response:\n"
        prompt_ids = tokenizer(prompt, add_special_tokens=False).input_ids
        full_ids = tokenizer(prompt + assistant, add_special_tokens=False).input_ids
        eos = tokenizer.eos_token_id
        if eos is not None:
            full_ids = full_ids + [eos]

    full_ids = full_ids[:max_len]
    labels = list(full_ids)
    for i in range(min(len(prompt_ids), len(labels))):
        labels[i] = -100
    if all(label == -100 for label in labels) and labels:
        labels[-1] = full_ids[-1]
    return full_ids, labels


def _collate(batch: List[Tuple[List[int], List[int]]], pad_id: int) -> Dict[str, Any]:
    import torch

    width = max(len(ids) for ids, _ in batch)
    input_ids, labels, attention = [], [], []
    for ids, lbl in batch:
        pad = width - len(ids)
        input_ids.append(ids + [pad_id] * pad)
        labels.append(lbl + [-100] * pad)
        attention.append([1] * len(ids) + [0] * pad)
    return {
        "input_ids": torch.tensor(input_ids, dtype=torch.long),
        "labels": torch.tensor(labels, dtype=torch.long),
        "attention_mask": torch.tensor(attention, dtype=torch.long),
    }


def _train_lora(plan: QuickTrainPlan, progress: Optional[Callable[[str], None]] = None) -> Dict[str, Any]:
    """Run a real LoRA fine-tune with a hard wall-clock budget."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import LoraConfig, get_peft_model

    def log(message: str) -> None:
        if progress:
            progress(message)

    rows = [json.loads(line) for line in Path(plan.train_file).read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        raise RuntimeError(f"Training file is empty: {plan.train_file}")

    device = plan.device
    dtype = torch.bfloat16 if device == "cuda" else torch.float32

    log(f"Loading base model {plan.base_model} on {device}...")
    tokenizer = AutoTokenizer.from_pretrained(plan.base_model)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    model = AutoModelForCausalLM.from_pretrained(
        plan.base_model,
        torch_dtype=dtype,
        low_cpu_mem_usage=True,
    )
    model.to(device)

    target_names = {"q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"}
    present = {name.split(".")[-1] for name, _ in model.named_modules()}
    targets = sorted(target_names & present)
    if not targets:
        raise RuntimeError("Could not detect LoRA target modules for this architecture.")

    model = get_peft_model(
        model,
        LoraConfig(
            r=plan.lora_r,
            lora_alpha=plan.lora_alpha,
            lora_dropout=0.05,
            bias="none",
            task_type="CAUSAL_LM",
            target_modules=targets,
        ),
    )
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)

    encoded = [_encode_example(row, tokenizer, plan.max_seq_len) for row in rows]
    encoded = [pair for pair in encoded if len(pair[0]) > 4]
    if not encoded:
        raise RuntimeError("Every training example was empty after tokenization.")

    optimizer = torch.optim.AdamW(
        [p for p in model.parameters() if p.requires_grad],
        lr=plan.learning_rate,
    )
    pad_id = tokenizer.pad_token_id or 0
    deadline = time.time() + plan.minutes * 60
    losses: List[float] = []
    steps = 0
    stopped_by = "max_steps"

    model.train()
    for epoch in range(1, plan.epochs + 1):
        batch_buffer: List[Tuple[List[int], List[int]]] = []
        for pair in encoded:
            batch_buffer.append(pair)
            if len(batch_buffer) < plan.batch_size:
                continue
            batch = _collate(batch_buffer, pad_id)
            batch_buffer = []
            batch = {k: v.to(device) for k, v in batch.items()}
            output = model(**batch)
            loss = output.loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(
                [p for p in model.parameters() if p.requires_grad], 1.0
            )
            optimizer.step()
            optimizer.zero_grad(set_to_none=True)

            losses.append(float(loss.detach().cpu()))
            steps += 1
            if steps % 5 == 0 or steps == 1:
                log(f"epoch {epoch} | step {steps} | loss {losses[-1]:.4f}")

            if steps >= plan.max_steps:
                stopped_by = "max_steps"
                break
            if time.time() >= deadline:
                stopped_by = "time_budget"
                break
        if steps >= plan.max_steps or time.time() >= deadline:
            break

    ckpt_id = f"ckpt_{plan.model_id}_{int(time.time())}"
    ckpt_dir = Path("data/learning/checkpoints") / ckpt_id
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    log(f"Saving LoRA adapter to {ckpt_dir}...")
    model.save_pretrained(str(ckpt_dir))
    tokenizer.save_pretrained(str(ckpt_dir))

    report = {
        "checkpoint_id": ckpt_id,
        "model_id": plan.model_id,
        "base_model": plan.base_model,
        "device": device,
        "trainable_parameters": trainable,
        "lora_target_modules": targets,
        "steps": steps,
        "epochs_requested": plan.epochs,
        "stopped_by": stopped_by,
        "final_loss": round(losses[-1], 6) if losses else None,
        "first_loss": round(losses[0], 6) if losses else None,
        "loss_curve": [round(x, 6) for x in losses],
        "train_examples": len(encoded),
        "minutes_budget": plan.minutes,
        "duration_seconds": round(plan.minutes * 60 - max(0.0, deadline - time.time()), 2),
        "dataset": plan.dataset_name,
        "created_at": time.time(),
        "real_training": True,
    }
    (ckpt_dir / "training_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (ckpt_dir / "training_config.json").write_text(json.dumps(plan.to_dict(), indent=2), encoding="utf-8")

    CheckpointManager().register_checkpoint(
        checkpoint_id=ckpt_id,
        base_model=plan.base_model,
        path=str(ckpt_dir),
        loss=report["final_loss"] or 0.0,
        benchmark_score=0.0,
        metadata=report,
    )
    return report


def run_quick_train(
    plan: QuickTrainPlan,
    dry_run: bool = False,
    progress: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """Execute (or preview) the quick training plan. Never fakes a checkpoint."""
    if dry_run:
        return {
            "status": "planned",
            "plan": plan.to_dict(),
            "missing_dependencies": _missing_training_deps(),
            "message": "Dry run only - no training executed and no checkpoint registered.",
        }

    missing = _missing_training_deps()
    if missing:
        return {
            "status": "blocked",
            "missing_dependencies": missing,
            "install": "pip install onyx-ai[train]",
            "message": "Training libraries are missing; nothing was trained or registered.",
        }

    report = _train_lora(plan, progress=progress)
    return {"status": "trained", "report": report}
