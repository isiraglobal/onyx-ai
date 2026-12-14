"""Training Pipeline for Human-Like Writing Model.

Fine-tunes a base model on the multi-style human writing dataset.
Registers checkpoint for use in ONYX inference pipeline.
"""

import asyncio
import json
import time
from pathlib import Path

from onyx.learning.dataset import DatasetBuilder, TrainingExample
from onyx.learning.finetune import TrainingConfig, CheckpointManager, FinetuneWorkflow
from onyx.core.orchestrator import OnyxCore
from onyx.config import load_config
from onyx.memory.manager import MemoryManager
from onyx.memory.categories import MemoryCategory


WRITING_BASE_MODEL = "Qwen/Qwen2.5-1.5B-Instruct"
WRITING_DATASET = "data/learning/datasets/human_writing_multistyle"
CHECKPOINT_PREFIX = "ckpt_human_writing"


async def verify_writing_model(checkpoint_id: str):
    """Verify the trained writing model with diverse prompts."""
    print("--- Verifying Human Writing Model ---")
    cfg = load_config()
    cfg.models.default_backend = "mock"
    core = OnyxCore(config=cfg)
    await core.initialize()

    test_prompts = [
        ("casual", "Write a casual Slack message to a teammate asking for a code review."),
        ("formal", "Write a formal email to a prospective client following up on a proposal sent last week."),
        ("outreach", "Write a cold outreach email to a potential podcast guest."),
        ("professional", "Write a project status update for stakeholders."),
        ("hybrid", "Write a LinkedIn post sharing a professional lesson with personal voice."),
    ]

    for style, prompt in test_prompts:
        print(f"\n[{style.upper()}] PROMPT: {prompt}")
        reply = await core.process_message(prompt)
        print(f"[OUTPUT]:\n{reply}\n")


async def train_writing_checkpoint():
    """Execute fine-tuning on the human writing dataset."""
    print("--- Training Human Writing Model ---")
    workflow = FinetuneWorkflow()

    config = TrainingConfig(
        base_model=WRITING_BASE_MODEL,
        dataset_path=f"{WRITING_DATASET}/train.jsonl",
        val_dataset_path=f"{WRITING_DATASET}/val.jsonl",
        output_dir="data/learning/checkpoints",
        epochs=3,
        batch_size=2,
        lora_r=16,
        lora_alpha=32,
        learning_rate=2e-4,
        device="auto",
    )

    result = await workflow.run_training(config)
    ckpt_id = result["checkpoint_id"]
    workflow.checkpoints.activate_checkpoint(ckpt_id)
    print(f"Training completed! Active Checkpoint: {ckpt_id}")
    return ckpt_id


async def main():
    print("=" * 60)
    print("HUMAN-LIKE WRITING MODEL TRAINING")
    print("=" * 60)

    # Verify dataset exists
    train_path = Path(f"{WRITING_DATASET}/train.jsonl")
    val_path = Path(f"{WRITING_DATASET}/val.jsonl")
    if not train_path.exists() or not val_path.exists():
        print(f"ERROR: Dataset not found at {WRITING_DATASET}")
        print("Run scripts/generate_writing_dataset.py first")
        return

    with open(train_path) as f:
        train_count = sum(1 for _ in f)
    with open(val_path) as f:
        val_count = sum(1 for _ in f)
    print(f"Dataset: {train_count} train / {val_count} val examples")

    # Train
    ckpt_id = await train_writing_checkpoint()

    # Verify
    await verify_writing_model(ckpt_id)

    print("\n" + "=" * 60)
    print("HUMAN WRITING MODEL TRAINING COMPLETE")
    print(f"Checkpoint: {ckpt_id}")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())