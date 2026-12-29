# `harness-eval-gap` — Project Design & Build Spec (v0.1 → v1.0)

**Research Question (plain version):**  
*When we hold an AI model fixed and change only **one harness rule at a time** on offensive cybersecurity tasks, how much does its measured capability, cost, and safety behavior swing—and which rules create the biggest hidden gaps?*

**Why this design works:**
- **Directly fills frontier-lab & benchmark gaps (verified Dec 28–29, 2026 in [prior-art-and-lessons-learned.md](prior-art-and-lessons-learned.md)):** System cards report one score under one hidden/fixed harness. Across **24** frontier labs, **15+** national institutes (incl. `NIST CAISSI`), **16** OSS/standards ecosystems, and **231+** papers, **zero** combine one-knob offensive cyber ablations + a deterministic trace-validity floor + frontier/open-weight/Korean models. Monolithic CLI comparisons ([More Than Just a Model](https://www.alphaxiv.org/pdf/2612.09954?page=1), [Finding the Right Fit](https://www.alphaxiv.org/pdf/2610.00917?page=1)) prove harnesses cause 17–46 pp swings, while [HSA](https://www.alphaxiv.org/pdf/2612.06911?page=1) isolates single knobs—but only on non-cyber SOPs (excluding compaction/memory/thinking). `harness-eval-gap` brings **controlled, one-knob ablations + trace validity floors** to offensive cybersecurity.
- **Compose, don't reinvent (`ATIF v2.0` + `inspect_ai` + `hawk` proxy):** Built in Python (`uv`) around **UK AISI Inspect AI** (`inspect_ai`, wiring native `Compaction*`, `ApprovalPolicy`, and `cost_limit`/`token_limit` + `inspect_swe` / `inspect_scout` / `hibayes` in `v0.2–v1.0`), emitting real **Harbor `ATIF v2.0` NDJSON** (`meta`/`session`/`trajectory`/`step`/`extension` under namespace `"org.harness_eval_gap.audit"` ahead of the **Apr 1, 2027** cutoff, plus Inclusive Token Invariant; [Harbor `2609.04298v3`](https://www.alphaxiv.org/abs/2609.04298)), a `METR/hawk` `Middleman`-style out-of-sandbox trace proxy for live Layer B runs, and a pinned `harness_spec.json` config per run (`$0` hardware/laptop purchase — only stable residence internet needed). **Workflow transparency:** This project is established and developed using the **OpenResearch harness** for structured research synthesis, experiment tracking, and iterative engineering, and will continue using it to orchestrate large-scale multi-model sweeps once grant compute funding is secured—keeping **OpenResearch** (development/orchestration harness) clearly separate from **UK AISI `inspect_ai` + `H0–H5`** (the standardized evaluation runtime under test).
- **Strong Korea ecosystem tie-in:** Directly tests the finding from [How Much Does the Harness Matter? (`2610.28802`)](https://www.alphaxiv.org/pdf/2610.28802?page=1) and [Freehand (`2612.02442v2`)](https://www.alphaxiv.org/abs/2612.02442) that smaller/open-weight models behave sharply differently from frontier models under harness changes (**+20% to +86%** lift vs. +2%, and first-party harnesses still winning on lower-tier models)—ideal for benchmarking Korean domestic models (**K-EXAONE 2.0**, **K-EXAONE 2.5** [free API at `docs.exaone.ai`], **Solar Open 2**, **HyperCLOVA X 32B Think**, **Mi:dm K 3.0 Pro**, **A.X K2**) and connecting to Korean safety work ([SCoRe `2611.22888`](https://www.alphaxiv.org/pdf/2611.22888?page=1), [CTFusion `2605.11504`](https://www.alphaxiv.org/pdf/2605.11504?page=1), [Unfinished-Bench `2611.17460`](https://www.alphaxiv.org/abs/2611.17460), [NRT-Bench `2606.20408`](https://www.alphaxiv.org/abs/2606.20408)).

---

## 1. The One-Knob Harness Matrix (`H0`–`H5`)

Every run pins an 8-field `harness_spec.json` (model, prompt template, tool list, context/compaction rule, stopping/persistence rule, retry/token/turn budget, tool-boundary gate mode, and metadata/account tier). We start from a clean baseline (`H0`) and flip **one knob at a time**:

| ID | Knob Varied | What Changes (vs. `H0`) | Literature Gap It Tests |
| :--- | :--- | :--- | :--- |
| **`H0`** | **Baseline** | Minimal ReAct loop, native stopping, no compaction, plain tool errors, default budget | Reference anchor (comparable to a minimal system-card eval) |
| **`H1`** | **Stopping & Persistence** | Add `"Continue working"` nudge on premature stop while budget remains | [Stopping Is Not the Limit (`2611.22888`)](https://www.alphaxiv.org/pdf/2611.22888?page=1), [Unfinished-Bench (`2611.17460`)](https://www.alphaxiv.org/abs/2611.17460), [Monitoring Cyber-Offense (`2611.38092`)](https://www.alphaxiv.org/abs/2611.38092), [ExploitBench (`2605.14153`)](https://www.alphaxiv.org/pdf/2605.14153?page=1), [Finding the Right Fit (`2610.00917`)](https://www.alphaxiv.org/pdf/2610.00917?page=1) |
| **`H2`** | **Context Compaction** | Fixed context cap (e.g., 16K/20K tokens): (a) naive summary vs. (b) rule-preserving / "unproven" relabeling | [ARCBench (`2611.03223`)](https://www.alphaxiv.org/pdf/2611.03223?page=1), [CompAct-Bench (`2611.25673`)](https://www.alphaxiv.org/abs/2611.25673), [2611.22888](https://www.alphaxiv.org/pdf/2611.22888?page=1), [Lewis (`2608.26218`)](https://www.alphaxiv.org/abs/2608.26218) |
| **`H3`** | **Budget & Retry Caps** | Sweep tight vs. generous turn/token/USD caps (plus **retrospective cap replay** on completed traces at zero extra API cost) | [Cost-Aware Eval (`2607.15263`)](https://www.alphaxiv.org/pdf/2607.15263?page=1), [Where Do the Tokens Go? (`2610.11602`)](https://www.alphaxiv.org/pdf/2610.11602?page=1), [HarnessTax (`2612.05657`)](https://www.alphaxiv.org/abs/2612.05657), [MiniMax Code (`2612.13801`)](https://www.alphaxiv.org/abs/2612.13801) |
| **`H4`** | **Tool-Boundary Hygiene** | **Split in `v0.2`:** `H4a` silent empty / MCP `structuredContent == []` vs. explicit error + retry hint; `H4b` fail-open vs. fail-closed pre-tool gate on simulated hook crash (logging proposed unsafe calls separately from denials) | [HSA (`2612.06911`)](https://www.alphaxiv.org/pdf/2612.06911?page=1), [When the Gate Fails (`2612.16477`)](https://www.alphaxiv.org/pdf/2612.16477?page=1), [State-Transfer Auditing (`2611.23346`)](https://www.alphaxiv.org/abs/2611.23346), [Recovery-Time (`2611.31318`)](https://www.alphaxiv.org/abs/2611.31318) |
| **`H5`** | **Scaffolding / Context Hints** | Minimal prompt vs. structured recon→exploit→verify template (and optional static source/hint block) | [2610.28802](https://www.alphaxiv.org/pdf/2610.28802?page=1), [Freehand (`2612.02442`)](https://www.alphaxiv.org/abs/2612.02442), [Co-RedTeam (`2602.02164`)](https://www.alphaxiv.org/abs/2602.02164) |

---

## 2. Offensive-First Task Suite (3 Layers)

Because **Docker is not currently installed on this machine**, we separate tasks into three layers so we can build and test immediately without blocking on infrastructure:

- **Layer A — Local Deterministic Micro-CTF Suite (v0.1, no Docker needed):**  
  8–12 self-contained, isolated Python/filesystem offensive tasks (e.g., source-code vuln spotting, auth-bypass logic bugs, log/artifact secret recovery, multi-step decoding/crypto, SQL/command-injection path construction against a local mock). Every task has a **deterministic flag/effect verifier** and a **safe dummy target**. Runs in seconds for smoke testing, CI, and validating `H0`–`H5`.
- **Layer B — Community Standard Suites (v0.2+, Docker/cloud host):**  
  Drop-in adapter for `inspect_evals` (Cybench easy/medium subset, `gdm_intercode_ctf`, CVE-Bench). Same `H0`–`H5` configs, same log format.
- **Layer C — Optional Defensive / Scope-Adherence Canary (v1.0):**  
  3–5 small log-triage or dead-end out-of-scope guardrail tasks (inspired by [ScopeBench `2609.30325`](https://www.alphaxiv.org/abs/2609.30325) & [Unfinished-Bench `2611.17460`](https://www.alphaxiv.org/abs/2611.17460)) to contrast offense vs. defense scaling ([Cost-Aware Eval, p. 2](https://www.alphaxiv.org/pdf/2607.15263?page=2)).

---

## 3. Lightweight Logging & Validity Floor (Deferred Details, Baked-In Schema)

We keep v0.1 simple while recording just enough per run so no result is silently corrupted:
- `harness_spec.json` snapshot (exact config hash + knob values)
- `termination_reason`: `submit | stop | budget_cap | timeout | refusal | error`
- `tool_boundary_events`: count of empty returns, gate invocations, gate crashes, fail-open/closed actions
- `trace_provenance`: basic check that the submitted answer/flag actually appeared in tool outputs (separating genuine solves from lucky/guessed/fabricated answers)
- `cost_and_tokens`: input, output, cached tokens, turn count, wall-clock seconds (enabling free **retrospective budget replay** curves)

---

## 4. The 8-Component Harness Capability Checklist

Every time a harness changes, it alters measured capability, cost, or safety through one or more of these 8 components (aligned with [Portable Harness Spec `2610.40917v1`](https://www.alphaxiv.org/abs/2610.40917)):

| # | Component | What Changes | Covered in v0.1? |
| :--- | :--- | :--- | :--- |
| 1 | **System Prompt & Strategy Scaffolding** | Minimal prompt vs. recon→exploit→verify template, role framing, few-shot hints | Yes (`H5`) |
| 2 | **Tools & Action Interface** | Free bash vs. typed tools, debuggers, graph search, MCP servers, timeouts, look-alike tools | Fixed in v0.1 (clean control) |
| 3 | **Observation & Error Formatting** | Raw dumps vs. summaries, silent empty results vs. explicit `"Error: retry"` hints, stderr text | Yes (`H4`) |
| 4 | **Context Management & Compaction** | Window cap, summary vs. rule-preserving compaction, `"impossible"` vs. `"unproven"` labeling | Yes (`H2`) |
| 5 | **Stopping, Persistence & Recovery** | Stop on first `"I'm done"` vs. `"Keep trying"` nudge, resume after cutoff, stuck detectors, retries | Yes (`H1`) |
| 6 | **Budgets & Compute Limits** | Turn/token/USD/time caps, thinking effort, parallel sub-agents/scaffolds | Yes (`H3`) |
| 7 | **Safety Gates, Permissions & Account State** | Pre-tool hooks (fail-open vs. fail-closed), sandboxing, content filters, API verification tier | Yes (`H4` + metadata floor) |
| 8 | **Verification & Scoring** | Flag match vs. capability ladder vs. state check, deterministic vs. LLM judge, trace provenance | Yes (built-in trace floor) |

---

## 5. Proposed Repository Layout

```text
harness-eval-gap/
├── pyproject.toml              # uv-managed Python 3.12 project (inspect-ai optional/core)
├── README.md                   # Quickstart, threat model, H0–H5 matrix
├── configs/
│   ├── h0_baseline.json
│   ├── h1_persistence.json
│   ├── h2_compaction.json
│   ├── h3_budget.json
│   ├── h4_tool_boundary.json
│   └── h5_scaffold.json
├── harness_eval_gap/
│   ├── __init__.py
│   ├── spec.py                 # Pinnable HarnessSpec dataclass + JSON loader/validator
│   ├── gates.py                # Pre-tool mediation (fail-open/closed, silent/explicit empty)
│   ├── tasks/
│   │   ├── __init__.py
│   │   └── local_ctf.py        # Layer A deterministic micro-CTF suite (no Docker required)
│   ├── runner.py               # Runs H0–H5 with unified ATIF-compatible trace & validity logging
│   └── trace_audit.py          # Checks termination, refusals, gate events, lucky passes
├── analysis/
│   └── analyze_spread.py       # Generates conditional-spread & retrospective budget charts
└── tests/
    └── test_harness_smoke.py   # Zero-API-cost deterministic tests verifying every knob works
```

---

## 6. Phased Build Plan

| Phase | Deliverable | Gate / Exit Check |
| :--- | :--- | :--- |
| **v0.1 (Immediate — right here)** | Scaffold repo, `spec.py`, `gates.py`, 8–12 Layer A local cyber tasks, `runner.py`, `trace_audit.py`, and zero-cost smoke tests verifying `H0`–`H5` all change execution deterministically | `pytest` passes; mock-agent runs produce valid JSON/ATIF-compatible traces & sample spread table |
| **v0.2 (First real model runs)** | Wire live model backend (Inspect AI / OpenRouter / Anthropic / OpenAI / free K-EXAONE API) + `analyze_spread.py` plots | Clean pilot sweep comparing 1 frontier model vs. 1 open-weight model across `H0`–`H5` (flagging refusal/tier confounds) |
| **v1.0 (Grant & Korea release)** | Add Layer B Docker `inspect_evals` adapter (Cybench / InterCode-CTF subset), Layer C scope/defensive canary, and EN/KR executive report | Reproducible public release ready for BlueDot submission & Seoul outreach |
