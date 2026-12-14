"""ONYX unified command line interface."""

import asyncio
import os
from pathlib import Path
import sys
import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from onyx.config import load_config
from onyx.core.orchestrator import OnyxCore
from onyx.models.detector import detect_hardware
from onyx.models.benchmark import benchmark_model
from onyx.memory.categories import MemoryCategory
from onyx.sync.bundle import SyncBundleManager

console = Console()


@click.group()
def cli():
    """ONYX — Portable, Self-Improving Personal AI Intelligence System."""
    pass


@cli.command()
@click.option("--data-dir", default=None, help="Custom data directory")
def setup(data_dir):
    """Bootstrap ONYX directories, database, and hardware configuration."""
    console.print(Panel.fit("[bold cyan]ONYX Environment Setup[/bold cyan]", border_style="cyan"))

    config = load_config()
    if data_dir:
        config.execution.sandbox_root = str(Path(data_dir) / "workspaces")
        config.memory.sqlite_path = str(Path(data_dir) / "memory" / "onyx_memory.db")

    with console.status("[bold green]Creating directories and initializing storage..."):
        config.ensure_directories()
        core = OnyxCore(config=config)
        asyncio.run(core.initialize())

    hw = detect_hardware()
    console.print(f"[green]✓[/green] Storage initialized at: [bold]{config.memory.sqlite_path}[/bold]")
    console.print(f"[green]✓[/green] Sandboxed workspaces at: [bold]{config.execution.sandbox_root}[/bold]")
    console.print(f"[green]✓[/green] Detected Hardware: [bold]{hw.os_name} {hw.architecture}[/bold] ({hw.cpu_cores} cores, {hw.ram_gb} GB RAM)")
    if hw.has_mps:
        console.print("[green]✓[/green] Apple Metal (MPS) acceleration: [bold]Available[/bold]")
    if hw.has_cuda:
        console.print(f"[green]✓[/green] NVIDIA CUDA acceleration: [bold]{hw.cuda_device_name} ({hw.cuda_vram_gb} GB)[/bold]")

    console.print("\n[bold green]ONYX setup complete![/bold green] Run [cyan]onyx start[/cyan] to launch.")


@cli.command()
@click.option("--host", default=None, help="Host address to bind")
@click.option("--port", default=None, type=int, help="Port to listen on")
def start(host, port):
    """Start the ONYX core runtime, 24/7 daemon, channels, and web console."""
    import uvicorn
    from onyx.api.server import create_app

    config = load_config()
    bind_host = host or config.server.host
    bind_port = port or config.server.port

    console.print(Panel.fit(
        f"[bold cyan]ONYX Intelligence System v0.3.1[/bold cyan]\n"
        f"Server URL:    [bold green]http://{bind_host}:{bind_port}[/bold green]\n"
        f"API Gateway:   [bold]http://{bind_host}:{bind_port}/api/v1[/bold]\n"
        f"Health Probe:  [bold]http://{bind_host}:{bind_port}/healthz[/bold]\n"
        f"Memory Store:  [bold]{config.memory.backend}[/bold]\n"
        f"24/7 Daemon:   [bold]{'Enabled' if config.daemon.enabled else 'Disabled'}[/bold]\n"
        f"Active Node:   [bold]{config.sync.node_id}[/bold]",
        border_style="cyan"
    ))

    app = create_app(config=config)
    uvicorn.run(
        app,
        host=bind_host,
        port=bind_port,
        log_level="info",
        proxy_headers=True,
        forwarded_allow_ips="*",
    )


@cli.command()
def daemon():
    """Run ONYX in headless 24/7 cloud/VPS worker mode (channels + scheduler + watchdog)."""
    from onyx.channels.gateway import ChannelManager
    from onyx.core.daemon import OnyxDaemon

    config = load_config()
    core = OnyxCore(config=config)

    async def _run_headless():
        await core.initialize()
        ch_mgr = ChannelManager(config=config.channels, handler=core.process_message)
        dm = OnyxDaemon(
            core=core,
            channel_manager=ch_mgr,
            scheduler_poll_seconds=config.daemon.scheduler_poll_seconds,
            health_check_seconds=config.daemon.health_check_seconds,
            memory_cleanup_minutes=config.daemon.memory_cleanup_minutes,
        )
        await ch_mgr.start_all()
        await dm.start()
        console.print("[bold green]ONYX 24/7 Headless Daemon running.[/bold green] Press Ctrl+C to stop.")
        try:
            while True:
                await asyncio.sleep(3600)
        except (KeyboardInterrupt, asyncio.CancelledError):
            pass
        finally:
            await dm.stop()
            await ch_mgr.stop_all()

    try:
        asyncio.run(_run_headless())
    except KeyboardInterrupt:
        console.print("\n[cyan]ONYX daemon stopped cleanly.[/cyan]")


