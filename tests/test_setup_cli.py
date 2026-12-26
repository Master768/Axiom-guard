"""Tests for the one-command `axiom-init` setup CLI."""

import json
from pathlib import Path

from axiom.middleware.setup_cli import init_project, run_doctor


def test_init_project_merges_mcp_and_is_idempotent(tmp_path: Path) -> None:
    mcp_path = tmp_path / ".mcp.json"
    mcp_path.write_text(json.dumps({"mcpServers": {"other": {"command": "echo"}}}), encoding="utf-8")

    res1 = init_project(tmp_path, profile="strict", install_plugin=False)
    assert res1["agents_md_updated"] is True
    assert res1["claude_md_updated"] is True
    assert (tmp_path / ".agents" / "skills" / "axiom-guard" / "SKILL.md").exists()

    data = json.loads(mcp_path.read_text(encoding="utf-8"))
    assert "other" in data["mcpServers"]
    assert "axiom-guard-mcp" in data["mcpServers"]
    assert "--profile" in data["mcpServers"]["axiom-guard-mcp"]["args"]
    assert "strict" in data["mcpServers"]["axiom-guard-mcp"]["args"]

    # Second run must not duplicate AGENTS.md or CLAUDE.md rules
    res2 = init_project(tmp_path, profile="strict", install_plugin=False)
    assert res2["agents_md_updated"] is False
    assert res2["claude_md_updated"] is False

    doc = run_doctor(tmp_path)
    assert any(c["name"] == ".mcp.json" and c["ok"] for c in doc["checks"])
    assert any(c["name"] == "SKILL.md" and c["ok"] for c in doc["checks"])
