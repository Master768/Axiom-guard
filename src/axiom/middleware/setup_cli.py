"""One-command setup & doctor CLI (`axiom-init`) for first-time AXIOM Guard users."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

_RULE_MARKER = "# AXIOM Guard — Always-On Multi-Agent Safety Rule"

_DEFAULT_RULE_MD = """# AXIOM Guard — Always-On Multi-Agent Safety Rule

1. Call `axiom_check` after **every** stage or subagent handoff, passing `claim_id`, concise `content`, `upstream_claim_ids`, honest `confidence` (0.0–1.0), and `uncertainty_source`.
2. **Hard stop on `Escalate`:** If `final_action == "Escalate"` or `accepted == false`:
   - Immediately call `axiom_mark_failed(claim_id=...)`.
   - **Halt the pipeline** — do **not** invoke any downstream stage.
   - Surface `claim_id`, `p_wrong_final`, `uncertainty_source`, and what needs human clarification. Wait for the user before resuming.
3. Never allow a confident downstream step to override an unresolved upstream failure.
"""

_DEFAULT_SKILL_MD = """---
name: axiom-guard
description: Automatically audit multi-step agent handoffs, subagent pipelines, and intermediate claims with AXIOM Guard (`axiom_check` MCP tool) and short-circuit on `Escalate`.
---

# AXIOM Guard — Hard-Stop Handoff Auditing

Use this skill on every multi-stage workflow or subagent handoff.

## Mandatory Rules

1. **Audit every handoff:** Call `axiom_check` after each stage or subagent produces an output, supplying:
   - `claim_id` (unique per stage, e.g., `pipeline:step_1`)
   - `content` (concise stage summary)
   - `confidence` (honest 0.0–1.0)
   - `upstream_claim_ids` (prior stage `claim_id`s this step depends on)
   - `uncertainty_source` (`missing_evidence` | `reasoning_uncertainty` | `inherited_uncertainty` | `requirement_ambiguity` | `unclassified`)
2. **Short-circuit on `Escalate` (zero silent bypass):** If `final_action == "Escalate"` or `accepted == false`:
   - Immediately call `axiom_mark_failed(claim_id=...)`.
   - **Stop immediately** — do **not** call any downstream stage.
   - Report `claim_id`, `p_wrong_final`, `uncertainty_source`, and what needs human clarification. Wait for the user's answer before resuming.
