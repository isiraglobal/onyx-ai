#!/usr/bin/env python3
"""Build per-model-size release bundles for GitHub Releases.

Each bundle is a self-contained zip for one catalog option. It contains the
installable wheel, a model-specific README with requirements, the full size
table, and an install script that pulls only that model's weights.

Usage:
    python scripts/build_release_bundles.py            # build wheel + bundles
    python scripts/build_release_bundles.py --wheel dist/*.whl
    python scripts/build_release_bundles.py --models apex-pico apex-light
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = ROOT / "onyx" / "models" / "model_catalog.json"


def read_catalog() -> dict:
    with open(CATALOG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def project_version() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.strip().startswith("version ="):
            return line.split("=", 1)[1].strip().strip('"')
    return "0.0.0"


def bundle_slug(model_id: str) -> str:
    parts = [p.capitalize() for p in model_id.split("-")]
    return "ONYX-" + "-".join(parts)


def build_wheel(dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable, "-m", "pip", "wheel", str(ROOT),
        "--no-deps", "--no-build-isolation", "-w", str(dest),
    ]
    print(f"Building wheel: {' '.join(cmd)}")
    subprocess.run(cmd, check=True, cwd=str(ROOT))
    wheels = sorted(dest.glob("onyx_ai-*.whl"), key=lambda p: p.stat().st_mtime)
    if not wheels:
        raise RuntimeError("Wheel build produced no onyx_ai-*.whl file")
    return wheels[-1]


def requirement_rows(models: list[dict]) -> str:
    lines = [
        "| Option | Tier | Base model | Params | Download | Free disk | Inference RAM | VRAM | Training RAM |",
        "| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for m in models:
        vram = f"{m['vram_gb']:g} GB" if m["vram_gb"] > 0 else "not required"
        lines.append(
            f"| `{m['id']}` | {m['tier'].capitalize()} | {m['family']} {m['params_b']:g}B | "
            f"{m['params_b']:g}B | {m['download_gb']:g} GB | {m['disk_gb']:g} GB | "
            f"{m['ram_gb']:g} GB | {vram} | {m['train_ram_gb']:g} GB |"
        )
    return "\n".join(lines)


def model_readme(model: dict, version: str, all_models: list[dict]) -> str:
    vram = f"{model['vram_gb']:g} GB" if model["vram_gb"] > 0 else "Not required (CPU/Apple MPS)"
    gated = "Yes - accepts license + HF token required for HuggingFace" if model["gated"] else "No"
    training = model.get("quick_train", {})
    return f"""# {model['name']} — ONYX v{version}

This bundle installs the **{model['tier'].capitalize()}** tier: {model['name']}
({model['family']} {model['params_b']:g}B parameters).

## What you are downloading

| Requirement | Value |
| :--- | ---: |
| Model weights | {model['download_gb']:g} GB (Q4_K_M) |
| Free disk needed | {model['disk_gb']:g} GB |
| Inference RAM | {model['ram_gb']:g} GB |
| Inference VRAM | {vram} |
| Training RAM (LoRA) | {model['train_ram_gb']:g} GB |
| Context window | {model['context_window']:,} tokens |
| Speed class | {model['speed_class']} |
| License | {model['license']} |
| Gated download | {gated} |

{model['notes']}

## Install

```bash
unzip {bundle_slug(model['id'])}-v{version}.zip
cd {bundle_slug(model['id'])}-v{version}
./install.sh
```

The script creates a local `.venv`, installs the bundled ONYX wheel, pulls only
this model's weights, and activates it. Weights are fetched on install, not
shipped in the zip.

