"""Tests for ONYX deterministic runtime locks, IdentityEngine, ICM runner, BaseAgent tool loop, and VPS channels."""

import importlib.util
from pathlib import Path
from fastapi.testclient import TestClient

from onyx.agents.base import AgentTask, BaseAgent, TaskStatus
from onyx.api.server import create_app
from onyx.channels.gateway import ChannelManager, DiscordBotClient, split_message
from onyx.config import ChannelsConfig, load_config
from onyx.core.icm import ICMStageRunner
from onyx.core.identity import IdentityEngine
from onyx.core.orchestrator import OnyxCore
from onyx.models.mock import MockModelAdapter
from onyx.tools.base import Tool, ToolResult
from onyx.tools.registry import ToolRegistry


def _load_tool(name: str, rel_path: str):
    path = Path(__file__).resolve().parent.parent / rel_path
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class _EchoTool(Tool):
    name = "echo_tool"
    description = "Echoes input"
    parameters = {"type": "object", "properties": {"val": {"type": "string"}}, "required": ["val"]}

    async def execute(self, val: str = "") -> ToolResult:
        return ToolResult(success=True, output=f"OBSERVED_OUTPUT:{val}")


class _ToolTestAgent(BaseAgent):
    name = "tool_test_agent"
    allowed_tools = ["echo_tool"]


def test_runtime_locks_in_config():
    cfg = load_config()
    assert cfg.models.temperature <= 0.1
    assert cfg.models.top_p <= 0.1
    assert cfg.models.repeat_penalty == 1.05
    assert cfg.models.context_window <= 8000
    assert cfg.models.lmstudio_base_url == "http://localhost:1234/v1"
    assert "lmstudio" in cfg.models.fallback_order


def test_identity_engine_merges_qla_htc_and_zero_hallucination_lock():
    engine = IdentityEngine()
    prompt = engine.compose_system_instructions()
    assert "QUANTUM LEAP ADVANTAGE (QLA)" in prompt
    assert "HIGH TICKET CLOSING (HTC)" in prompt
    assert "ZERO-HALLUCINATION LOCK" in prompt
    assert "MISSING_INPUT:" in prompt
    assert "## Uncertainties" in prompt
    assert "## Check" in prompt


def test_icm_calc_tool():
    calc = _load_tool("icm_calc", "data/workspaces/main/_tools/calc.py")
    assert calc.eval_expr("100 * 1.15 - 15") == 100.0
    assert calc.main(["margin", "--revenue", "1000", "--cost", "350"]) == 0
    assert calc.main(["margin", "--revenue", "0", "--cost", "100"]) == 1


def test_icm_check_gate_tool(tmp_path: Path):
    gate = _load_tool("icm_gate", "data/workspaces/main/_tools/check_gate.py")

    good = tmp_path / "good.md"
    good.write_text(
        "# Brief\n- Fact from `shared/report.md`.\n\n## Uncertainties\n- None.\n",
        encoding="utf-8",
    )
    ok, reasons = gate.validate_output_file(good)
    assert ok, reasons

    bad = tmp_path / "bad.md"
    bad.write_text("MISSING_INPUT: shared/report.md\n", encoding="utf-8")
    ok_bad, reasons_bad = gate.validate_output_file(bad)
    assert not ok_bad
    assert any("MISSING_INPUT" in r for r in reasons_bad)


async def test_base_agent_feeds_tool_observations_into_next_step():
    model = MockModelAdapter()
    model.register_response(
        "Return final",
        '```json\n{"action": "echo_tool", "arguments": {"val": "42"}}\n```',
    )
    model.register_response("OBSERVED_OUTPUT:42", "Final answer grounded in OBSERVED_OUTPUT:42")

    tools = ToolRegistry()
    tools.register(_EchoTool())
    agent = _ToolTestAgent(model=model, tools=tools, max_iterations=4)

    res = await agent.execute_task(AgentTask(goal="Return final"))
    assert res.status == TaskStatus.COMPLETED
    assert "OBSERVED_OUTPUT:42" in (res.result or "")