@cli.command()
def doctor():
    """Run comprehensive system, cloud, internet, and hardware diagnostics."""
    import httpx

    console.print("[bold cyan]ONYX System Doctor Diagnostics[/bold cyan]\n")
    config = load_config()
    hw = detect_hardware()

    internet_ok = False
    if config.execution.allow_network:
        try:
            r = httpx.get("https://api.duckduckgo.com/?q=onyx&format=json", timeout=4.0)
            internet_ok = r.status_code < 500
        except Exception:
            internet_ok = False

    table = Table(title="Hardware, Cloud & Runtime Environment")
    table.add_column("Property", style="cyan")
    table.add_column("Detected Value", style="green")

    table.add_row("Operating System", f"{hw.os_name} ({hw.architecture})")
    table.add_row("Container / Cloud", f"{hw.cloud_platform or ('Container' if hw.is_container else 'Bare Metal / Local')}")
    table.add_row("CPU Cores", str(hw.cpu_cores))
    table.add_row("System RAM", f"{hw.ram_gb} GB")
    table.add_row("Disk Free", f"{hw.disk_free_gb} GB")
    table.add_row("Apple Silicon", str(hw.apple_silicon))
    table.add_row("Metal (MPS)", "Supported" if hw.has_mps else "Not detected")
    table.add_row("CUDA Acceleration", f"{hw.cuda_device_name} ({hw.cuda_vram_gb} GB)" if hw.has_cuda else "None")
    table.add_row("ROCm Acceleration", "Supported" if hw.has_rocm else "None")
    table.add_row("Internet Access", "Online" if internet_ok else ("Disabled" if not config.execution.allow_network else "Offline / Restricted"))
    table.add_row("Memory Backend", config.memory.backend)
    table.add_row("Recommended Quantization", hw.recommended_quantization)
    table.add_row("Recommended Model Backend", hw.recommended_backend)
    table.add_row("Cloud LLM Keys", ", ".join([
        k for k, v in [
            ("OpenRouter", config.models.openrouter_api_key),
            ("OpenAI/Cloud", config.models.cloud_api_key),
            ("Anthropic", config.models.anthropic_api_key),
            ("Gemini", config.models.gemini_api_key),
        ] if v
    ]) or "None configured")
    table.add_row("24/7 Daemon", "Enabled" if config.daemon.enabled else "Disabled")
    table.add_row("Python Runtime", sys.version.split()[0])

    console.print(table)


@cli.command()
def chat():
    """Start an interactive terminal chat session with ONYX."""
    core = OnyxCore()
    asyncio.run(core.initialize())

    console.print(Panel.fit(
        f"[bold cyan]ONYX Interactive Terminal Session[/bold cyan]\n"
        f"Owner: [bold]{core.identity.owner}[/bold] | Model: [bold]{core.model_registry.active_adapter_name}[/bold]\n"
        f"Type [yellow]exit[/yellow] or [yellow]quit[/yellow] to end session.",
        border_style="cyan"
    ))

    while True:
        try:
            user_input = console.input("[bold green]You > [/bold green]").strip()
            if not user_input:
                continue
            if user_input.lower() in ["exit", "quit", "q"]:
                console.print("[cyan]ONYX session ended.[/cyan]")
                break

            with console.status("[bold cyan]ONYX is thinking..."):
                response = asyncio.run(core.process_message(user_input))

            console.print(f"[bold cyan]ONYX > [/bold cyan]{response}\n")
        except (KeyboardInterrupt, EOFError):
            console.print("\n[cyan]Session closed.[/cyan]")
            break


@cli.group()
def memory():
    """Inspect and manage personal memory."""
    pass


@memory.command("list")
@click.option("--limit", default=20, help="Maximum records to show")
def memory_list(limit):
    """List recent memory records."""
    core = OnyxCore()
    asyncio.run(core.initialize())
    records = asyncio.run(core.memory.store.export_all())

    table = Table(title="Personal Memory Records")
    table.add_column("Category", style="cyan")
    table.add_column("Content", style="white")
    table.add_column("Source", style="dim")

    for r in records[-limit:]:
        table.add_row(r.category.value, r.content[:80] + ("..." if len(r.content) > 80 else ""), r.source)

    console.print(table)


