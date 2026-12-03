#!/usr/bin/env python3
"""Kaggle Free T4 (16 GB VRAM) QLoRA fine-tuning script for ONYX.

Run this on Kaggle (GPU T4 x2 or T4 x1, ~15-30 min per run):
  pip install -q transformers peft bitsandbytes accelerate datasets
  python3 scripts/kaggle_train_t4.py --base-model Qwen/Qwen2.5-7B-Instruct
"""

import argparse
import json
from pathlib import Path
import sys
from typing import List, Dict


def load_or_build_dataset(dataset_path: Path) -> List[Dict[str, str]]:
    """Load JSONL training examples or fall back to built-in QLA/HTC doctrine pairs."""
    if dataset_path.exists():
        rows = []
        for line in dataset_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                rows.append(json.loads(line))
        if rows:
            return rows

    try:
        from onyx.learning.train_books_pipeline import build_expert_sales_and_qla_dataset
        examples = build_expert_sales_and_qla_dataset()
        return [
            {"instruction": ex.instruction, "input": ex.input, "output": ex.output}
            for ex in examples
        ]
    except ImportError:
        return [
            {
                "instruction": "What is Onyx's core execution rule?",
                "input": "ICM + Zero-Hallucination Lock",
                "output": "Cite exact file paths, fail closed with MISSING_INPUT, and pass ## Check before writing output/.",
            }
        ]


def format_chat_text(row: Dict[str, str]) -> str:
    sys_msg = (
        "You are ONYX, a deterministic, file-grounded AI intelligence system "
        "built by ISIRA Automations, grounded in QLA and High Ticket Closing."
    )
    user_msg = row["instruction"]
    if row.get("input"):
        user_msg = f"{user_msg}\nContext: {row['input']}"
    return (
        f"<|im_start|>system\n{sys_msg}<|im_end|>\n"
        f"<|im_start|>user\n{user_msg}<|im_end|>\n"
        f"<|im_start|>assistant\n{row['output']}<|im_end|>"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Train ONYX QLoRA adapter on Kaggle T4 GPU.")
    parser.add_argument("--base-model", default="Qwen/Qwen2.5-7B-Instruct")
    parser.add_argument("--dataset", default="data/learning/datasets/onyx_v1/train.jsonl")
    parser.add_argument("--output-dir", default="data/learning/checkpoints/kaggle_t4_onyx")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--max-length", type=int, default=1536)
    args = parser.parse_args()

    try:
        import torch
        from datasets import Dataset
        from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
        from transformers import (
            AutoModelForCausalLM,
            AutoTokenizer,
            BitsAndBytesConfig,
            DataCollatorForLanguageModeling,
            Trainer,
            TrainingArguments,
        )
    except ImportError as exc:
        print(
            f"MISSING_DEPENDENCY: {exc}. Run on Kaggle T4 with:\n"
            "  pip install -q transformers peft bitsandbytes accelerate datasets",
            file=sys.stderr,
        )
        return 1

    if not torch.cuda.is_available():
        print(
            "NO_CUDA_GPU: This machine has no CUDA GPU. Run this script on Kaggle T4.",
            file=sys.stderr,
        )
        return 1

    rows = load_or_build_dataset(Path(args.dataset))
    texts = [{"text": format_chat_text(r)} for r in rows]

    bnb_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.float16,
        bnb_4bit_use_double_quant=True,
    )

    tokenizer = AutoTokenizer.from_pretrained(args.base_model)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    model = AutoModelForCausalLM.from_pretrained(
        args.base_model,
        quantization_config=bnb_config,
        device_map="auto",
    )
    model = prepare_model_for_kbit_training(model)

    lora_cfg = LoraConfig(
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
    )
    model = get_peft_model(model, lora_cfg)

    ds = Dataset.from_list(texts).map(
        lambda b: tokenizer(b["text"], truncation=True, max_length=args.max_length),
        batched=True,
        remove_columns=["text"],
    )

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    train_args = TrainingArguments(
        output_dir=str(out_dir),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=8,
        learning_rate=2e-4,
        fp16=True,
        logging_steps=5,
        save_strategy="epoch",
        optim="paged_adamw_8bit",
        report_to="none",
    )

    trainer = Trainer(
        model=model,
        args=train_args,
        train_dataset=ds,
        data_collator=DataCollatorForLanguageModeling(tokenizer=tokenizer, mlm=False),
    )
    trainer.train()

    adapter_dir = out_dir / "lora_adapter"
    model.save_pretrained(str(adapter_dir))
    tokenizer.save_pretrained(str(adapter_dir))
    print(f"Saved Kaggle T4 LoRA adapter to: {adapter_dir}")
    print("Next: convert to GGUF (llama.cpp) and load into Ollama on your 4-ARM / 23GB RAM VPS.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
