"""Unit tests for the downloadable model catalog and quick-training planner."""

from pathlib import Path

import pytest

from onyx.models import catalog
from onyx.models.catalog import (
    download_plan,
    evaluate_fit,
    get_model,
    list_models,
    list_tiers,
    recommend_models,
    write_selection,
)
from onyx.models.detector import HardwareProfile
from onyx.learning.quick_train import plan_quick_train, run_quick_train


def _hw(ram_gb=8.0, disk_free_gb=50.0, cuda_vram_gb=None, apple=False) -> HardwareProfile:
    return HardwareProfile(
        os_name="Darwin" if apple else "Linux",
        architecture="arm64" if apple else "x86_64",
        cpu_cores=8,
        ram_gb=ram_gb,
        disk_free_gb=disk_free_gb,
        apple_silicon=apple,
        has_mps=apple,
        has_cuda=cuda_vram_gb is not None,
        has_rocm=False,
        cuda_device_name="Test GPU" if cuda_vram_gb is not None else None,
        cuda_vram_gb=cuda_vram_gb,
    )


def test_catalog_models_and_tiers_are_consistent():
    tier_ids = {t["id"] for t in list_tiers()}
    models = list_models()
    assert len(models) >= 4
    assert len({m.id for m in models}) == len(models)
    assert all(m.tier in tier_ids for m in models)
    assert all(m.download_gb > 0 and m.ram_gb > 0 for m in models)
    assert all(m.ollama_tag or m.hf_repo for m in models)


def test_requirements_grow_with_model_size():
    ordered = sorted(list_models(), key=lambda m: m.params_b)
    assert [m.params_b for m in ordered] == sorted(m.params_b for m in ordered)
    assert ordered[0].ram_gb <= ordered[-1].ram_gb
    assert ordered[0].download_gb <= ordered[-1].download_gb
    assert ordered[0].train_ram_gb <= ordered[-1].train_ram_gb


def test_get_model_by_id_tag_repo_and_tier():
    assert get_model("apex-nano").params_b < 1.0
    assert get_model("qwen2.5:7b-instruct-q4_K_M").id == "apex-pro"
    assert get_model("Qwen/Qwen2.5-14B-Instruct").id == "apex-max"
    assert get_model("smollm2:135m-instruct-q4_K_M").id == "apex-pico"
    assert get_model("core").tier == "core"

    with pytest.raises(KeyError):
        get_model("does-not-exist")


def test_pico_models_are_smallest_working_options():
    models = {m.id: m for m in list_models()}
    pico = models["apex-pico"]
    pico_plus = models["apex-pico-plus"]
    nano = models["apex-nano"]

    assert pico.params_b < pico_plus.params_b < nano.params_b
    assert pico.download_gb < pico_plus.download_gb < nano.download_gb
    assert pico.ram_gb <= 1.0 and pico.train_ram_gb <= 3.0
    assert pico.tier == "pico"
    assert all(m.tier == "pico" for m in list_models(tier="pico"))
    assert len(list_models(tier="pico")) == 2


def test_evaluate_fit_respects_ram_and_disk():
    small = _hw(ram_gb=4, disk_free_gb=20)
    nano = get_model("apex-nano")
    maximum = get_model("apex-max")

    assert evaluate_fit(nano, small)["eligible"] is True
    assert evaluate_fit(maximum, small)["eligible"] is False

    low_disk = _hw(ram_gb=32, disk_free_gb=1)
    assert evaluate_fit(nano, low_disk)["eligible"] is False


def test_recommend_returns_smallest_when_below_minimum():
    results = recommend_models(hw=_hw(ram_gb=0.5, disk_free_gb=0.5), limit=1)
    assert len(results) == 1
    assert results[0]["verdict"] == "below_minimum"
    assert results[0]["model"]["id"] == "apex-pico"


def test_recommend_on_tiny_host_picks_pico_but_prefers_nano_when_it_fits():
    tiny = recommend_models(hw=_hw(ram_gb=1.2, disk_free_gb=10), limit=2)
    assert tiny[0]["model"]["id"] in {"apex-pico", "apex-pico-plus"}
    assert tiny[0]["verdict"] == "recommended"

    modest = recommend_models(hw=_hw(ram_gb=3, disk_free_gb=20), limit=2)
    assert modest[0]["model"]["id"] == "apex-nano"


def test_recommend_prefers_largest_fitting_model():
    results = recommend_models(hw=_hw(ram_gb=64, disk_free_gb=200, cuda_vram_gb=24), limit=1)
    assert results[0]["recommended"] is True
    assert results[0]["model"]["id"] in {"apex-pro", "apex-max"}
    assert results[0]["model"]["ram_gb"] <= 64


def test_download_plan_backends():
    ollama_plan = download_plan(get_model("apex-nano"), backend="ollama")
    assert ollama_plan["command"][:2] == ["ollama", "pull"]
    assert ollama_plan["display"].startswith("ollama pull")

    hf_plan = download_plan(get_model("apex-nano"), backend="hf")
    assert "snapshot_download" in hf_plan["display"]

    with pytest.raises(ValueError):
        download_plan(get_model("apex-nano"), backend="bogus")


def test_selection_roundtrip(tmp_path, monkeypatch):
    target = tmp_path / "active_model.json"
    monkeypatch.setattr(catalog, "selection_path", lambda: target)

    write_selection(get_model("apex-light"))
    selection = catalog.read_selection()
    assert selection["model_id"] == "apex-light"
    assert target.exists()

    assert catalog.clear_selection() is True
    assert catalog.read_selection() is None


def test_quick_train_plan_builds_dataset_from_local_files(tmp_path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "notes.txt").write_text(
        "ONYX doctrine paragraph one. " * 30 + "\n\n" + "ONYX doctrine paragraph two. " * 30,
        encoding="utf-8",
    )

    plan = plan_quick_train(
        model_id="apex-nano",
        data_sources=[str(corpus)],
        datasets_dir=str(tmp_path / "datasets"),
        minutes=1,
        max_steps=2,
        max_examples=10,
    )

    assert plan.train_count > 0
    assert Path(plan.train_file).exists()
    assert plan.base_model == "Qwen/Qwen2.5-0.5B-Instruct"
    assert plan.batch_size >= 1
    assert plan.max_seq_len <= 768


def test_dry_run_never_registers_or_trains(tmp_path, monkeypatch):
    datasets_dir = tmp_path / "datasets"
    corpus = tmp_path / "doc.txt"
    corpus.write_text("ONYX source material. " * 200, encoding="utf-8")

    plan = plan_quick_train(
        model_id="apex-nano",
        data_sources=[str(corpus)],
        datasets_dir=str(datasets_dir),
        minutes=1,
        max_steps=1,
        max_examples=5,
    )

    result = run_quick_train(plan, dry_run=True)
    assert result["status"] == "planned"
    assert "no checkpoint" in result["message"].lower()
    ckpt_root = Path("data/learning/checkpoints")
    before = set(ckpt_root.glob("ckpt_*")) if ckpt_root.exists() else set()
    assert all(p.name.startswith("ckpt_") for p in before)
    recheck = run_quick_train(plan, dry_run=True)
    assert recheck["status"] == "planned"
    after = set(ckpt_root.glob("ckpt_*")) if ckpt_root.exists() else set()
    assert before == after