@memory.command("search")
@click.argument("query")
def memory_search(query):
    """Search personal memory by semantic similarity."""
    core = OnyxCore()
    asyncio.run(core.initialize())
    results = asyncio.run(core.memory.recall(query=query, limit=5))

    console.print(f"[bold cyan]Semantic Search Results for:[/bold cyan] '{query}'\n")
    for r, score in results:
        console.print(f"- [green][{score:.2f}][/green] [{r.category.value}] {r.content}")


@memory.command("backup")
@click.argument("output_path")
def memory_backup(output_path):
    """Export memory snapshot to a backup file."""
    core = OnyxCore()
    asyncio.run(core.initialize())
    path = asyncio.run(core.memory.backup(output_path))
    console.print(f"[green]✓[/green] Memory backup successfully exported to: [bold]{path}[/bold]")


@memory.command("restore")
@click.argument("input_path")
def memory_restore(input_path):
    """Restore memory from a backup file."""
    core = OnyxCore()
    asyncio.run(core.initialize())
    count = asyncio.run(core.memory.restore(input_path))
    console.print(f"[green]✓[/green] Restored [bold]{count}[/bold] records from {input_path}")


@cli.group()
def obsidian():
    """Obsidian vault note and connection synchronization."""
    pass


@obsidian.command("sync")
@click.option("--vault-path", default=None, help="Path to your Obsidian vault directory")
def obsidian_sync(vault_path):
    """Index markdown notes, tags, wikilinks, and connections into ONYX memory."""
    from onyx.memory.obsidian import ObsidianSyncEngine
    config = load_config()
    target_path = vault_path or config.memory.obsidian_vault_path
    
    core = OnyxCore(config=config)
    asyncio.run(core.initialize())
    engine = ObsidianSyncEngine(memory=core.memory)
    
    with console.status(f"[bold cyan]Scanning and synchronizing Obsidian vault at {target_path}..."):
        res = asyncio.run(engine.sync_vault(target_path))
        
    console.print(f"[green]✓[/green] Obsidian vault synchronized: [bold]{res['vault_path']}[/bold]")
    console.print(f"    Notes Indexed: [bold cyan]{res['notes_indexed']}[/bold cyan]")
    console.print(f"    Connections Found: [bold magenta]{res['connections_found']}[/bold magenta]")
    console.print(f"    Categories Updated: {', '.join(res['categories'])}")


@cli.group()
def sync():
    """Node synchronization and portable bundle export/import."""
    pass


@sync.command("export")
@click.option("--name", default=None, help="Custom bundle file name")
def sync_export(name):
    """Export approved memories into a signed sync bundle (.onyx)."""
    core = OnyxCore()
    asyncio.run(core.initialize())
    mgr = SyncBundleManager()
    bundle = asyncio.run(mgr.export_bundle(core.memory, bundle_name=name))
    console.print(f"[green]✓[/green] Sync bundle created: [bold]{bundle}[/bold]")


@sync.command("import")
@click.argument("bundle_path")
def sync_import(bundle_path):
    """Import and verify an ONYX sync bundle (.onyx)."""
    core = OnyxCore()
    asyncio.run(core.initialize())
    mgr = SyncBundleManager()
    res = asyncio.run(mgr.import_bundle(bundle_path, core.memory))
    console.print(f"[green]✓[/green] Successfully verified and imported bundle from node [bold]{res['source_node']}[/bold]")
    console.print(f"    New records: {res['new_imported']}, Updated conflicts: {res['updated_conflicts']}")


@cli.command()
def benchmark():
    """Run model inference benchmark."""
    core = OnyxCore()
    asyncio.run(core.initialize())
    adapter = asyncio.run(core.model_registry.get_or_fallback())

    with console.status(f"[bold cyan]Benchmarking {adapter.model_name}..."):
        res = asyncio.run(benchmark_model(adapter))

    table = Table(title=f"Inference Benchmark: {res.model_name}")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="green")
    table.add_row("TTFT (Time to first token)", f"{res.ttft_seconds} s")
    table.add_row("Total Time", f"{res.total_seconds} s")
    table.add_row("Throughput", f"{res.tokens_per_second} tokens/sec")
    table.add_row("Tokens Generated", str(res.completion_tokens))
    console.print(table)


