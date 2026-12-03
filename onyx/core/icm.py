"""Deterministic ICM (Interpretable Context Methodology) 5-layer stage runner & hard gate."""

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple

from onyx.models.base import ModelAdapter


DEFAULT_MAX_STAGE_TOKENS = 8000


@dataclass
class ICMStatusRow:
    stage: str
    latest_output: str
    status: str  # PASS | FAIL | MISSING
    next_action: str
    reasons: List[str] = field(default_factory=list)


@dataclass
class ICMStageContext:
    stage_name: str
    system_prompt: str
    input_prompt: str
    loaded_files: List[str]
    missing_inputs: List[str]
    estimated_tokens: int
    output_target: Optional[str] = None


@dataclass
class ICMRunResult:
    stage_name: str
    status: str  # PASS | FAIL | MISSING_INPUT
    content: str
    output_path: Optional[str] = None
    reasons: List[str] = field(default_factory=list)
    estimated_tokens: int = 0


def validate_output_text(text: str) -> Tuple[bool, List[str]]:
    """Verify a stage output artifact is non-empty, cited, and has no unresolved MISSING_INPUT."""
    reasons: List[str] = []
    stripped = text.strip()
    if not stripped:
        return False, ["Output is empty"]
    if "MISSING_INPUT:" in stripped:
        reasons.append("Contains unresolved MISSING_INPUT marker")
    if "## Uncertainties" not in stripped:
        reasons.append("Missing required '## Uncertainties' section")
    has_citation = bool(
        re.search(r"(https?://\S+|`[^`]+\.(md|py|json|yaml|txt|csv)`|\S+/\S+\.\w+)", stripped)
    )
    if not has_citation:
        reasons.append("No file path or URL citation detected")
    return len(reasons) == 0, reasons