async def test_icm_stage_runner_and_core_status(tmp_path: Path):
    ws_root = Path(__file__).resolve().parent.parent / "data" / "workspaces" / "main"
    runner = ICMStageRunner(workspace_root=ws_root)
    table = runner.format_status_table()
    assert "01-research" in table

    # Fail-closed check: 01-research requires transcripts.md and report.md
    ctx = runner.load_stage_context("01-research")
    assert ctx.estimated_tokens <= 8000
    assert "transcripts.md" in ctx.missing_inputs

    model = MockModelAdapter()
    model.register_response(
        "TASK INSTRUCTION:",
        "# Research Brief\n- Verified from `_config/voice_and_rules.md`.\n\n## Uncertainties\n- None.\n",
    )
    fail_closed = await runner.run_stage("01-research", model=model)
    assert fail_closed.status == "MISSING_INPUT"

    # Build a minimal valid workspace in tmp_path to verify PASS + auto_write
    (tmp_path / "AGENTS.md").write_text("# L0", encoding="utf-8")
    (tmp_path / "CONTEXT.md").write_text("# L1", encoding="utf-8")
    stage_dir = tmp_path / "stages" / "01-research"
    (stage_dir / "output").mkdir(parents=True)
    (stage_dir / "CONTEXT.md").write_text(
        "# Stage 01\n## Inputs\n| File | Why |\n| :--- | :--- |\n| `notes.md` | source |\n## Outputs\n- `stages/01-research/output/research_brief.md`\n",
        encoding="utf-8",
    )
    (tmp_path / "notes.md").write_text("Verified fact.", encoding="utf-8")
    tmp_runner = ICMStageRunner(workspace_root=tmp_path)
    pass_res = await tmp_runner.run_stage("01-research", model=model, auto_write=True)
    assert pass_res.status == "PASS"
    assert pass_res.output_path is not None

    core = OnyxCore()
    await core.initialize()
    status_reply = await core.process_message("status")
    assert "01-research" in status_reply


async def test_discord_and_webhook_channels():
    assert split_message("a" * 2500, limit=1900) == ["a" * 1900, "a" * 600]

    async def echo_handler(msg: str) -> str:
        return f"ONYX:{msg}"

    bot = DiscordBotClient(
        bot_token="fake",
        handler=echo_handler,
        command_prefix="!onyx",
        allowed_channel_ids=["123"],
    )
    bot.bot_user_id = "999"
    assert bot.extract_prompt({"author": {"bot": True, "id": "1"}, "channel_id": "123", "content": "hi"}) is None
    assert bot.extract_prompt({"author": {"bot": False, "id": "1"}, "channel_id": "999", "content": "!onyx status"}) is None
    assert bot.extract_prompt({"author": {"bot": False, "id": "1"}, "channel_id": "123", "content": "!onyx status"}) == "status"

    mgr = ChannelManager(ChannelsConfig(), handler=echo_handler)
    wh = await mgr.handle_webhook(source="discord", sender="lakshit", message="status")
    assert wh["response"] == "ONYX:status"


def test_api_icm_and_channels_endpoints():
    core = OnyxCore()
    app = create_app(core=core)
    with TestClient(app) as client:
        r1 = client.get("/api/v1/icm/status")
        assert r1.status_code == 200
        assert "01-research" in r1.json()["table"]

        r2 = client.get("/api/v1/channels/status")
        assert r2.status_code == 200
        assert "discord_bot" in r2.json()

        r3 = client.post(
            "/api/v1/channels/webhook",
            json={"source": "discord", "sender": "user", "message": "status"},
        )
        assert r3.status_code == 200
        assert "01-research" in r3.json()["response"]