@cli.group()
def icm():
    """Run ICM walk-test status and single-stage deterministic execution."""
    pass


@icm.command("status")
def icm_status():
    """Audit stages/*/output/ and print the walk-test status table."""
    core = OnyxCore()
    console.print(core.icm_status())


@icm.command("run")
@click.argument("stage_name")
@click.option("--instruction", default="", help="Optional stage instruction")
@click.option("--write", is_flag=True, help="Write output artifact if ## Check passes")
def icm_run(stage_name, instruction, write):
    """Execute a single ICM stage with <= 8,000 token cap and hard-gate check."""
    core = OnyxCore()
    asyncio.run(core.initialize())
    res = asyncio.run(core.run_icm_stage(stage_name=stage_name, instruction=instruction, auto_write=write))
    console.print(f"[bold]Stage:[/bold] {res.stage_name} | [bold]Status:[/bold] {res.status} | [bold]Tokens:[/bold] {res.estimated_tokens}")
    if res.reasons:
        console.print(f"[yellow]Gate Reasons:[/yellow] {'; '.join(res.reasons)}")
    if res.output_path:
        console.print(f"[green]Written:[/green] {res.output_path}")
    console.print(res.content)


@cli.group()
def channels():
    """Inspect VPS communication channels (Discord, Telegram, Webhooks)."""
    pass


@channels.command("status")
def channels_status():
    """Show configured VPS channel listeners and webhooks."""
    from onyx.channels.gateway import ChannelManager
    core = OnyxCore()
    mgr = ChannelManager(config=core.config.channels, handler=core.process_message)
    console.print_json(data=mgr.status())


@cli.group()
def schedule():
    """Manage 24/7 persistent scheduled tasks."""
    pass


@schedule.command("list")
def schedule_list():
    """List persisted recurring tasks."""
    core = OnyxCore()
    res = asyncio.run(core.scheduler.execute(action="list"))
    console.print(res.output)


@schedule.command("add")
@click.argument("job_id")
@click.argument("prompt")
@click.option("--interval", default=3600, type=int, help="Interval in seconds")
@click.option("--notify", is_flag=True, help="Push result to configured channels/webhooks")
def schedule_add(job_id, prompt, interval, notify):
    """Add a recurring 24/7 scheduled job."""
    core = OnyxCore()
    res = asyncio.run(core.scheduler.execute(
        action="schedule",
        job_id=job_id,
        description=prompt,
        prompt=prompt,
        interval_seconds=interval,
        notify=notify,
    ))
    if res.success:
        console.print(f"[green]✓[/green] {res.output}")
    else:
        console.print(f"[red]✗[/red] {res.error}")


@schedule.command("remove")
@click.argument("job_id")
def schedule_remove(job_id):
    """Cancel and remove a recurring job."""
    core = OnyxCore()
    res = asyncio.run(core.scheduler.execute(action="cancel", job_id=job_id))
    if res.success:
        console.print(f"[green]✓[/green] {res.output}")
    else:
        console.print(f"[red]✗[/red] {res.error}")


@cli.group()
def models():
    """Choose, compare, and download ONYX model sizes (nano -> max)."""
    pass


def _fit_mark(eligible: bool) -> str:
    return "[green]yes[/green]" if eligible else "[red]no[/red]"


