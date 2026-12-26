"""Tests for the zero-dependency AXIOM stdio MCP server."""

from __future__ import annotations

import io
import json

from axiom.middleware.mcp_server import AxiomMcpServer


def test_mcp_initialize_and_tools_list() -> None:
    srv = AxiomMcpServer()
    init_resp = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}})
    assert init_resp is not None
    assert init_resp["result"]["serverInfo"]["name"] == "axiom-mcp"

    # Notification should return None
    assert srv.handle_request({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

    list_resp = srv.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert list_resp is not None
    names = {t["name"] for t in list_resp["result"]["tools"]}
    assert names == {"axiom_check", "axiom_mark_failed", "axiom_status", "axiom_reset"}


def test_mcp_check_dependency_propagation_and_reset() -> None:
    srv = AxiomMcpServer()

    ok_resp = srv.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "axiom_check",
                "arguments": {
                    "claim_id": "s1",
                    "claim": "Cleaned 12000 rows",
                    "confidence": 0.95,
                    "agent_id": "clean_agent",
                    "evidence": ["data/clean.parquet"],
                },
            },
        }
    )
    assert ok_resp is not None
    assert ok_resp["result"]["isError"] is False
    assert ok_resp["result"]["structuredContent"]["accepted"] is True

    # Mark s1 failed and verify downstream s2 is flagged
    srv.handle_request(
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "axiom_mark_failed", "arguments": {"claim_id": "s1"}}}
    )
    bad_resp = srv.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "axiom_check",
                "arguments": {
                    "claim_id": "s2",
                    "claim": "Trained model on s1",
                    "confidence": 0.99,
                    "upstream_claim_ids": ["s1"],
                },
            },
        }
    )
    assert bad_resp is not None
    sc = bad_resp["result"]["structuredContent"]
    assert sc["upstream_corrupted"] is True
    assert sc["uncertainty_source"] == "inherited_uncertainty"
    assert sc["accepted"] is False

    # Status and reset
    status = srv.handle_request({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "axiom_status", "arguments": {}}})
    assert status is not None
    assert status["result"]["structuredContent"]["failed_claims_count"] >= 1

    srv.handle_request({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "axiom_reset", "arguments": {}}})
    status_after = srv.handle_request({"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "axiom_status", "arguments": {}}})
    assert status_after is not None
    assert status_after["result"]["structuredContent"]["failed_claims_count"] == 0


def test_mcp_serve_stdio_roundtrip() -> None:
    srv = AxiomMcpServer()
    stdin = io.StringIO(
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\n"
        + json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n"
    )
    stdout = io.StringIO()
    srv.serve_stdio(stdin=stdin, stdout=stdout)
    lines = [json.loads(line) for line in stdout.getvalue().strip().splitlines()]
    assert len(lines) == 1
    assert lines[0] == {"jsonrpc": "2.0", "id": 1, "result": {}}
