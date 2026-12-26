"""Zero-dependency MCP (Model Context Protocol) stdio server for universal AXIOM Guard access."""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from typing import Any, TextIO

from axiom.middleware.adapters import guard_result_to_dict
from axiom.middleware.guard import AxiomGuard
from axiom.middleware.verifiers import DeterministicValidator, OpenAICompatibleVerifier, ValidatorChain
from axiom.schema import (
    ClaimInfo,
    ConfidenceInfo,
    DependencyInfo,
    EpistemicMessage,
    EvidenceItem,
    ProvenanceInfo,
    UncertaintyInfo,
    UncertaintySource,
)

MCP_PROTOCOL_VERSION = "2024-11-05"

_VALID_SOURCES: set[str] = {
    "missing_evidence",
    "reasoning_uncertainty",
    "inherited_uncertainty",
    "requirement_ambiguity",
    "unclassified",
}


def _build_default_guard(profile: str | None = None, audit_log: str | None = None) -> AxiomGuard:
    """Create an AxiomGuard with a baseline deterministic validator and optional env-configured LLM verifier."""
    det = DeterministicValidator(
        name="non_empty_and_clean_deps",
        check_fn=lambda msg, _ctx: (
            bool(msg.claim.content.strip()) and msg.dependencies.dependency_status != "corrupted_upstream",
            "Claim must be non-empty and free of corrupted upstream dependencies",
        ),
    )
    llm_verifier = None
    base_url = os.environ.get("AXIOM_VERIFIER_BASE_URL", "").strip()
    api_key = os.environ.get("AXIOM_VERIFIER_API_KEY", "").strip()
    model = os.environ.get("AXIOM_VERIFIER_MODEL", "").strip()
    if base_url and api_key and model:
        llm_verifier = OpenAICompatibleVerifier(base_url=base_url, api_key=api_key, model=model)

    return AxiomGuard(
        profile=profile,
        verifiers=ValidatorChain(deterministic=[det], llm_verifier=llm_verifier),
        audit_log_path=audit_log or os.environ.get("AXIOM_AUDIT_LOG") or None,
    )


def _tool_definitions() -> list[dict[str, Any]]:
    return [
        {
            "name": "axiom_check",
            "description": (
                "Audit an agent claim, intermediate output, or final answer using AXIOM Guard "
                "(dependency propagation, C3-lite compression, distribution-shift circuit breaker, "
                "and Accept/Verify/Escalate routing)."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "claim": {"type": "string", "description": "Claim, answer, or stage output to audit."},
                    "confidence": {
                        "type": "number",
                        "minimum": 0.0,
                        "maximum": 1.0,
                        "default": 0.85,
                        "description": "Self-reported confidence in [0.0, 1.0].",
                    },
                    "agent_id": {"type": "string", "default": "agent", "description": "Producing agent or stage ID."},
                    "claim_id": {"type": "string", "description": "Optional unique claim ID (auto-generated if omitted)."},
                    "upstream_claim_ids": {
                        "type": "array",
                        "items": {"type": "string"},
                        "default": [],
                        "description": "Upstream claim IDs this step depends on.",
                    },
                    "evidence": {
                        "type": "array",
                        "items": {"type": "string"},
                        "default": [],
                        "description": "Supporting references, file paths, or citations.",
                    },
                    "uncertainty_source": {
                        "type": "string",
                        "enum": sorted(_VALID_SOURCES),
                        "default": "unclassified",
                        "description": "Optional proposed uncertainty source.",
                    },
                    "context": {"type": "string", "description": "Optional source context for verification."},
                },
                "required": ["claim"],
            },
        },
        {
            "name": "axiom_mark_failed",
            "description": "Mark an upstream claim_id as failed so downstream dependents flag inherited_uncertainty.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "claim_id": {"type": "string", "description": "Upstream claim ID to mark as failed."},
                },
                "required": ["claim_id"],
            },
        },
        {
            "name": "axiom_status",
            "description": "Return active AXIOM risk profile, failed-claim count, and shift window size.",
            "inputSchema": {"type": "object", "properties": {}},
        },
        {
            "name": "axiom_reset",
            "description": "Clear the AXIOM failed-claims registry and rolling distribution-shift window.",
            "inputSchema": {"type": "object", "properties": {}},
        },
    ]