@models.command("list")
@click.option("--tier", default=None, help="Filter by tier: nano, light, core, pro, max")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON")
def models_list(tier, as_json):
    """Show all downloadable model sizes and their hardware requirements."""
    from onyx.models.catalog import catalog_version, evaluate_fit, list_models as catalog_models, list_tiers

    try:
        options = catalog_models(tier=tier)
    except Exception as exc:
        console.print(f"[red]✗[/red] {exc}")
        raise SystemExit(1)

    if tier:
        valid_tiers = {t["id"] for t in list_tiers()}
        if tier not in valid_tiers:
            console.print(f"[red]✗[/red] Unknown tier '{tier}'. Valid tiers: {', '.join(sorted(valid_tiers))}")
            raise SystemExit(1)

    hw = detect_hardware()

    if as_json:
        import json as _json

        payload = [
            {
                **m.to_dict(),
                "fit": evaluate_fit(m, hw),
            }
            for m in options
        ]
        console.print_json(data=payload)
        return

    console.print(
        f"[bold cyan]ONYX Model Catalog[/bold cyan] [dim](catalog {catalog_version()})[/dim]\n"
        f"Host: {hw.os_name} {hw.architecture} | {hw.cpu_cores} cores | {hw.ram_gb} GB RAM | "
        f"{hw.disk_free_gb} GB free disk | "
        f"GPU: {hw.cuda_device_name + f' ({hw.cuda_vram_gb} GB)' if hw.has_cuda else ('Apple MPS' if hw.has_mps else 'CPU only')}"
    )

    table = Table(title="Downloadable Models by Size Tier")
    table.add_column("ID", style="cyan", no_wrap=True)
    table.add_column("Tier", style="magenta")
    table.add_column("Params", justify="right")
    table.add_column("Download", justify="right")
    table.add_column("RAM", justify="right")
    table.add_column("VRAM", justify="right")
    table.add_column("Disk", justify="right")
    table.add_column("Train", justify="right")
    table.add_column("Fits", justify="center")
    table.add_column("Speed", style="dim")

    for m in options:
        fit = evaluate_fit(m, hw)
        vram = f"{m.vram_gb:g} GB" if m.vram_gb > 0 else "none"
        table.add_row(
            m.id,
            m.tier_label or m.tier,
            f"{m.params_b:g}B",
            f"{m.download_gb:g} GB",
            f"{m.ram_gb:g} GB",
            vram,
            f"{m.disk_gb:g} GB",
            f"{m.train_ram_gb:g} GB",
            _fit_mark(fit["eligible"]),
            m.speed_class,
        )

    console.print(table)
    console.print(
        "\nNext: [cyan]onyx models recommend[/cyan] · [cyan]onyx models info <id>[/cyan] · "
        "[cyan]onyx models download <id>[/cyan] · [cyan]onyx models use <id>[/cyan]"
    )


@models.command("info")
@click.argument("model_id")
def models_info(model_id):
    """Show full requirements, license, and commands for one model."""
    from onyx.models.catalog import download_plan, evaluate_fit, get_model

    try:
        m = get_model(model_id)
    except KeyError as exc:
        console.print(f"[red]✗[/red] {exc}")
        raise SystemExit(1)

    hw = detect_hardware()
    fit = evaluate_fit(m, hw)

    table = Table(title=f"{m.name} ({m.id})")
    table.add_column("Property", style="cyan")
    table.add_column("Value", style="green")
    table.add_row("Tier", f"{m.tier_label} ({m.tier})")
    table.add_row("Base model", f"{m.family} · {m.params_b:g}B parameters")
    table.add_row("License", m.license + (" (gated, needs HF token)" if m.gated else ""))
    table.add_row("Context window", f"{m.context_window:,} tokens")
    table.add_row("Download size", f"{m.download_gb:g} GB (Q4_K_M)")
    table.add_row("Disk required", f"{m.disk_gb:g} GB free")
    table.add_row("Inference RAM", f"{m.ram_gb:g} GB")
    table.add_row("Inference VRAM", f"{m.vram_gb:g} GB" if m.vram_gb > 0 else "Not required (CPU/MPS ok)")
    table.add_row("Training RAM", f"{m.train_ram_gb:g} GB")
    table.add_row("Training VRAM", f"{m.train_vram_gb:g} GB" if m.train_vram_gb > 0 else "Not required")
    table.add_row("Speed class", m.speed_class)
    table.add_row("Fits this host", "Yes" if fit["eligible"] else "No: " + "; ".join(fit["reasons"]))
    table.add_row("Can train here", "Yes" if fit["can_train"] else "No (needs more RAM/VRAM)")
    table.add_row("Best for", ", ".join(m.best_for))
    table.add_row("Notes", m.notes)
    console.print(table)

    for backend in ("ollama", "hf"):
        try:
            plan = download_plan(m, backend=backend)
            console.print(f"\n[bold]{backend.upper()}[/bold]: [cyan]{plan['display']}[/cyan]  [dim]({plan['notes']})[/dim]")
        except ValueError:
            pass

    qt = m.quick_train or {}
    console.print(
        f"\nQuick training defaults: epochs={qt.get('epochs')} batch={qt.get('batch_size')} "
        f"seq_len={qt.get('max_seq_len')} max_steps={qt.get('max_steps')} budget={qt.get('minutes')} min"
    )


