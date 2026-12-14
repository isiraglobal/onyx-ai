"""Keep the top-level size table and catalog in sync."""

from pathlib import Path

from onyx.models.catalog import list_models

ROOT = Path(__file__).resolve().parent.parent
SIZE_TABLE = ROOT / "SIZE_TABLE.md"
BUILD_SCRIPT = ROOT / "scripts" / "build_release_bundles.py"


def test_size_table_lists_every_catalog_model():
    text = SIZE_TABLE.read_text(encoding="utf-8")
    for model in list_models():
        assert f"`{model.id}`" in text, f"SIZE_TABLE.md is missing {model.id}"
        assert f"{model.download_gb:g} GB" in text or f"{model.download_gb:.2f} GB" in text


def test_size_table_mentions_release_assets_and_tiers():
    text = SIZE_TABLE.read_text(encoding="utf-8")
    assert "ONYX-Apex-" in text
    for tier in ("Pico", "Nano", "Light", "Core", "Pro", "Max"):
        assert tier in text
    assert "Pick by machine" in text


def test_release_bundle_script_is_present_and_references_catalog():
    assert BUILD_SCRIPT.exists()
    source = BUILD_SCRIPT.read_text(encoding="utf-8")
    assert "model_catalog.json" in source
    assert "SIZE_TABLE.md" in source
    assert "install.sh" in source
