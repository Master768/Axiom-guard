---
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
