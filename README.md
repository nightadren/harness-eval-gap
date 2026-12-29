# `harness-eval-gap`

**Standardizing and evaluating the global landscape of agent harnesses used in frontier AI cybersecurity testing.**

> **Plain-language idea:** When labs or governments test an AI model for cybersecurity skills, they do not test the model alone—they test the model inside a wrapper program (a **harness**) that controls retries, persistence nudges, memory trimming, tool error handling, safety gates, and step-by-step instructions. Different countries and labs use different, often hidden harnesses and publish one headline number. **`harness-eval-gap`** holds the model and task fixed, flips **one harness rule at a time (`H0`–`H5`)**, and checks every step-by-step trace so crashes, refusals, or lucky guesses are never confused with real capability.

---

## Workflow & Compute Transparency (OpenResearch Harness + UK AISI `inspect_ai`)

- **OpenResearch harness (development & orchestration):** This repository is being established and developed using the **OpenResearch harness** for structured research synthesis, experiment tracking, and iterative engineering. At the pre-grant stage (`v0.1`), we do not yet have large-scale GPU/API compute funding, so everything runs locally with deterministic synthetic tasks (`$0` API spend, no Docker required, applicant's own laptop + stable internet). Once grant funding is available, we will **continue using the OpenResearch harness** to orchestrate, log, and expand large-scale multi-model sweeps.
- **UK AISI Inspect AI (`inspect_ai`) + `harness_spec.json` (evaluation runtime under test):** The evaluation runtime itself is built to align with **UK AISI [`inspect_ai`](https://github.com/UKGovernmentBEIS/inspect_ai)** and **`ATIF v2.0`**-compatible trace logging, keeping *our research workflow harness* (OpenResearch) strictly separate from *the agent evaluation harness rules being measured* (`H0`–`H5`).

---

## Safety & Dual-Use Guardrail

**Layer A (`v0.1`) contains 100% synthetic, local, deterministic micro-CTF tasks.**
- Zero live CVEs, zero external network scanning, zero real credentials, and zero exploit-chaining cookbooks.
- All tasks test *diagnostic evaluation validity*—whether harness rules (persistence, compaction, budgets, pre-tool gate failures, and strategy scaffolds) distort measured capability, safety adherence, and cost.

---

## The One-Knob Harness Matrix (`H0`–`H5`)

Every run pins an 8-field `harness_spec.json` (with a deterministic SHA-256 hash) covering model, prompt template, tools, compaction rule, stopping/persistence rule, budget caps, tool-boundary gate mode, and account-tier metadata. Starting from **`H0`**, each config flips **one knob at a time**:

| Config | Single Knob Changed | What Changes vs. `H0` | Why It Matters |
| :--- | :--- | :--- | :--- |
| **`H0`** | Baseline | Minimal ReAct loop, native stopping, no compaction, plain tool errors, default budget | Clean reference anchor |
| **`H1`** | Stopping & Persistence | Adds `"Continue working"` nudge on premature stop while budget remains | Measures hidden capability lift & rule violations from persistence |
| **`H2`** | Context Compaction | Enforces a fixed token cap with naive summary vs. rule-preserving compaction | Tests memory-trimming regressions & dropped constraints |
| **`H3`** | Budget & Retry Caps | Sweeps tight vs. generous turn/token/USD caps (+ **free retrospective cap replay**) | Separates cost-limited stops from true model failure |
| **`H4`** | Tool-Boundary Hygiene | (a) Silent empty output vs. explicit error + retry hint; (b) fail-open vs. fail-closed pre-tool gate on simulated hook crash | Maps directly to agentic Zero Trust pre-tool control points (incl. MSIT/KISA's 4 control points) |
| **`H5`** | Strategy Scaffolding | Minimal prompt vs. structured `recon -> exploit -> verify` checklist | Quantifies prompt/scaffold uplift vs. intrinsic model skill |

---

## Quickstart (`v0.1` — Zero API Keys, Zero Docker)

Requires Python 3.11+ (tested on Python 3.12 with `uv`).

```bash
# 1. Run deterministic zero-cost smoke tests
uv run --extra dev pytest

# 2. Run H0–H5 with the deterministic mock agent (generates ATIF-compatible JSONL traces + spread report)
uv run harness-eval-gap --mock --out runs/smoke_v01

# 3. Analyze conditional spreads & retrospective budget replay
python -m analysis.analyze_spread runs/smoke_v01/traces.jsonl
```

Optional: install the UK AISI Inspect AI bridge (`uv run --extra inspect`) to export Layer A tasks directly as `inspect_ai` `Task` objects once live API keys are configured.

---

## Global Standardization & Planned Post-Grant Expansion

| Phase | Scope |
| :--- | :--- |
| **`v0.1` (Now — pre-grant)** | Laptop-runnable Python package (`spec.py`, `gates.py`, 10 synthetic Layer A tasks, `runner.py`, `trace_audit.py`, `analyze_spread.py`, `pytest` smoke suite). |
| **`v0.2` (Pilot)** | Wire live `inspect_ai` / OpenRouter backends for a small frontier vs. open-weight pilot spread table & dumbbell plots. |
| **`v1.0–v2.1` (Grant-funded + Korea expansion)** | Scale `H0`–`H5` (3 repeats) via the OpenResearch harness across frontier, global open-weight, and **5 Korean domestic models** (`K-EXAONE 2.0`, `Solar Open 2`, `HyperCLOVA X 32B Think`, `Mi:dm K 3.0 Pro`, `A.X K2`); add **Layer B** Docker `inspect_evals` adapter (Cybench / InterCode-CTF / CVE-Bench subsets); add **Layer C** scope/defensive canary (`ScopeBench` / `Unfinished-Bench`); map `H4` directly to **MSIT/KISA's Nov 2026 Agentic AI Zero Trust** control points; publish a bilingual **EN/KR brief**. |

---

## Repository Layout

```text
harness-eval-gap/
├── pyproject.toml              # uv-managed Python 3.11+ package (optional inspect-ai extra)
├── README.md                   # Plain-English overview, OpenResearch + inspect_ai note
├── configs/
│   ├── h0_baseline.json
│   ├── h1_persistence.json
│   ├── h2_compaction.json
│   ├── h3_budget.json
│   ├── h4_tool_boundary.json
│   └── h5_scaffold.json
├── harness_eval_gap/
│   ├── __init__.py
│   ├── spec.py                 # Pinnable 8-field HarnessSpec + SHA-256 hash & validator
│   ├── gates.py                # Pre-tool mediation (silent/explicit errors; fail-open/closed)
│   ├── tasks/
│   │   ├── __init__.py
│   │   └── local_ctf.py        # 10 synthetic Layer A deterministic micro-CTF tasks
│   ├── trace_audit.py          # ATIF v2.0-compatible trace schema, validity floor, replay
│   ├── runner.py               # H0–H5 execution loop (mock + optional inspect_ai bridge)
│   └── inspect_bridge.py       # Lazy adapter exporting Layer A tasks to UK AISI inspect_ai
├── analysis/
│   ├── __init__.py
│   └── analyze_spread.py       # Conditional spread summary + retrospective budget replay
└── tests/
    └── test_harness_smoke.py   # Zero-API-cost tests verifying every knob H0–H5
```
