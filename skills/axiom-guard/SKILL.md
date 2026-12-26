---
name: axiom-guard
description: >-
  Automatically audit multi-step agent workflows, data-science pipelines, and
  subagent handoffs using AXIOM Guard (`axiom_check` MCP tool). Trigger whenever
  passing intermediate claims, metrics, code, or conclusions between stages or
  before finalizing a multi-step goal.
---

# AXIOM Auto-Trigger Guard

Whenever the user gives a multi-step goal, data-science workflow, or task involving intermediate agent/tool handoffs:

1. **Audit every stage handoff** by calling the `axiom_check` MCP tool with:
   - `claim`: concise summary or structured JSON of the stage's output
   - `confidence`: estimated reliability in `[0.0, 1.0]`
   - `agent_id`: stage or subagent name (e.g. `"ingest"`, `"clean"`, `"train"`, `"report"`)
   - `upstream_claim_ids`: list of `claim_id`s from prior stages this step relies on
   - `evidence`: supporting file paths, test outputs, or citations
   - `context`: optional grounding context when verification is needed
2. **Respect the decision**:
   - `Accept` (`accepted: true`): proceed to the next stage, passing the returned `claim_id` in `upstream_claim_ids`.
   - `Verify`: run a deterministic check (test, schema, assertion) or supply `context` and re-check.
   - `Escalate` (`accepted: false`): **halt** downstream propagation and ask the user for clarification or confirmation.
3. **Never silently ignore a failed claim**: if a stage fails outside `axiom_check`, call `axiom_mark_failed` with its `claim_id` so downstream stages automatically flag `inherited_uncertainty`.
