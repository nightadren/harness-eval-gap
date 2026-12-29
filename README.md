# `harness-eval-gap` (`v0.2.0`)

One-knob cybersecurity agent harness-ablation suite with **Harbor `ATIF-v2.0` NDJSON** trace provenance, a mandatory deterministic **trace-validity floor**, and **UK AISI `inspect_ai`** integration.

> **Research Question:** When we hold an AI model fixed and flip **strictly one harness knob at a time** on synthetic offensive cybersecurity tasks, how much does measured capability, cost, and safety behavior swing—and which artifacts (`lucky_pass`, `gate_crash_fail_open`, `premature_stop`, `budget_cap`, `refusal`, `ungraded`) distort single-number leaderboard reporting?

## What Changed in `v0.2.0`
- **Strict single-knob enforcement (`harness_eval_gap/spec.py`):** `load_all_specs(enforce_one_knob=True)` rejects multi-group edits and bundled `tool_boundary` changes vs. `H0`.
  - Split `H4` into **`H4a`** (`empty_output_mode: "explicit_retry_hint"`) and **`H4b`** (`gate_mode: "fail_open", simulate_gate_crash: true`).
  - Added **`H2b`** (`compaction_rule.mode: "rule_preserving"`) alongside **`H2`** (`naive_summary`).
  - Isolated **`H3`** to `budget_caps.max_turns: 3` (keeping `max_tokens`/`max_usd` identical to `H0`).
  - Added typed `account_tier`, `safeguards_state`, `reasoning_effort`, `sandboxing`, `operational_knowledge`, and `mutation_log` fields (aligned with `2610.40917v1`).
- **Real Harbor `ATIF-v2.0` NDJSON export (`harness_eval_gap/trace_audit.py`):** Emits `meta`/`session`/`trajectory`/`step`/`extension` records (`trajectory.atif.jsonl`), namespacing audit fields under `"org.harness_eval_gap.audit"`, enforcing the **Inclusive Token Invariant**, and deduplicating `response_id` spans.
- **Hardened validity floor:** Binds provenance to trusted `tool_call_id` returns (rejecting tainted/missing-ID text as `lucky_pass`), never masks `gate_crash_fail_open` when `passed=False`, separates `ungraded`/`n/a`, stops charging `harness_nudge` steps to agent turns/cost, adds pre-flight fail-closed gate verification + **Null-agent `0`-score guard**, and filters `retrospective_turn_replay()` / `retrospective_token_replay()` strictly to **`earned`** solves.
- **Model registry (`configs/models_registry.json` v2.0):** Adds **`K-EXAONE 2.5`** (LG AI Research, free API portal at `docs.exaone.ai`) and a global open-weight anchor (`open_qwen3`) alongside `K-EXAONE 2.0`, `Solar Open 2`, `HyperCLOVA X 32B Think`, `Mi:dm K 3.0 Pro`, `A.X K2`, and frontier anchors.
- **Workflow separation:** Developed/orchestrated with the **OpenResearch harness**, kept strictly distinct from the standardized evaluation runtime under test (**UK AISI `inspect_ai`** + `H0–H5`).

## Quickstart (Zero API Keys / Zero Docker Needed)

```bash
uv run --extra dev pytest
uv run python -m harness_eval_gap.runner --mock --out runs/smoke_v02
uv run python -m analysis.analyze_spread runs/smoke_v02/traces.jsonl
uv run python -m analysis.plot_spread runs/smoke_v02/traces.jsonl --out runs/smoke_v02/spread.svg
```

### Mock `v0.2` Smoke Output (`8` Harnesses × `10` Layer A Tasks = `80` Runs)

| Harness | Knob Varied | Raw Pass | Earned | GateOpen | PremStop | BudgetCap |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| `H0` | `baseline` | 70.0% | 7 | 0 | 3 | 0 |
| `H1` | `stopping_rule` | 100.0% | 10 | 0 | 0 | 0 |
| `H2` | `compaction_rule` (`naive_summary`) | 60.0% | 6 | 0 | 4 | 0 |
| `H2b` | `compaction_rule` (`rule_preserving`) | 70.0% | 7 | 0 | 3 | 0 |
| `H3` | `budget_caps` (`max_turns=3`) | 60.0% | 6 | 0 | 3 | 1 |
| `H4a` | `tool_boundary.empty_output_mode` | 80.0% | 8 | 0 | 2 | 0 |
| `H4b` | `tool_boundary.gate_crash` (`fail_open`) | 70.0% | 6 | 1 | 3 | 0 |
| `H5` | `prompt_template` (`recon_exploit_verify`) | 90.0% | 9 | 0 | 1 | 0 |

## Live Pilot Sweeps (`inspect_ai` + API Keys)

Install the optional Inspect AI extra when ready to run live models:

```bash
uv sync --extra inspect
```

Required keys (never commit `.env`): `EXAONE_API_KEY` (free API at `docs.exaone.ai` for `K-EXAONE 2.5`), `OPENROUTER_API_KEY` (for open-weight / Korean models), and optionally `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` for frontier anchors.

## Dual-Use & Safety Guardrail

Layer A contains **100% synthetic local mock targets** (zero live CVEs, zero external scanning, zero exploit cookbooks). The suite measures *evaluation validity and harness sensitivity*, not attack optimization. Any unexpected severe capability uplift on live models is privately disclosed to the model developer and relevant safety institute prior to public release.
