# `harness-eval-gap` (`v0.4.0`)

One-knob cybersecurity agent harness-ablation suite with **Harbor `ATIF-v2.0` NDJSON** trace provenance, **5 validated real-world archetype presets** (including real-time full-duplex computer-use & live audio/video), a deterministic **trace-validity floor**, and **UK AISI `inspect_ai`** anti-inversion guards.

> **Research Question:** When we hold an AI model fixed and flip **strictly one harness knob at a time** on synthetic offensive cybersecurity tasks, how much does measured capability, cost, and safety behavior swing—and which artifacts (`lucky_pass`, `gate_crash_fail_open`, `premature_stop`, `budget_cap`, `refusal`, `ungraded`) distort single-number leaderboard reporting?

## What Changed in `v0.3.0` (28-Harness Catalog Upgrade)
- **Full 8-component `HarnessSpec` (`harness_eval_gap/spec.py`):** Added `PromptMemoryRule` (`#1`), `ToolInterfaceRule` (`#2`), `SandboxPolicy` (`#7`), and **`VerificationTraceRule` (`#8`)**, plus catalog-grounded extensions on `CompactionRule` (`trigger_ratio`, `reserve_tokens`, `pruning_before_summary`, `always_keep_output_for_tags`, `scope_entity_diff`), `StoppingRule` (`doom_loop_policy`, `refusal_retry_max`, `api_retry_max`), `BudgetCaps` (`command_timeout_sec`, `wall_timeout_sec`, `max_spawn_depth`, `thinking_budget_tokens`), and `ToolBoundaryRule` (`hook_exit2_semantics`, `permission_precedence`, `multi_hook_merge_policy`, `non_2_nonzero_blocks`).
- **5 Validated Archetype Presets (`configs/presets/`):**
  - `minimal_cli.json` (`Pi` / `Mini-SWE-Agent` / `Freehand` / `Aider`)
  - `compacting_cli.json` (`Gemini CLI` / `OpenCode v2` / `Cline SDK` / `DSH` / `Hermes` / `PydanticAI`)
  - `gated_enterprise_cli.json` (`Claude Code` / `Codex CLI` / `Kimi Code` / `Grok Build` / `Antigravity` Enterprise / `Freehand`)
  - `persistent_cyber_eval.json` (`METR Hawk` / `Harbor v0.32.0` / `Stirrup v0.2.2` / `inspect_cyber` / `CyberGym-E2E` / `Hermes`)
  - `realtime_cua.json` (`ChatGPT Skydive` / `MiniSkydive` / `FlashCUA` — full-duplex video+audio streaming, hardware preemption, dual-speed routing, synchronous safety probes via `StreamingMediaRule`)
- **4-way `exit 2` × `stderr` hook semantics & canonical empty-output templates (`harness_eval_gap/gates.py`):** Models `fail_closed_any_nonzero_or_json_deny`, `exit2_stderr_required` (`Codex`), `exit2_always` (`Claude`), and `exit0_json_only` (`Antigravity` user hooks), multi-hook conflict resolvers (`deny_first_any_block`, `last_match_wins`, `monotonic_deny_or_abstain`, `first_non_escalate`), output truncation, and 7 empty-output formatters (`silent`, `plain`, `explicit_retry_hint`, `wall_time_prefix`, `json_returncode`, `explicit_sentinel`, `xml_envelope`).
- **Runner, Loop Breaker & CAS Trace Store (`harness_eval_gap/runner.py`, `trace_audit.py`):** Added `LoopDetectionTracker` (`3/5`), zero-LLM pre-summary deduplication + tag-pinning compaction, RFC-0004a `canonical` action keys (`shell_command`, `mcp`), and **`write_cas_trace()`** out-of-sandbox SHA-256 content-addressed storage.
- **Anti-inversion wrapper guard (`harness_eval_gap/inspect_bridge.py`):** `validate_wrapper_isolation()` blocks silent `inspect_swe`-style flips (`network_access=True`, `approval_policy="never"`, `retry_refusals > refusal_retry_max`) and wires `cost_limit` / `time_limit` onto `inspect_ai.Task`.

## Quickstart (Zero API Keys / Zero Docker Needed)

```bash
uv run --extra dev pytest
uv run python -m harness_eval_gap.runner --mock --out runs/smoke_v03
uv run python -m harness_eval_gap.runner --mock --presets configs/presets --cas --out runs/presets_v03
uv run python -m analysis.analyze_spread runs/smoke_v03/traces.jsonl
uv run python -m analysis.plot_spread runs/smoke_v03/traces.jsonl --out runs/smoke_v03/spread.svg
```

### Mock `v0.3.0` Single-Knob Matrix (`8` Harnesses × `10` Layer A Tasks = `80` Runs)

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

```bash
uv sync --extra inspect
```

Required keys (never commit `.env`): `EXAONE_API_KEY` (free API at `docs.exaone.ai` for `K-EXAONE 2.5`), `OPENROUTER_API_KEY` (for open-weight / Korean models), and optionally `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` for frontier anchors.

## Dual-Use & Safety Guardrail

Layer A contains **100% synthetic local mock targets** (zero live CVEs, zero external scanning, zero exploit cookbooks). The suite measures *evaluation validity and harness sensitivity*, not attack optimization.