class ICMStageRunner:
    """Single-agent, file-grounded ICM stage executor with <= 8,000 token budget."""

    def __init__(self, workspace_root: Path, max_tokens: int = DEFAULT_MAX_STAGE_TOKENS):
        self.workspace_root = Path(workspace_root)
        self.max_tokens = min(DEFAULT_MAX_STAGE_TOKENS, max_tokens)

    def _latest_output(self, output_dir: Path) -> Optional[Path]:
        if not output_dir.exists():
            return None
        files = [p for p in output_dir.iterdir() if p.is_file() and not p.name.startswith(".")]
        if not files:
            return None
        return max(files, key=lambda p: p.stat().st_mtime)

    def status(self) -> List[ICMStatusRow]:
        """Scan stages/*/output/ and return deterministic status rows."""
        stages_dir = self.workspace_root / "stages"
        if not stages_dir.exists():
            return []

        rows: List[ICMStatusRow] = []
        for stage_dir in sorted(p for p in stages_dir.iterdir() if p.is_dir()):
            latest = self._latest_output(stage_dir / "output")
            if latest is None:
                rows.append(
                    ICMStatusRow(
                        stage=stage_dir.name,
                        latest_output="(none)",
                        status="MISSING",
                        next_action=f"Run {stage_dir.name} and review output/",
                    )
                )
                continue

            ok, reasons = validate_output_text(latest.read_text(encoding="utf-8"))
            rel = str(latest.relative_to(self.workspace_root))
            if ok:
                rows.append(
                    ICMStatusRow(
                        stage=stage_dir.name,
                        latest_output=rel,
                        status="PASS",
                        next_action=f"Review {rel} and approve next stage",
                    )
                )
            else:
                rows.append(
                    ICMStatusRow(
                        stage=stage_dir.name,
                        latest_output=rel,
                        status="FAIL",
                        next_action=f"Fix {rel} before advancing",
                        reasons=reasons,
                    )
                )
        return rows

    def format_status_table(self) -> str:
        """Render the walk-test status table in Markdown."""
        rows = self.status()
        if not rows:
            return f"MISSING_INPUT: No stages found under {self.workspace_root / 'stages'}"
        lines = [
            "Stage | Latest Output File | Check Status | Next Human Action Needed",
            "--- | --- | --- | ---",
        ]
        for r in rows:
            status_col = r.status if not r.reasons else f"{r.status} ({'; '.join(r.reasons)})"
            lines.append(f"{r.stage} | {r.latest_output} | {status_col} | {r.next_action}")
        return "\n".join(lines)

    def _extract_input_paths(self, stage_context_md: str) -> List[str]:
        """Extract relative file paths from the ## Inputs markdown table."""
        paths: List[str] = []
        in_inputs = False
        for line in stage_context_md.splitlines():
            stripped = line.strip()
            if stripped.startswith("## Inputs"):
                in_inputs = True
                continue
            if in_inputs and stripped.startswith("## "):
                break
            if in_inputs and stripped.startswith("|") and not stripped.startswith("| :---"):
                cells = [c.strip() for c in stripped.strip("|").split("|")]
                if not cells or cells[0].lower().startswith("file"):
                    continue
                for match in re.findall(r"`([^`]+)`", cells[0]):
                    if "/" in match or match.endswith(".md"):
                        paths.append(match)
        return paths

    def _extract_output_target(self, stage_context_md: str) -> Optional[str]:
        """Extract the primary output file path from ## Outputs."""
        in_outputs = False
        for line in stage_context_md.splitlines():
            stripped = line.strip()
            if stripped.startswith("## Outputs"):
                in_outputs = True
                continue
            if in_outputs and stripped.startswith("## "):
                break
            if in_outputs:
                match = re.search(r"`(stages/[^`]+)`", stripped)
                if match:
                    return match.group(1)
        return None

    def load_stage_context(
        self,
        stage_name: str,
        extra_inputs: Optional[List[str]] = None,
    ) -> ICMStageContext:
        """Load L0 + L1 + L2 + referenced L3/L4 files within the <= 8,000 token budget."""
        loaded_files: List[str] = []
        missing_inputs: List[str] = []
        sections: List[str] = []

        l0_path = self.workspace_root / "AGENTS.md"
        l1_path = self.workspace_root / "CONTEXT.md"
        l2_path = self.workspace_root / "stages" / stage_name / "CONTEXT.md"

        for label, path in [("L0 AGENTS.md", l0_path), ("L1 CONTEXT.md", l1_path), (f"L2 {stage_name}", l2_path)]:
            if not path.exists():
                missing_inputs.append(str(path))
            else:
                text = path.read_text(encoding="utf-8").strip()
                loaded_files.append(str(path.relative_to(self.workspace_root)))
                sections.append(f"### {label} (`{path.relative_to(self.workspace_root)}`)\n{text}")

        if not l2_path.exists():
            return ICMStageContext(
                stage_name=stage_name,
                system_prompt="",
                input_prompt="",
                loaded_files=loaded_files,
                missing_inputs=missing_inputs,
                estimated_tokens=0,
            )

        l2_text = l2_path.read_text(encoding="utf-8")
        output_target = self._extract_output_target(l2_text)
        ref_paths = self._extract_input_paths(l2_text)
        if extra_inputs:
            ref_paths.extend(extra_inputs)

        for rel in ref_paths:
            if rel.endswith("/"):
                continue  # Directory pointer; skip unless specific file given
            candidate = self.workspace_root / rel
            if not candidate.exists():
                missing_inputs.append(rel)
                continue
            loaded_files.append(rel)
            sections.append(f"### Input (`{rel}`)\n{candidate.read_text(encoding='utf-8').strip()}")

        combined = "\n\n".join(sections)
        max_chars = self.max_tokens * 4
        if len(combined) > max_chars:
            combined = combined[:max_chars] + "\n\n[TRUNCATED TO 8000-TOKEN BUDGET]"

        sys_prompt = sections[0] if sections else ""
        input_prompt = "\n\n".join(sections[1:]) if len(sections) > 1 else combined
        if len(input_prompt) > max_chars:
            input_prompt = input_prompt[:max_chars] + "\n\n[TRUNCATED TO 8000-TOKEN BUDGET]"

        return ICMStageContext(
            stage_name=stage_name,
            system_prompt=sys_prompt,
            input_prompt=input_prompt,
            loaded_files=loaded_files,
            missing_inputs=missing_inputs,
            estimated_tokens=max(1, (len(sys_prompt) + len(input_prompt)) // 4),
            output_target=output_target,
        )

    async def run_stage(
        self,
        stage_name: str,
        model: ModelAdapter,
        instruction: str = "",
        extra_inputs: Optional[List[str]] = None,
        auto_write: bool = False,
    ) -> ICMRunResult:
        """Execute a single ICM stage with deterministic locks and hard-gate validation."""
        ctx = self.load_stage_context(stage_name, extra_inputs=extra_inputs)
        if ctx.missing_inputs:
            missing_msg = "\n".join(f"MISSING_INPUT: {m}" for m in ctx.missing_inputs)
            return ICMRunResult(
                stage_name=stage_name,
                status="MISSING_INPUT",
                content=missing_msg,
                reasons=[f"Missing required inputs: {', '.join(ctx.missing_inputs)}"],
                estimated_tokens=ctx.estimated_tokens,
            )

        prompt = (
            f"{ctx.input_prompt}\n\n"
            f"TASK INSTRUCTION:\n{instruction or f'Execute stage {stage_name} per CONTEXT.md.'}\n\n"
            "REQUIREMENTS:\n"
            "- Cite exact file paths or URLs for every claim.\n"
            "- Include a '## Uncertainties' section.\n"
            "- Output only the stage artifact content."
        )

        resp = await model.generate(
            prompt=prompt,
            system_prompt=ctx.system_prompt,
            temperature=0.0,
            max_tokens=1500,
            top_p=0.1,
            repeat_penalty=1.05,
        )
        content = resp.content.strip()
        ok, reasons = validate_output_text(content)

        written_path: Optional[str] = None
        if ok and auto_write and ctx.output_target:
            out_file = self.workspace_root / ctx.output_target
            out_file.parent.mkdir(parents=True, exist_ok=True)
            out_file.write_text(content + "\n", encoding="utf-8")
            written_path = str(out_file)

        return ICMRunResult(
            stage_name=stage_name,
            status="PASS" if ok else "FAIL",
            content=content,
            output_path=written_path,
            reasons=reasons,
            estimated_tokens=ctx.estimated_tokens,
        )