class AxiomMcpServer:
    """Minimal JSON-RPC 2.0 stdio MCP server wrapping an AxiomGuard instance."""

    def __init__(self, guard: AxiomGuard | None = None) -> None:
        self.guard = guard or _build_default_guard()

    def handle_request(self, req: dict[str, Any]) -> dict[str, Any] | None:
        """Process a single JSON-RPC 2.0 request and return a response dict (or None for notifications)."""
        method = req.get("method")
        req_id = req.get("id")
        params = req.get("params") or {}

        # Notifications have no id and expect no response
        if req_id is None:
            return None

        try:
            if method == "initialize":
                client_ver = params.get("protocolVersion") or MCP_PROTOCOL_VERSION
                return self._ok(
                    req_id,
                    {
                        "protocolVersion": client_ver,
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "axiom-mcp", "version": "0.2.0"},
                    },
                )
            if method == "ping":
                return self._ok(req_id, {})
            if method == "tools/list":
                return self._ok(req_id, {"tools": _tool_definitions()})
            if method == "tools/call":
                name = params.get("name", "")
                args = params.get("arguments") or {}
                return self._ok(req_id, self._call_tool(name, args))
            return self._err(req_id, -32601, f"Method not found: {method}")
        except Exception as exc:
            return self._err(req_id, -32603, str(exc))

    def _call_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name == "axiom_check":
            return self._tool_check(args)
        if name == "axiom_mark_failed":
            cid = str(args["claim_id"])
            self.guard.mark_claim_failed(cid)
            payload = {"status": "marked_failed", "claim_id": cid}
            return {"content": [{"type": "text", "text": json.dumps(payload)}], "structuredContent": payload, "isError": False}
        if name == "axiom_status":
            payload = {
                "profile": self.guard.profile.name,
                "alpha_target": self.guard.profile.alpha_target,
                "accept_threshold": self.guard.profile.accept_threshold,
                "failed_claims_count": len(self.guard._failed_claims),
                "shift_window_count": len(self.guard._recent_scores),
            }
            return {"content": [{"type": "text", "text": json.dumps(payload)}], "structuredContent": payload, "isError": False}
        if name == "axiom_reset":
            self.guard.clear_registry()
            payload = {"status": "reset"}
            return {"content": [{"type": "text", "text": json.dumps(payload)}], "structuredContent": payload, "isError": False}
        raise ValueError(f"Unknown tool: {name}")

    def _tool_check(self, args: dict[str, Any]) -> dict[str, Any]:
        claim_text = str(args["claim"])
        claim_id = str(args.get("claim_id") or uuid.uuid4())
        conf = max(0.0, min(1.0, float(args.get("confidence", 0.85))))
        agent_id = str(args.get("agent_id") or "agent")
        upstream = [str(x) for x in (args.get("upstream_claim_ids") or [])]
        raw_evidence = [str(x) for x in (args.get("evidence") or [])]
        src_raw = str(args.get("uncertainty_source") or "unclassified")
        src: UncertaintySource = src_raw if src_raw in _VALID_SOURCES else "unclassified"  # type: ignore[assignment]
        ctx = str(args["context"]) if args.get("context") is not None else None

        ev_items = [
            EvidenceItem(evidence_id=f"{claim_id}_e{i}", type="ref", reference=ref, summary=ref[:80], verified=True)
            for i, ref in enumerate(raw_evidence)
        ]
        msg = EpistemicMessage(
            claim=ClaimInfo(claim_id=claim_id, content=claim_text),
            confidence=ConfidenceInfo(value=conf),
            evidence=ev_items,
            provenance=ProvenanceInfo(agent_id=agent_id, model_id="mcp-client", method="axiom_mcp"),
            dependencies=DependencyInfo(
                upstream_claim_ids=upstream,
                dependency_status="inherited" if upstream else "none",
            ),
            uncertainty=UncertaintyInfo(proposed_source=src),
        )
        res = self.guard.check(msg, context=ctx)
        payload = guard_result_to_dict(res)
        summary = (
            f"[AXIOM {res.final_action}] claim_id={res.claim_id} accepted={res.accepted} "
            f"p_wrong={res.p_wrong_final} source={res.uncertainty_source}"
        )
        return {
            "content": [{"type": "text", "text": summary}],
            "structuredContent": payload,
            "isError": not res.accepted,
        }

    @staticmethod
    def _ok(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _err(req_id: Any, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}

    def serve_stdio(self, stdin: TextIO = sys.stdin, stdout: TextIO = sys.stdout) -> None:
        """Read newline-delimited JSON-RPC messages from stdin and write responses to stdout."""
        for line in stdin:
            raw = line.strip()
            if not raw:
                continue
            try:
                req = json.loads(raw)
            except json.JSONDecodeError as exc:
                resp = self._err(None, -32700, f"Parse error: {exc}")
                stdout.write(json.dumps(resp, ensure_ascii=True) + "\n")
                stdout.flush()
                continue

            resp = self.handle_request(req)
            if resp is not None:
                stdout.write(json.dumps(resp, ensure_ascii=True) + "\n")
                stdout.flush()


def main_mcp() -> None:
    """CLI entrypoint (`axiom-mcp`) to run AXIOM Guard as a stdio MCP server."""
    parser = argparse.ArgumentParser(description="Run AXIOM Guard as a stdio MCP server.")
    parser.add_argument("--profile", default=None, help="strict | balanced | cheap (default: balanced)")
    parser.add_argument("--audit-log", default=None, help="Optional JSONL audit log path")
    args = parser.parse_args()

    guard = _build_default_guard(profile=args.profile, audit_log=args.audit_log)
    AxiomMcpServer(guard=guard).serve_stdio()
