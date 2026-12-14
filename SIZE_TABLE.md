# ONYX Size Table

Every ONYX release ships **eight downloadable model options** across six size
tiers. Pick the smallest one that fits your machine — each option is a complete,
working assistant, not a degraded demo.

## Requirements at a glance

| Option | Tier | Base model | Params | Download | Free disk | Inference RAM | VRAM | Training RAM | Speed | Quality | License |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :---: | :--- |
| `apex-pico` | Pico | SmolLM2-135M-Instruct | 0.13B | 0.10 GB | 1.0 GB | 1.0 GB | not required | 3 GB | instant | 1/5 | Apache-2.0 |
| `apex-pico-plus` | Pico | SmolLM2-360M-Instruct | 0.36B | 0.27 GB | 1.5 GB | 1.5 GB | not required | 4 GB | instant | 1/5 | Apache-2.0 |
| `apex-nano` | Nano | Qwen2.5-0.5B-Instruct | 0.49B | 0.40 GB | 2.0 GB | 2.0 GB | not required | 6 GB | very fast | 2/5 | Apache-2.0 |
| `apex-light` | Light | Qwen2.5-1.5B-Instruct | 1.54B | 1.00 GB | 3.0 GB | 4.0 GB | not required | 8 GB | fast | 3/5 | Apache-2.0 |
| `apex-core` | Core | Qwen2.5-3B-Instruct | 3.09B | 1.90 GB | 4.0 GB | 8.0 GB | 4 GB | 12 GB | balanced | 4/5 | qwen-research |
| `apex-core-llama` | Core | Llama-3.2-3B-Instruct | 3.21B | 2.00 GB | 4.0 GB | 8.0 GB | 4 GB | 12 GB | balanced | 4/5 | llama3.2 (gated) |
| `apex-pro` | Pro | Qwen2.5-7B-Instruct | 7.62B | 4.70 GB | 6.0 GB | 12.0 GB | 6 GB | 16 GB | moderate | 5/5 | Apache-2.0 |
| `apex-max` | Max | Qwen2.5-14B-Instruct | 14.77B | 9.00 GB | 12.0 GB | 24.0 GB | 12 GB | 32 GB | slow | 5/5 | Apache-2.0 |

"Download" is the Q4_K_M weight size from the official Ollama manifest.
"Free disk" already includes the download plus runtime headroom. RAM/VRAM
figures are conservative estimates that include KV-cache overhead and assume
the machine also runs other apps.

## Pick by machine

| Your machine | Choose | Why |
| :--- | :--- | :--- |
| 1–2 GB RAM, CI runner, Raspberry Pi class | `apex-pico` | Only ~100 MB; runs on CPU, finishes instantly |
| 2 GB RAM laptop, edge box | `apex-pico-plus` | Under 300 MB, noticeably more coherent |
| 2–4 GB RAM VPS | `apex-nano` | Best quality that still fits 2 GB |
| 4–8 GB RAM laptop | `apex-light` | Best balance for CPU-only machines |
| 8–16 GB RAM laptop / Apple Silicon | `apex-core` | Default; Apple MPS or 4 GB GPU |
| NVIDIA GPU with 6–8 GB VRAM | `apex-pro` | Strong reasoning, comfortable on 8 GB |
| 32 GB+ RAM / 12–16 GB GPU | `apex-max` | Highest local quality |

## Install commands

```bash
# See the same table, computed against your own hardware
onyx models list
onyx models recommend

# Download and activate a size
onyx models download apex-pico
onyx models use apex-pico

# Optional: fine-tune that size on data already in the repo
onyx train --model apex-pico --minutes 5
```

## Which release zip should I download?

Each GitHub release asset is a self-contained bundle for one size. The zip
contains the ONYX wheel, a per-model README, this table, and an `install.sh`
that downloads only that model's weights (they are not bundled — the Max
weights alone are 9 GB):

| Asset | Model | Bundle install downloads |
| :--- | :--- | ---: |
| `ONYX-Apex-Pico-v<version>.zip` | `apex-pico` | 0.10 GB |
| `ONYX-Apex-Pico-Plus-v<version>.zip` | `apex-pico-plus` | 0.27 GB |
| `ONYX-Apex-Nano-v<version>.zip` | `apex-nano` | 0.40 GB |
| `ONYX-Apex-Light-v<version>.zip` | `apex-light` | 1.00 GB |
| `ONYX-Apex-Core-v<version>.zip` | `apex-core` | 1.90 GB |
| `ONYX-Apex-Core-Llama-v<version>.zip` | `apex-core-llama` | 2.00 GB |
| `ONYX-Apex-Pro-v<version>.zip` | `apex-pro` | 4.70 GB |
| `ONYX-Apex-Max-v<version>.zip` | `apex-max` | 9.00 GB |

Unzip, then run `./install.sh`. Prefer a manual install? Use the commands above
with `pip install onyx-ai`.

## Notes

- Parameter counts come from HuggingFace metadata; download sizes are summed
  from Ollama Q4_K_M manifests; both are verified when the catalog is updated.
- `apex-core` (Qwen2.5-3B) uses the `qwen-research` license — review before
  commercial deployment. `apex-core-llama` is gated on HuggingFace but its
  Ollama tag pulls without a token.
- Training figures assume LoRA/QLoRA on top of the quantized base model and a
  short, time-boxed run (5–30 minutes depending on size).