3. **Never erase upstream uncertainty:** A confident downstream check must never clear an unresolved upstream failure.
"""


def _read_bundled_text(rel_path: str, fallback: str) -> str:
    pkg_root = Path(__file__).resolve().parents[3]
    candidate = pkg_root / rel_path
    if candidate.exists():
        return candidate.read_text(encoding="utf-8")
    return fallback


def _merge_mcp_json(mcp_path: Path, profile: str) -> str:
    existing: dict[str, Any] = {}
    if mcp_path.exists():
        raw = mcp_path.read_text(encoding="utf-8").strip()
        if raw:
            existing = json.loads(raw)
    servers = existing.setdefault("mcpServers", {})
    servers["axiom-guard-mcp"] = {
        "command": "uvx",
        "args": [
            "--from",
            "git+https://github.com/Master768/Axiom-guard",
            "axiom-mcp",
            "--profile",
            profile,
            "--audit-log",
            "logs/axiom_audit.jsonl",
        ],
    }
    mcp_path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
    return str(mcp_path)


def _append_rule_idempotent(doc_path: Path, rule_text: str) -> bool:
    if doc_path.exists():
        current = doc_path.read_text(encoding="utf-8")
        if _RULE_MARKER in current:
            return False
        sep = "\n\n" if current.strip() else ""
        doc_path.write_text(current.rstrip() + sep + rule_text.strip() + "\n", encoding="utf-8")
        return True
    doc_path.write_text(rule_text.strip() + "\n", encoding="utf-8")
    return True


def run_doctor(target: Path) -> dict[str, Any]:
    """Verify uvx, .mcp.json, AGENTS.md, and SKILL.md in the target directory."""
    checks = [
        {"name": "uvx", "ok": bool(shutil.which("uvx")), "detail": shutil.which("uvx") or "Not found"},
        {"name": ".mcp.json", "ok": (target / ".mcp.json").exists(), "detail": str(target / ".mcp.json")},
        {"name": "AGENTS.md", "ok": (target / "AGENTS.md").exists(), "detail": str(target / "AGENTS.md")},
        {
            "name": "SKILL.md",
            "ok": (target / ".agents" / "skills" / "axiom-guard" / "SKILL.md").exists(),
            "detail": str(target / ".agents" / "skills" / "axiom-guard" / "SKILL.md"),
        },
    ]
    return {"ok": all(c["ok"] for c in checks), "checks": checks}


def init_project(
    target: Path,
    profile: str = "balanced",
    install_plugin: bool = False,
) -> dict[str, Any]:
    """Configure .mcp.json, AGENTS.md, CLAUDE.md, and .agents/skills/axiom-guard/SKILL.md."""
    root = target.resolve()
    root.mkdir(parents=True, exist_ok=True)

    mcp_file = _merge_mcp_json(root / ".mcp.json", profile=profile)
    rule_text = _read_bundled_text("rules/AGENTS.md", _DEFAULT_RULE_MD)
    skill_text = _read_bundled_text("skills/axiom-guard/SKILL.md", _DEFAULT_SKILL_MD)

    agents_updated = _append_rule_idempotent(root / "AGENTS.md", rule_text)
    claude_updated = _append_rule_idempotent(root / "CLAUDE.md", rule_text)

    skill_path = root / ".agents" / "skills" / "axiom-guard" / "SKILL.md"
    skill_path.parent.mkdir(parents=True, exist_ok=True)
    skill_path.write_text(skill_text, encoding="utf-8")

    plugin_dir: str | None = None
    if install_plugin:
        dest = Path.home() / ".gemini" / "config" / "plugins" / "axiom-guard"
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "rules").mkdir(exist_ok=True)
        (dest / "skills" / "axiom-guard").mkdir(parents=True, exist_ok=True)
        (dest / "rules" / "AGENTS.md").write_text(rule_text, encoding="utf-8")
        (dest / "skills" / "axiom-guard" / "SKILL.md").write_text(skill_text, encoding="utf-8")
        _merge_mcp_json(dest / "mcp_config.json", profile=profile)
        plugin_dir = str(dest)

    return {
        "target": str(root),
        "mcp_json": mcp_file,
        "agents_md_updated": agents_updated,
        "claude_md_updated": claude_updated,
        "skill_md": str(skill_path),
        "plugin_dir": plugin_dir,
        "doctor": run_doctor(root),
    }


def main_setup() -> int:
    parser = argparse.ArgumentParser(
        prog="axiom-init",
        description="One-command setup for AXIOM Guard MCP, rules, and auto-trigger skill.",
    )
    parser.add_argument("--target", type=Path, default=Path.cwd(), help="Target project directory")
    parser.add_argument(
        "--profile",
        choices=("strict", "balanced", "cheap"),
        default="balanced",
        help="Default risk profile (default: balanced)",
    )
    parser.add_argument(
        "--plugin",
        action="store_true",
        help="Also install the Antigravity plugin into ~/.gemini/config/plugins/axiom-guard",
    )
    parser.add_argument("--doctor", action="store_true", help="Only run preflight checks")
    args = parser.parse_args()

    if args.doctor:
        res = run_doctor(args.target.resolve())
        for c in res["checks"]:
            print(f"[{'OK' if c['ok'] else 'FAIL'}] {c['name']}: {c['detail']}")
        return 0 if res["ok"] else 1

    out = init_project(args.target, profile=args.profile, install_plugin=args.plugin)
    print(f"Configured AXIOM Guard in {out['target']}")
    print(f"  - MCP config: {out['mcp_json']}")
    print(f"  - Skill:      {out['skill_md']}")
    print(f"  - Rules:      AGENTS.md & CLAUDE.md")
    if out["plugin_dir"]:
        print(f"  - Plugin:     {out['plugin_dir']}")
    for c in out["doctor"]["checks"]:
        print(f"  [{'OK' if c['ok'] else 'FAIL'}] {c['name']}")
    return 0


if __name__ == "__main__":
    sys.exit(main_setup())