async def test_sandbox_permission_ask_and_approval_flow(tmp_path: Path):
    from onyx.execution.sandbox import WorkspaceSandbox

    sandbox = WorkspaceSandbox(workspace_id="perm-test", base_dir=str(tmp_path))
    # Non-whitelisted command (e.g., touch) must require permission
    blocked = await sandbox.execute_command("touch test_perm.txt")
    assert blocked.exit_code == 125
    assert "PERMISSION_REQUIRED:" in blocked.stderr
    assert not (sandbox.root / "test_perm.txt").exists()

    # After explicit approval, it executes inside the sandbox
    allowed = await sandbox.execute_command("touch test_perm.txt", approved=True)
    assert allowed.success is True
    assert (sandbox.root / "test_perm.txt").exists()

    # OnyxCore approve / deny flow
    core = OnyxCore()
    await core.initialize()
    aid = core.request_approval("terminal_run", {"command": "echo approved_ok"}, "Needs check")
    res_deny = await core.process_message(f"deny {aid}")
    assert "Denied" in res_deny

    aid2 = core.request_approval("terminal_run", {"command": "echo approved_ok"}, "Needs check")
    res_approve = await core.process_message(f"approve {aid2}")
    assert "approved_ok" in res_approve


def test_arm_cpu_training_prereq_and_kaggle_script():
    from onyx.learning.finetune import FinetuneWorkflow

    wf = FinetuneWorkflow()
    prereqs = wf.check_prerequisites()
    assert "recommended_training_target" in prereqs
    if not prereqs["has_gpu"]:
        assert prereqs["can_train"] is False
        assert prereqs["recommended_training_target"] == "kaggle_t4"

    kaggle_mod = _load_tool("kaggle_train_t4", "scripts/kaggle_train_t4.py")
    rows = kaggle_mod.load_or_build_dataset(Path("nonexistent_train.jsonl"))
    assert len(rows) >= 1
    formatted = kaggle_mod.format_chat_text(rows[0])
    assert "<|im_start|>assistant" in formatted


async def test_github_tool_importer_and_extended_arm(tmp_path: Path):
    from onyx.execution.sandbox import WorkspaceSandbox
    from onyx.tools.github_importer import GitHubToolImporter, load_external_arms

    ws = WorkspaceSandbox(workspace_id="main", base_dir=str(tmp_path / "ws"))
    reg = ToolRegistry()
    importer = GitHubToolImporter(sandbox=ws, registry=reg)

    # Without approval, cloning a GitHub repo is blocked with PERMISSION_REQUIRED
    blocked = await importer.execute(
        action="clone",
        repo_url="https://github.com/example/demo_arm.git",
        approved=False,
    )
    assert not blocked.success
    assert "PERMISSION_REQUIRED:" in (blocked.error or "")

    # Pre-populate cloned directory & test inspect + register_arm
    cloned_dir = ws.root / "external_tools" / "demo_arm"
    cloned_dir.mkdir(parents=True)
    (cloned_dir / "README.md").write_text("# Demo Arm\nPrints hello.", encoding="utf-8")
    (cloned_dir / "run.py").write_text("import sys; print('ARM_OK:' + ' '.join(sys.argv[1:]))", encoding="utf-8")

    inspected = await importer.execute(action="inspect", repo_name="demo_arm", write_skill=True)
    assert inspected.success
    assert (ws.root / "skills" / "demo_arm.md").exists()

    reg_res = await importer.execute(
        action="register_arm",
        repo_name="demo_arm",
        repo_url="https://github.com/example/demo_arm.git",
        command_prefix="python3 run.py",
        approved=True,
    )
    assert reg_res.success
    assert "ext_demo_arm" in reg.list_tools()

    # Verify persistence across restarts
    reg2 = ToolRegistry()
    loaded = load_external_arms(sandbox=ws, registry=reg2)
    assert loaded == 1
    assert "ext_demo_arm" in reg2.list_tools()
    arm_res = await reg2.execute("ext_demo_arm", {"args": "ping", "approved": True})
    assert arm_res.success and "ARM_OK:ping" in arm_res.output


