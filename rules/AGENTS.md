# AXIOM Guard — Always-On Multi-Agent Safety Rule

1. Call `axiom_check` after **every** stage or subagent handoff, passing `claim_id`, concise `content`, `upstream_claim_ids`, honest `confidence` (0.0–1.0), and `uncertainty_source`.
2. **Hard stop on `Escalate`:** If `final_action == "Escalate"` or `accepted == false`:
   - Immediately call `axiom_mark_failed(claim_id=...)`.
   - **Halt the pipeline** — do **not** invoke any downstream stage.
   - Surface `claim_id`, `p_wrong_final`, `uncertainty_source`, and what needs human clarification. Wait for the user before resuming.
3. Never allow a confident downstream step to override an unresolved upstream failure.
