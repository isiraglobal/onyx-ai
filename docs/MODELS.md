# ONYX Model Sizes

One `onyx-ai` install ships **six downloadable size tiers** plus a Llama 3.2
alternative. Pick the one that matches your machine — the catalog, its hardware
requirements, and tier-specific training defaults are bundled inside the
package (`onyx/models/model_catalog.json`), so `onyx models` works offline on
every install.

## Options at a glance

| ID | Tier | Base model | Params | Download | Inference RAM | VRAM | Free disk | Train RAM | Speed |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `apex-pico` | Pico | SmolLM2-135M-Instruct | 0.13B | 0.1 GB | 1 GB | not required | 1 GB | 3 GB | instant |
| `apex-pico-plus` | Pico | SmolLM2-360M-Instruct | 0.36B | 0.27 GB | 1.5 GB | not required | 1.5 GB | 4 GB | instant |
| `apex-nano` | Nano | Qwen2.5-0.5B-Instruct | 0.49B | 0.4 GB | 2 GB | not required | 2 GB | 6 GB | very fast |
| `apex-light` | Light | Qwen2.5-1.5B-Instruct | 1.54B | 1.0 GB | 4 GB | not required | 3 GB | 8 GB | fast |
| `apex-core` | Core | Qwen2.5-3B-Instruct | 3.09B | 1.9 GB | 8 GB | 4 GB | 4 GB | 12 GB | balanced |
| `apex-core-llama` | Core | Llama-3.2-3B-Instruct | 3.21B | 2.0 GB | 8 GB | 4 GB | 4 GB | 12 GB | balanced |
| `apex-pro` | Pro | Qwen2.5-7B-Instruct | 7.62B | 4.7 GB | 12 GB | 6 GB | 6 GB | 16 GB | moderate |
| `apex-max` | Max | Qwen2.5-14B-Instruct | 14.77B | 9.0 GB | 24 GB | 12 GB | 12 GB | 32 GB | slow |

- **Pico** is the smallest working option: 100–270 MB, 1–1.5 GB RAM, CPU only.
  Use it when nothing else fits or as an offline router/fallback.
- **Nano** runs on CPU-only VPS nodes and 2 GB RAM laptops.
- **Light** is the sweet spot for 4–8 GB laptops and Apple Silicon fine-tuning.
- **Core** is the recommended default and matches the Apex-1 3B release.
- **Pro** needs a 16 GB workstation or an 8 GB GPU.
- **Max** is for 32 GB+ machines or 12–16 GB GPUs.

### Where the numbers come from

- Parameter counts are read from HuggingFace model metadata (`safetensors.total`).
- Download sizes are summed from the official Ollama Q4_K_M manifests.
- RAM/VRAM/disk figures are conservative estimates that include KV-cache and
  runtime overhead. Training figures assume LoRA/QLoRA on the quantized base.
- Licenses: SmolLM2 (Pico tier) and Qwen2.5 0.5B/1.5B/7B/14B are Apache-2.0.
  Qwen2.5 **3B is `qwen-research`** (review before commercial use). Llama 3.2
  is `llama3.2` and gated on HuggingFace — the Ollama tag pulls without a token.

## Commands

```bash
# See every size with requirements and whether it fits this host
onyx models list
onyx models list --tier core
onyx models list --json

# Let ONYX pick for your RAM/VRAM/disk
onyx models recommend
onyx models recommend --training

# Full detail for one option
onyx models info apex-light

# Download (Ollama by default, HuggingFace with --backend hf)
onyx models download apex-light
onyx models download apex-pro --backend hf
onyx models download apex-nano --dry-run

# Make a choice the runtime will actually use
onyx models use apex-light
onyx models use --clear
```

`onyx models use` writes `data/models/active_model.json`. That selection
overrides the model defaults in `configs/onyx.yaml`; environment variables
(`ONYX_DEFAULT_MODEL_BACKEND`, `ONYX_OLLAMA_MODEL`) still win.

## Quick self-training

`onyx train` fine-tunes the chosen size on data already in the repo:

1. Harvests text from `Training Data/`, `data/learning/extracted_books/`, the
   QLA reference markdown files, and any existing generated datasets
   (`data/learning/datasets/*/*.jsonl`), capped at `--max-examples` (default 400).
2. Applies LoRA to the selected base model with tier defaults (epochs, batch
   size, sequence length, LoRA rank, step cap) and a hard wall-clock budget.
3. Saves a real adapter to `data/learning/checkpoints/<checkpoint_id>/` with a
   `training_report.json` containing the loss curve, step count, and device.

```bash
# Preview the plan: dataset, hyperparameters, missing dependencies
onyx train --model apex-light --dry-run

# Train within a 12-minute budget on the built-in repo data
onyx train --model apex-light --minutes 12

# Add extra data and cap the work
onyx train --model apex-nano --data ./notes --max-examples 200 --max-steps 40
```

Training requires optional dependencies:

```bash
pip install 'onyx-ai[train]'       # torch + transformers + peft + accelerate
pip install 'onyx-ai[download]'    # huggingface_hub for --backend hf
```

Nothing is registered as a checkpoint unless the optimizer actually ran. If
dependencies are missing, or when `--dry-run` is used, the command reports
`planned`/`blocked` and leaves the checkpoint registry untouched.

### Per-tier training defaults

| Model | Epochs | Batch | Sequence len | LoRA r | Max steps | Budget |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `apex-pico` | 3 | 2 | 768 | 8 | 80 | 5 min |
| `apex-pico-plus` | 3 | 2 | 768 | 8 | 70 | 7 min |
| `apex-nano` | 3 | 2 | 768 | 8 | 60 | 8 min |
| `apex-light` | 3 | 1 | 768 | 8 | 60 | 12 min |
| `apex-core` / `apex-core-llama` | 2 | 1 | 512 | 8 | 50 | 15 min |
| `apex-pro` | 2 | 1 | 384 | 8 | 40 | 20 min |
| `apex-max` | 1 | 1 | 256 | 8 | 30 | 30 min |

On CPU-only hosts the trainer forces batch size 1 and caps sequence length at
384 tokens so the run still finishes inside the budget.

## Release bundles

Every tagged release publishes one zip per size, built by
`scripts/build_release_bundles.py`:

- `ONYX-Apex-Pico-v<version>.zip` … `ONYX-Apex-Max-v<version>.zip`
- each zip contains the wheel, this size's requirement table, `SIZE_TABLE.md`,
  `MODELS.md`, `model.json`, `SHA256SUMS.txt`, and an `install.sh` that pulls
  only that model's weights

```bash
# Rebuild all bundles locally (builds the wheel first)
python scripts/build_release_bundles.py

# Rebuild a single size from an existing wheel
python scripts/build_release_bundles.py --models apex-light --wheel dist/onyx_ai-*.whl
```

## Adding your own option

Edit `onyx/models/model_catalog.json` (schema: `schema_version: 1`) and add an
entry with `id`, `tier`, `hf_repo`/`ollama_tag`, requirements, and
`quick_train` defaults. Every consumer — `onyx models`, recommendations, and
`onyx train` — reads from that file.