def test_lazy_tool_index_and_json_cli(tmp_path: Path, capsys):
    index_path = Path(__file__).resolve().parent.parent / "data" / "workspaces" / "main" / "_tools" / "INDEX.md"
    assert index_path.is_file()
    lines = index_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) < 40
    content = "\n".join(lines)
    assert "calc" in content and "check_gate" in content and "gate_exec" in content

    import json as _json
    calc = _load_tool("icm_calc", "data/workspaces/main/_tools/calc.py")
    assert calc.main(["--json", "margin", "--revenue", "1000", "--cost", "250"]) == 0
    captured = capsys.readouterr()
    parsed = _json.loads(captured.out.strip())
    assert parsed["tool"] == "calc"
    assert parsed["profit"] == 750.0
    assert parsed["margin_pct"] == 75.0

    gate_exec = _load_tool("icm_gate_exec", "data/workspaces/main/_tools/gate_exec.py")
    # Default is dry-run
    assert gate_exec.main(
        ["write-note", "--target", "out.md", "--content", "hello"],
        workspace_root=tmp_path,
    ) == 0
    dry_out = _json.loads(capsys.readouterr().out.strip())
    assert dry_out["mode"] == "dry_run"
    assert dry_out["executed"] is False
    assert not (tmp_path / "out.md").exists()

    # --execute without --check-file is blocked
    assert gate_exec.main(
        ["write-note", "--target", "out.md", "--content", "hello", "--execute"],
        workspace_root=tmp_path,
    ) == 1
    blocked_out = _json.loads(capsys.readouterr().out.strip())
    assert blocked_out["status"] == "BLOCKED"

    # --execute with valid --check-file succeeds
    chk = tmp_path / "valid_brief.md"
    chk.write_text("# Brief\n- Source: `shared/data.md`\n\n## Uncertainties\n- None.\n", encoding="utf-8")
    assert gate_exec.main(
        ["write-note", "--target", "out.md", "--content", "hello", "--execute", "--check-file", "valid_brief.md"],
        workspace_root=tmp_path,
    ) == 0
    exec_out = _json.loads(capsys.readouterr().out.strip())
    assert exec_out["status"] == "EXECUTED"
    assert exec_out["executed"] is True
    assert (tmp_path / "out.md").read_text(encoding="utf-8") == "hello"


async def test_lazy_tool_discovery_in_base_agent():
    model = MockModelAdapter()
    model.register_response(
        "OBSERVED_STDOUT [echo_tool]",
        "Verified stdout: OBSERVED_OUTPUT:99",
    )
    model.register_response(
        "OBSERVED_STDOUT [inspect_tool:echo_tool]",
        '```json\n{"action": "echo_tool", "arguments": {"val": "99"}}\n```',
    )
    model.register_response(
        "Inspect and run",
        '```json\n{"action": "inspect_tool", "arguments": {"tool_name": "echo_tool"}}\n```',
    )

    tools = ToolRegistry()
    tools.register(_EchoTool())
    compact = tools.get_compact_index(["echo_tool"])
    assert "- echo_tool: Echoes input" in compact
    assert "properties" not in compact  # Schema not stuffed upfront

    agent = _ToolTestAgent(model=model, tools=tools, max_iterations=5)
    sys_prompt = agent.format_system_prompt(AgentTask(goal="Inspect and run"))
    assert "LAZY INDEX" in sys_prompt
    assert "inspect_tool" in sys_prompt

    res = await agent.execute_task(AgentTask(goal="Inspect and run"))
    assert res.status == TaskStatus.COMPLETED
    assert "OBSERVED_OUTPUT:99" in (res.result or "")