@models.command("recommend")
@click.option("--training", is_flag=True, help="Only recommend models this host can fine-tune")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON")
def models_recommend(training, as_json):
    """Recommend model sizes based on detected hardware."""
    from onyx.models.catalog import recommend_models

    hw = detect_hardware()
    results = recommend_models(hw=hw, limit=3, training=training)

    if as_json:
        console.print_json(data=results)
        return

    console.print(
        f"[bold cyan]Hardware:[/bold cyan] {hw.ram_gb:g} GB RAM, "
        f"{hw.disk_free_gb:g} GB free disk, "
        f"{('CUDA ' + str(hw.cuda_vram_gb) + ' GB') if hw.has_cuda else ('Apple MPS' if hw.has_mps else 'CPU only')}"
    )

    for item in results:
        m = item["model"]
        tag = "[green]RECOMMENDED[/green]" if item["recommended"] else "[dim]also fits[/dim]"
        if item["verdict"] == "below_minimum":
            tag = "[yellow]BELOW MINIMUM - smallest available[/yellow]"
        console.print(
            f"\n{tag} [bold]{m['name']}[/bold] ([cyan]{m['id']}[/cyan])\n"
            f"  Download {m['download_gb']:g} GB · Needs {m['ram_gb']:g} GB RAM, "
            f"{m['vram_gb']:g} GB VRAM, {m['disk_gb']:g} GB disk · Train RAM {m['train_ram_gb']:g} GB\n"
            f"  Why: quality {m['quality']}/5, {m['speed_class']} speed, {m['notes']}"
        )
        if item["fit"]["reasons"]:
            console.print(f"  [yellow]Shortfalls:[/yellow] {'; '.join(item['fit']['reasons'])}")


@models.command("download")
@click.argument("model_id")
@click.option("--backend", default="auto", type=click.Choice(["auto", "ollama", "hf"]), show_default=True)
@click.option("--dry-run", is_flag=True, help="Print the download command without executing it")
def models_download(model_id, backend, dry_run):
    """Download a model from the catalog by id (e.g. apex-light)."""
    import shutil
    import subprocess
    from onyx.models.catalog import download_plan, get_model

    try:
        m = get_model(model_id)
        plan = download_plan(m, backend=backend)
    except (KeyError, ValueError) as exc:
        console.print(f"[red]✗[/red] {exc}")
        raise SystemExit(1)

    console.print(f"[bold cyan]Downloading {m.name}[/bold cyan] (~{plan['estimated_download_gb']:g} GB)")
    console.print(f"Command: [cyan]{plan['display']}[/cyan]")
    console.print(f"[dim]{plan['notes']}[/dim]")

    if dry_run:
        console.print("[yellow]Dry run - nothing downloaded.[/yellow]")
        return

    if plan["backend"] == "ollama":
        if not shutil.which("ollama"):
            console.print("[red]✗[/red] `ollama` is not installed. Install it from https://ollama.com/download then re-run.")
            raise SystemExit(1)
        result = subprocess.run(plan["command"])
        if result.returncode != 0:
            console.print(f"[red]✗[/red] ollama pull failed with exit code {result.returncode}")
            raise SystemExit(result.returncode)
        console.print(f"[green]✓[/green] {m.ollama_tag} is ready. Run [cyan]onyx models use {m.id}[/cyan] to activate it.")
        return

    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        console.print("[red]✗[/red] huggingface_hub not installed. Run: pip install 'onyx-ai\\[download]'")
        raise SystemExit(1)

    path = snapshot_download(m.hf_repo)
    console.print(f"[green]✓[/green] Downloaded {m.hf_repo} to {path}")


@models.command("use")
@click.argument("model_id", required=False)
@click.option("--clear", is_flag=True, help="Remove saved model selection")
def models_use(model_id, clear):
    """Select a catalog model as the active ONYX model."""
    from onyx.models.catalog import clear_selection, evaluate_fit, get_model, write_selection

    if clear:
        removed = clear_selection()
        console.print("[green]✓[/green] Model selection cleared." if removed else "No saved selection to clear.")
        return

    if not model_id:
        console.print("[red]✗[/red] Provide a model id or --clear.")
        raise SystemExit(1)

    try:
        m = get_model(model_id)
    except KeyError as exc:
        console.print(f"[red]✗[/red] {exc}")
        raise SystemExit(1)

    fit = evaluate_fit(m, detect_hardware())
    if not fit["eligible"]:
        console.print(f"[yellow]Warning:[/yellow] this host may not run {m.id}: {'; '.join(fit['reasons'])}")

    path = write_selection(m)
    console.print(f"[green]✓[/green] Active model set to [bold]{m.name}[/bold] ({m.id}) -> {path}")
    if m.ollama_tag:
        console.print(f"    Ollama tag: [cyan]{m.ollama_tag}[/cyan] (download with: onyx models download {m.id})")
    console.print("    Selection overrides configs/onyx.yaml model defaults. Clear with: onyx models use --clear")