Manual equivalent:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install onyx_ai-{version}-py3-none-any.whl
onyx models download {model['id']}
onyx models use {model['id']}
onyx setup
onyx chat
```

HuggingFace instead of Ollama:

```bash
pip install huggingface_hub
onyx models download {model['id']} --backend hf
```

## Fine-tune this model quickly

```bash
pip install 'onyx-ai[train]'      # or: pip install torch transformers peft accelerate
onyx train --model {model['id']} --minutes {training.get('minutes', 15)}
```

Tier defaults: {training.get('epochs', 2)} epochs, batch {training.get('batch_size', 1)},
sequence length {training.get('max_seq_len', 512)}, LoRA r={training.get('lora_r', 8)},
max {training.get('max_steps', 50)} steps.

## Other sizes

{requirement_rows(all_models)}

See `SIZE_TABLE.md` for machine-based recommendations and license notes.
"""


def install_script(model: dict, version: str) -> str:
    backend = "ollama" if model.get("ollama_tag") else "hf"
    return f"""#!/usr/bin/env bash
# ONYX {model['name']} (v{version}) installer
set -euo pipefail

MODEL_ID="{model['id']}"
MODEL_NAME="{model['name']}"
BACKEND="{backend}"
MODEL_DIR="$(cd "$(dirname "${{BASH_SOURCE[0]}}")" && pwd)"
WHEEL="$(ls "$MODEL_DIR"/onyx_ai-*.whl | head -1)"

echo "Installing $MODEL_NAME (ONYX v{version})"
echo "Weights to download: {model['download_gb']:g} GB | RAM needed: {model['ram_gb']:g} GB"

python3 -m venv "$MODEL_DIR/.venv"
"$MODEL_DIR/.venv/bin/pip" install --upgrade pip >/dev/null
"$MODEL_DIR/.venv/bin/pip" install "$WHEEL"

if [ "$BACKEND" = "ollama" ]; then
  if command -v ollama >/dev/null 2>&1; then
    "$MODEL_DIR/.venv/bin/onyx" models download "$MODEL_ID"
  else
    echo "Ollama is not installed. Install it from https://ollama.com/download"
    echo "then run: onyx models download $MODEL_ID"
  fi
else
  "$MODEL_DIR/.venv/bin/pip" install huggingface_hub >/dev/null
  "$MODEL_DIR/.venv/bin/onyx" models download "$MODEL_ID" --backend hf
fi

"$MODEL_DIR/.venv/bin/onyx" models use "$MODEL_ID"
"$MODEL_DIR/.venv/bin/onyx" setup

echo ""
echo "Done. Start chatting with:"
echo "  $MODEL_DIR/.venv/bin/onyx chat"
"""


def release_notes(version: str, models: list[dict], assets: list[Path]) -> str:
    asset_lines = "\n".join(
        f"| `{asset.name}` | {m['name']} (`{m['id']}`) | {m['download_gb']:g} GB | {m['ram_gb']:g} GB |"
        for asset, m in zip(assets, models)
    )
    min_dl = min(m["download_gb"] for m in models)
    max_dl = max(m["download_gb"] for m in models)
    return f"""## ONYX v{version} — pick your model size

Every asset is a self-contained bundle for one model size. Download the one
that matches your machine, unzip it, and run `./install.sh`. The bundle
installs ONYX and pulls only that model's weights ({min_dl:g} GB
to {max_dl:g} GB depending on size).

| Asset | Model | Weights download | Inference RAM |
| :--- | :--- | ---: | ---: |
{asset_lines}

{requirement_rows(models)}

### Choose by machine

- **1-2 GB RAM / CI / edge:** `apex-pico` (100 MB) or `apex-pico-plus` (270 MB)
- **2-4 GB RAM VPS:** `apex-nano` (400 MB)
- **4-8 GB RAM laptop:** `apex-light` (1.0 GB)
- **8-16 GB RAM / Apple Silicon:** `apex-core` (1.9 GB) - recommended default
- **6-8 GB GPU:** `apex-pro` (4.7 GB)
- **32 GB+ RAM / 12-16 GB GPU:** `apex-max` (9.0 GB)

### Quick install

```bash
unzip ONYX-Apex-Light-v{version}.zip
cd ONYX-Apex-Light-v{version}
./install.sh
```

Or install from PyPI and choose inside ONYX:

```bash
pip install onyx-ai
onyx models list
onyx models recommend
onyx models download apex-light
onyx models use apex-light
```

### Quick fine-tune

```bash
onyx train --model apex-light --minutes 12
```

Full details: `SIZE_TABLE.md` and `docs/MODELS.md` in the repository.

**License note:** `apex-core` (Qwen2.5-3B) is `qwen-research`, not Apache-2.0.
`apex-core-llama` is gated on HuggingFace; its Ollama tag pulls without a token.
"""


def build_bundles(version: str, wheel: Path, output_dir: Path, only: list[str] | None) -> list[Path]:
    catalog = read_catalog()
    models = catalog["models"]
    if only:
        wanted = set(only)
        models = [m for m in models if m["id"] in wanted]
        missing = wanted - {m["id"] for m in models}
        if missing:
            raise SystemExit(f"Unknown model id(s): {', '.join(sorted(missing))}")

    output_dir.mkdir(parents=True, exist_ok=True)
    assets: list[Path] = []
    checksum_lines: list[str] = []

    for model in models:
        root_name = f"{bundle_slug(model['id'])}-v{version}"
        with tempfile.TemporaryDirectory() as tmp:
            staging = Path(tmp) / root_name
            staging.mkdir(parents=True)

            shutil.copy2(wheel, staging / wheel.name)
            shutil.copy2(ROOT / "SIZE_TABLE.md", staging / "SIZE_TABLE.md")
            shutil.copy2(ROOT / "docs" / "MODELS.md", staging / "MODELS.md")
            (staging / "README.md").write_text(
                model_readme(model, version, catalog["models"]), encoding="utf-8"
            )
            (staging / "model.json").write_text(
                json.dumps(
                    {
                        "release": version,
                        "catalog_updated": catalog.get("updated"),
                        "model": model,
                        "tier": next(
                            (t for t in catalog["tiers"] if t["id"] == model["tier"]), {}
                        ),
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            installer = staging / "install.sh"
            installer.write_text(install_script(model, version), encoding="utf-8", newline="\n")
            installer.chmod(0o755)

            digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
            (staging / "SHA256SUMS.txt").write_text(
                f"{digest}  {wheel.name}\n", encoding="utf-8"
            )

            asset = output_dir / f"{root_name}.zip"
            with zipfile.ZipFile(asset, "w", zipfile.ZIP_DEFLATED) as zf:
                for path in sorted(staging.rglob("*")):
                    if path.is_file():
                        zf.write(path, path.relative_to(staging.parent))

        assets.append(asset)
        checksum_lines.append(f"{hashlib.sha256(asset.read_bytes()).hexdigest()}  {asset.name}")
        print(f"  built {asset.name} ({asset.stat().st_size / 1024:.0f} KB)")

    (output_dir / "SHA256SUMS.txt").write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    (output_dir / "RELEASE_NOTES.md").write_text(
        release_notes(version, models, assets), encoding="utf-8"
    )
    return assets


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default=None, help="Release version (defaults to pyproject)")
    parser.add_argument("--wheel", default=None, help="Reuse an existing wheel instead of building")
    parser.add_argument(
        "--output-dir", default=str(ROOT / "dist" / "release"),
        help="Directory for the generated zips",
    )
    parser.add_argument("--models", nargs="*", default=None, help="Only build these model ids")
    args = parser.parse_args()

    version = args.version or project_version()
    output_dir = Path(args.output_dir)
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.wheel:
        wheel = Path(args.wheel)
        if not wheel.exists():
            raise SystemExit(f"Wheel not found: {wheel}")
    else:
        wheel = build_wheel(output_dir / "_wheel")

    print(f"Building release bundles for ONYX v{version} using {wheel.name}")
    assets = build_bundles(version, wheel, output_dir, args.models)
    if (output_dir / "_wheel").exists():
        shutil.rmtree(output_dir / "_wheel")

    print(f"\n{len(assets)} bundle(s) in {output_dir}")
    for asset in assets:
        print(f"  {asset}")


if __name__ == "__main__":
    main()