async def test_role_switching_user_and_workspace_context(tmp_path: Path):
    from onyx.config import load_config
    from onyx.core.role_context import RoleContextResolver

    ws_root = tmp_path / "workspaces"
    users_root = tmp_path / "users"
    (ws_root / "cvs-toolkit").mkdir(parents=True)
    (ws_root / "newark").mkdir(parents=True)
    users_root.mkdir(parents=True)

    (ws_root / "cvs-toolkit" / "CONTEXT.md").write_text("# CVS Toolkit\nFocus on retail pharma workflows.", encoding="utf-8")
    (ws_root / "newark" / "CONTEXT.md").write_text("# Newark\nFocus on Newark funnels.", encoding="utf-8")
    (users_root / "alice.md").write_text(
        "# Alice\n- Role: Deal Lead\n- Allowed Workspaces: cvs-toolkit\n- Allowed Tools: file_read\n- Voice: Crisp.\n",
        encoding="utf-8",
    )

    resolver = RoleContextResolver(workspaces_root=ws_root, users_root=users_root)
    ok_res = resolver.resolve(user_id="alice", workspace_id="cvs-toolkit")
    assert ok_res.ok is True
    assert "CVS Toolkit" in ok_res.prompt_block
    assert "Deal Lead" in ok_res.prompt_block
    assert ok_res.allowed_tools == ["file_read"]

    denied_res = resolver.resolve(user_id="alice", workspace_id="newark")
    assert denied_res.ok is False
    assert "PERMISSION_DENIED" in (denied_res.error or "")

    missing_res = resolver.resolve(user_id="bob", workspace_id="cvs-toolkit")
    assert missing_res.ok is False
    assert "MISSING_INPUT" in (missing_res.error or "")

    # Verify OnyxCore + FastAPI /api/v1/chat pass-through
    cfg = load_config()
    cfg.execution.sandbox_root = str(ws_root)
    core = OnyxCore(config=cfg)
    core.role_resolver = resolver
    await core.initialize()

    app = create_app(core=core, config=cfg)
    client = TestClient(app)
    resp = client.post(
        "/api/v1/chat",
        json={"message": "status", "user_id": "alice", "workspace_id": "newark"},
    )
    assert resp.status_code == 200
    assert "PERMISSION_DENIED" in resp.json()["response"]


def test_business_filing_system_and_output_contract(tmp_path: Path, capsys):
    import json as _json
    import shutil
    from onyx.core.output_contract import enforce_output_contract
    from onyx.core.role_context import RoleContextResolver

    # Output contract strips sycophantic openers, apologies, and trailing offers
    raw = "Sure, here's the summary: Revenue is $10,000. I'm sorry for the delay. Would you like me to send it?"
    cleaned = enforce_output_contract(raw)
    assert not cleaned.lower().startswith("sure")
    assert "I'm sorry" not in cleaned
    assert "Would you like" not in cleaned
    assert "Revenue is $10,000." in cleaned

    # Filing CLI: copy _template into tmp_path and test dry-run + execute + list + index
    repo_root = Path(__file__).resolve().parent.parent
    biz_root = tmp_path / "businesses"
    shutil.copytree(repo_root / "data" / "businesses" / "_template", biz_root / "_template")

    filing = _load_tool("icm_filing", "data/workspaces/main/_tools/filing.py")
    assert filing.main(["--json", "init", "01-acme", "--name", "Acme Corp"], businesses_root=biz_root) == 0
    dry = _json.loads(capsys.readouterr().out.strip())
    assert dry["mode"] == "dry_run"
    assert not (biz_root / "01-acme").exists()

    assert filing.main(["--json", "init", "01-acme", "--name", "Acme Corp", "--execute"], businesses_root=biz_root) == 0
    exe = _json.loads(capsys.readouterr().out.strip())
    assert exe["status"] == "EXECUTED"
    assert (biz_root / "01-acme" / "business.md").is_file()
    assert (biz_root / "01-acme" / "out").is_dir()
    assert "01-acme" in (biz_root / "INDEX.md").read_text(encoding="utf-8")

    assert filing.main(["--json", "list"], businesses_root=biz_root) == 0
    listed = _json.loads(capsys.readouterr().out.strip())
    assert listed["businesses"][0]["business_id"] == "01-acme"
    assert listed["businesses"][0]["status"] == "READY"

    # RoleContextResolver loads business_id and fails closed when missing
    resolver = RoleContextResolver(workspaces_root=tmp_path / "workspaces", businesses_root=biz_root)
    ok_biz = resolver.resolve(business_id="01-acme")
    assert ok_biz.ok is True
    assert "Acme Corp" in ok_biz.prompt_block

    missing_biz = resolver.resolve(business_id="99-nonexistent")
    assert missing_biz.ok is False
    assert "MISSING_INPUT:" in (missing_biz.error or "")