@cli.command("train")
@click.option("--model", "model_id", default="apex-light", show_default=True, help="Catalog model id to fine-tune")
@click.option("--data", "data_sources", multiple=True, help="Extra file/dir to train on (repeatable)")
@click.option("--epochs", type=int, default=None, help="Override tier default epochs")
@click.option("--max-steps", type=int, default=None, help="Override tier default optimizer steps")
@click.option("--minutes", type=int, default=None, help="Wall-clock training budget in minutes")
@click.option("--device", default="auto", type=click.Choice(["auto", "cuda", "mps", "cpu"]), show_default=True)
@click.option("--max-examples", type=int, default=400, show_default=True, help="Cap training examples")
@click.option("--dry-run", is_flag=True, help="Show the training plan and missing deps without training")
def train(model_id, data_sources, epochs, max_steps, minutes, device, max_examples, dry_run):
    """Quickly fine-tune a catalog model on data already in the repo (LoRA)."""
    from onyx.learning.quick_train import DEFAULT_DATA_SOURCES, plan_quick_train, run_quick_train

    sources = list(data_sources) if data_sources else list(DEFAULT_DATA_SOURCES)

    try:
        with console.status(f"[bold cyan]Preparing dataset for {model_id}..."):
            plan = plan_quick_train(
                model_id=model_id,
                data_sources=sources,
                epochs=epochs,
                max_steps=max_steps,
                minutes=minutes,
                device=device,
                max_examples=max_examples,
            )
    except Exception as exc:
        console.print(f"[red]✗[/red] {exc}")
        raise SystemExit(1)

    table = Table(title=f"Quick Training Plan: {plan.model_id}")
    table.add_column("Setting", style="cyan")
    table.add_column("Value", style="green")
    table.add_row("Base model", plan.base_model)
    table.add_row("Dataset", f"{plan.dataset_name} ({plan.train_count} train / {plan.val_count} val)")
    table.add_row("Epochs", str(plan.epochs))
    table.add_row("Batch size", str(plan.batch_size))
    table.add_row("Max sequence length", str(plan.max_seq_len))
    table.add_row("Max optimizer steps", str(plan.max_steps))
    table.add_row("Time budget", f"{plan.minutes} min")
    table.add_row("LoRA", f"r={plan.lora_r}, alpha={plan.lora_alpha}")
    table.add_row("Device", plan.device)
    console.print(table)
    for warning in plan.warnings:
        console.print(f"[yellow]Warning:[/yellow] {warning}")

    result = run_quick_train(
        plan,
        dry_run=dry_run,
        progress=lambda msg: console.print(f"  [dim]{msg}[/dim]"),
    )

    status = result.get("status")
    if status == "planned":
        console.print("\n[yellow]Plan only - nothing trained or registered.[/yellow]")
        if result.get("missing_dependencies"):
            console.print(f"[yellow]Missing training dependencies:[/yellow] {', '.join(result['missing_dependencies'])}")
            console.print("Install them with: [cyan]pip install 'onyx-ai\\[train]'[/cyan]")
        console.print(f"Run for real with: [cyan]onyx train --model {plan.model_id} --minutes {plan.minutes}[/cyan]")
        return

    if status == "blocked":
        console.print(f"[red]✗[/red] {result['message']}")
        console.print(f"Missing: {', '.join(result['missing_dependencies'])}")
        console.print(f"Fix: [cyan]{result['install']}[/cyan]")
        raise SystemExit(1)

    report = result["report"]
    console.print(
        f"[green]✓[/green] Trained {report['model_id']} for {report['steps']} steps on {report['device']} "
        f"in {report['duration_seconds']}s (stopped by: {report['stopped_by']}).\n"
        f"    Loss: {report['first_loss']} -> {report['final_loss']} | Trainable params: {report['trainable_parameters']:,}\n"
        f"    Checkpoint: [bold]{report['checkpoint_id']}[/bold] at data/learning/checkpoints/{report['checkpoint_id']}"
    )


def main():
    cli()


if __name__ == "__main__":
    main()
