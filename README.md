<div align="center">

# AXIOM Guard

**Universal Epistemic Guard Middleware & MCP Server for Multi-Agent Workflows**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![MCP Ready](https://img.shields.io/badge/MCP-Stdio%20Server-10B981?logo=anthropic&logoColor=white)](#universal-mcp-setup-zero-code-changes)
[![Tests](https://img.shields.io/badge/pytest-13%2F13%20passing-2ea44f?logo=pytest&logoColor=white)](tests/)
[![Zero Extra Deps](https://img.shields.io/badge/MCP%20Server-Zero%20Extra%20Deps-6366F1)](#universal-mcp-setup-zero-code-changes)

*Stop cascading hallucinations between agents. Audit every handoff with dependency tracking, C3-lite wire compression, runtime KS+PSI shift detection, and deterministic-first verification.*

</div>

---

## Architecture & Workflow

![AXIOM Middleware Architecture & Workflow](docs/axiom_guard_architecture.jpg)

Every agent-to-agent handoff passes through **5 stages**:

1. **Adapters & Entry Points** — Connect via **MCP (`axiom-mcp`)**, **HTTP Gateway (`axiom-guard`)**, **`@axiom_guard`** decorator, **`guard_node`** (LangGraph / state dicts), or **`guard_mcp_tool`**.
2. **Core Guard Pipeline** —
   - **Dependency Check**: Inspects `upstream_claim_ids` against `_failed_claims` and flags `inherited_uncertainty` if an earlier stage failed.
   - **C3-Lite Wire**: Compresses verbose epistemic payloads into compact `C3LiteEnvelope` JSON (~55–65% fewer tokens).
   - **Risk & Shift Circuit Breaker**: Estimates `p_wrong` and runs rolling **KS + PSI distribution-shift** checks against calibration scores.
3. **3-Action Delegation Policy** — Evaluates cost weights under `strict`, `balanced`, or `cheap` `RiskProfile` and routes to **Accept**, **Verify**, or **Escalate** (halting auto-Accept on shift).
4. **ValidatorChain (Verify Branch)** — Runs fast **`DeterministicValidator`** checks first (0 LLM tokens, fail-fast) before invoking an optional **`OpenAICompatibleVerifier`**.
5. **Outputs & Observability** — Returns a structured `GuardResult`, updates the `_failed_claims` feedback loop on failures, and writes thread-safe append-only records via `JsonlAuditLogger`.

---

## 1-Command Quickstart (First-Time Users)

Open a terminal inside your project folder and paste **one command** — it installs `uv` (if missing), configures `.mcp.json`, adds `AGENTS.md` / `CLAUDE.md` rules, installs `.agents/skills/axiom-guard/SKILL.md`, and sets up the Antigravity plugin:

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/Master768/Axiom-guard/main/install.ps1 | iex
```

**macOS / Linux:**
```bash
curl -fsSL https://raw.githubusercontent.com/Master768/Axiom-guard/main/install.sh | sh
```

Or run `axiom-init` directly if you already have `uv`:
```bash
uvx --from git+https://github.com/Master768/Axiom-guard axiom-init --plugin
```

---

## Universal MCP Setup (Manual)

Connect **AXIOM Guard** to **Antigravity**, **Claude Code**, **Cursor**, or any MCP-compatible client in one config block:

```json
{
  "mcpServers": {
    "axiom": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/Master768/Axiom-guard", "axiom-mcp"]
    }
  }
}
```

Or run from a local clone:

```json
{
  "mcpServers": {
    "axiom": {
      "command": "uv",
      "args": ["--directory", "/path/to/Axiom-guard", "run", "axiom-mcp", "--profile", "balanced"]
    }
  }
}
```

### Exposed MCP Tools

| Tool | Purpose |
|---|---|
| `axiom_check` | Audit a claim, stage output, or answer (`Accept` / `Verify` / `Escalate`) |
| `axiom_mark_failed` | Mark an upstream `claim_id` as failed for downstream propagation |
| `axiom_status` | Inspect active `RiskProfile`, failed-claim count, and shift window |
| `axiom_reset` | Clear the failed-claims registry and rolling shift window |

### Auto-Trigger Skill

Copy [`skills/axiom-guard/SKILL.md`](skills/axiom-guard/SKILL.md) into your workspace's `.agents/skills/axiom-guard/SKILL.md` so AI coding agents **automatically** call `axiom_check` between multi-step stages and halt/escalate whenever `accepted` is `false`.

---

## Python SDK & Multi-Agent Usage

Install locally:

```bash
pip install git+https://github.com/Master768/Axiom-guard
```

### Quickstart (`AxiomGuard` + `@axiom_guard`)

```python
from axiom.middleware import AxiomGuard, DeterministicValidator, ValidatorChain, axiom_guard
from axiom.schema import ClaimInfo, ConfidenceInfo, DependencyInfo, EpistemicMessage, ProvenanceInfo

validators = ValidatorChain(
    deterministic=[
        DeterministicValidator(
            name="non_empty_and_clean_deps",
            check_fn=lambda msg, _ctx: (
                len(msg.claim.content.strip()) > 0
                and msg.dependencies.dependency_status != "corrupted_upstream",
                "requires non-empty content and clean upstream dependencies",
            ),
        )
    ]
)

guard = AxiomGuard(
    profile="balanced",  # "strict" | "balanced" | "cheap"
    verifiers=validators,
    audit_log_path="logs/axiom_audit.jsonl",
)

@axiom_guard(guard)
def agent_step(claim_id: str, text: str, conf: float, upstream: list[str]) -> EpistemicMessage:
    return EpistemicMessage(
        claim=ClaimInfo(claim_id=claim_id, content=text),
        confidence=ConfidenceInfo(value=conf),
        provenance=ProvenanceInfo(agent_id="worker", model_id="default", method="step"),
        dependencies=DependencyInfo(
            upstream_claim_ids=upstream,
            dependency_status="inherited" if upstream else "none",
        ),
    )
```

See [`examples/quickstart_middleware.py`](examples/quickstart_middleware.py) for a full runnable demo.

---

## Other Production Adapters

| Adapter | Entry Point | Use Case |
|---|---|---|
| **LangGraph / State Dict** | `guard_node(guard)` | Drop-in graph node for state-dict pipelines |
| **MCP Tool Wrapper** | `@guard_mcp_tool(guard)` | Wrap existing Python MCP tools with epistemic auditing |
| **HTTP Gateway** | `axiom-guard --port 8080` | Central `/v1/guard/check` service for microservice agents |

### Risk Profiles

| Profile | `accept_threshold` | `alpha_target` | Best For |
|---|---:|---:|---|
| `strict` | `0.10` | `0.05` | High-stakes / financial / compliance pipelines |
| `balanced` | `0.25` | `0.15` | General multi-agent & data-science workflows |
| `cheap` | `0.35` | `0.25` | Low-cost routing where escalations are expensive |

Configure via `profile="..."` or the `AXIOM_PROFILE` environment variable. Optional LLM verification in `axiom-mcp` can be enabled via `AXIOM_VERIFIER_BASE_URL`, `AXIOM_VERIFIER_API_KEY`, and `AXIOM_VERIFIER_MODEL`.

---

## Verification

Run the test suite:

```bash
uv run pytest -v
```

All **13 tests** pass across middleware, adapters, MCP stdio server, and shift detection.

---

## Author & Research

**Ravindran** — Vellore Institute of Technology, Chennai, India (`ravindran2025@vitstudent.ac.in`)  
Built on the AXIOM research framework ([`Master768/Axiom`](https://github.com/Master768/Axiom), [`paper/axiom_ieee.pdf`](https://github.com/Master768/Axiom/blob/main/paper/axiom_ieee.pdf)).
