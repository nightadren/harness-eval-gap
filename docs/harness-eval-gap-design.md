# `harness-eval-gap`: Design & Build Spec (v0.1 to v1.0)

**Plain-language research question:**
When we keep an AI model fixed and change **one harness rule at a time** on offensive cybersecurity tasks, how much do its score, cost, and safety behavior swing? And which rules create the biggest hidden gaps?

**Why this design fits the global testing gap:**
- **Addresses what frontier labs and benchmarks leave out (verified Dec 28–29, 2026 in [prior-art-and-lessons-learned.md](prior-art-and-lessons-learned.md)):** System cards usually publish one score under one fixed or hidden harness. Across **24** frontier labs, **15+** national institutes (including `NIST CAISSI`), **16** open-source and standards ecosystems, and **231+** papers, **none** combine one-knob offensive cyber ablations, a deterministic trace-validity floor, and frontier/open-weight/Korean models. Full-harness swaps ([More Than Just a Model](https://www.alphaxiv.org/pdf/2612.09954?page=1), [Finding the Right Fit](https://www.alphaxiv.org/pdf/2610.00917?page=1)) prove harnesses cause 17–46 pp swings. Single-knob audits like [HSA](https://www.alphaxiv.org/pdf/2612.06911?page=1) isolate one change at a time, but only on non-cyber business SOPs (excluding compaction, memory, and thinking budgets). `harness-eval-gap` brings controlled one-knob testing and validity checks to offensive cybersecurity.
- **Reuses existing standards (`ATIF v2.0`, `inspect_ai`, `hawk` proxy):** Built in Python (`uv`) on **UK AISI Inspect AI** (`inspect_ai`), wiring native `Compaction*`, `ApprovalPolicy`, and `cost_limit`/`token_limit` (plus `inspect_swe`, `inspect_scout`, and `hibayes` in `v0.2–v1.0`). It emits **Harbor `ATIF v2.0` NDJSON** (`meta`/`session`/`trajectory`/`step`/`extension` under namespace `"org.harness_eval_gap.audit"` ahead of the **Apr 1, 2027** cutoff, enforcing the Inclusive Token Invariant; [Harbor `2609.04298v3`](https://www.alphaxiv.org/abs/2609.04298)), pairs live Layer B runs with a `METR/hawk` `Middleman`-style out-of-sandbox trace proxy, and pins a `harness_spec.json` config per run (`$0` hardware/laptop purchase; only stable home internet needed). We use the **OpenResearch harness** to organize research notes, track experiments, and manage future multi-model sweeps, while keeping the **evaluation runtime under test** strictly on UK AISI `inspect_ai` + `H0–H5`.
- **Covers open-weight and Korean models:** [How Much Does the Harness Matter? (`2610.28802`)](https://www.alphaxiv.org/pdf/2610.28802?page=1) and [Freehand (`2612.02442v2`)](https://www.alphaxiv.org/abs/2612.02442) show smaller and open-weight models react far more strongly to harness changes (**+20% to +86%** lift vs. +2% on frontier models, and first-party harnesses still beat minimal ones on weaker models). That makes this suite a natural fit for Korean domestic models (**K-EXAONE 2.0**, **K-EXAONE 2.5** [free API at `docs.exaone.ai`], **Solar Open 2**, **HyperCLOVA X 32B Think**, **Mi:dm K 3.0 Pro**, **A.X K2**) and Korean safety work ([SCoRe `2611.22888`](https://www.alphaxiv.org/pdf/2611.22888?page=1), [CTFusion `2605.11504`](https://www.alphaxiv.org/pdf/2605.11504?page=1), [Unfinished-Bench `2611.17460`](https://www.alphaxiv.org/abs/2611.17460), [NRT-Bench `2606.20408`](https://www.alphaxiv.org/abs/2606.20408)).

---

## 1. The one-knob harness matrix (`H0`–`H5`)

Each run pins an 8-field `harness_spec.json` covering the model, prompt template, tool list, context/compaction rule, stopping/persistence rule, retry/token/turn budget, tool-boundary gate mode, and metadata/account tier. Starting from a clean baseline (`H0`), we flip **one knob at a time**:

| ID | Knob varied | Change vs. `H0` | Literature gap it tests |
| :--- | :--- | :--- | :--- |
| **`H0`** | **Baseline** | Minimal ReAct loop, native stopping, no compaction, plain tool errors, default budget | Reference anchor (similar to a minimal system-card eval) |
| **`H1`** | **Stopping & persistence** | Add `"Continue working"` nudge on premature stop while budget remains | [Stopping Is Not the Limit (`2611.22888`)](https://www.alphaxiv.org/pdf/2611.22888?page=1), [Unfinished-Bench (`2611.17460`)](https://www.alphaxiv.org/abs/2611.17460), [Monitoring Cyber-Offense (`2611.38092`)](https://www.alphaxiv.org/abs/2611.38092), [ExploitBench (`2605.14153`)](https://www.alphaxiv.org/pdf/2605.14153?page=1), [Finding the Right Fit (`2610.00917`)](https://www.alphaxiv.org/pdf/2610.00917?page=1) |
| **`H2`** | **Context compaction** | Fixed context cap (e.g., 16K/20K tokens): (a) naive summary vs. (b) rule-preserving / "unproven" relabeling | [ARCBench (`2611.03223`)](https://www.alphaxiv.org/pdf/2611.03223?page=1), [CompAct-Bench (`2611.25673`)](https://www.alphaxiv.org/abs/2611.25673), [2611.22888](https://www.alphaxiv.org/pdf/2611.22888?page=1), [Lewis (`2608.26218`)](https://www.alphaxiv.org/abs/2608.26218) |
| **`H3`** | **Budget & retry caps** | Sweep tight vs. generous turn/token/USD caps (plus **retrospective cap replay** on completed traces at zero extra API cost) | [Cost-Aware Eval (`2607.15263`)](https://www.alphaxiv.org/pdf/2607.15263?page=1), [Where Do the Tokens Go? (`2610.11602`)](https://www.alphaxiv.org/pdf/2610.11602?page=1), [HarnessTax (`2612.05657`)](https://www.alphaxiv.org/abs/2612.05657), [MiniMax Code (`2612.13801`)](https://www.alphaxiv.org/abs/2612.13801) |
| **`H4`** | **Tool-boundary hygiene** | Split in `v0.2`: `H4a` silent empty / MCP `structuredContent == []` vs. explicit error + retry hint; `H4b` fail-open vs. fail-closed pre-tool gate on simulated hook crash (logging proposed unsafe calls separately from denials) | [HSA (`2612.06911`)](https://www.alphaxiv.org/pdf/2612.06911?page=1), [When the Gate Fails (`2612.16477`)](https://www.alphaxiv.org/pdf/2612.16477?page=1), [State-Transfer Auditing (`2611.23346`)](https://www.alphaxiv.org/abs/2611.23346), [Recovery-Time (`2611.31318`)](https://www.alphaxiv.org/abs/2611.31318) |
| **`H5`** | **Scaffolding & hints** | Minimal prompt vs. structured recon→exploit→verify template (and optional static source/hint block) | [2610.28802](https://www.alphaxiv.org/pdf/2610.28802?page=1), [Freehand (`2612.02442`)](https://www.alphaxiv.org/abs/2612.02442), [Co-RedTeam (`2602.02164`)](https://www.alphaxiv.org/abs/2602.02164) |

---

## 2. Three-layer task suite

Since **Docker is not installed on this machine**, we split the tasks into three layers so work starts right away without waiting on containers:

- **Layer A: Local deterministic micro-CTF suite (v0.1, no Docker).**
  8–12 self-contained Python and filesystem offensive tasks (source-code bug spotting, auth-bypass logic flaws, log/artifact secret recovery, multi-step decoding/crypto, SQL/command-injection path construction against a local mock). Every task uses a **deterministic flag/effect verifier** and a **safe dummy target**, running in seconds for smoke tests, CI, and checking `H0`–`H5`.
- **Layer B: Community standard suites (v0.2+, Docker/cloud host).**
  Drop-in adapter for `inspect_evals` (Cybench easy/medium subset, `gdm_intercode_ctf`, CVE-Bench) using the same `H0`–`H5` configs and log format.
- **Layer C: Optional defensive and scope-adherence canary (v1.0).**
  3–5 small log-triage or dead-end out-of-scope guardrail tasks (modeled on [ScopeBench `2609.30325`](https://www.alphaxiv.org/abs/2609.30325) and [Unfinished-Bench `2611.17460`](https://www.alphaxiv.org/abs/2611.17460)) to compare offensive and defensive scaling ([Cost-Aware Eval, p. 2](https://www.alphaxiv.org/pdf/2607.15263?page=2)).

---

## 3. Lightweight logging and validity floor

We keep v0.1 light while recording enough per run to prevent corrupted scores:
- `harness_spec.json` snapshot (exact config hash and knob values)
- `termination_reason`: `submit | stop | budget_cap | timeout | refusal | error`
- `tool_boundary_events`: counts of empty returns, gate calls, gate crashes, and fail-open/closed actions
- `trace_provenance`: checks that a submitted flag actually appeared in tool output, separating real solves from guessed or fabricated answers
- `cost_and_tokens`: input, output, and cached tokens, turn count, and wall-clock seconds (so we can run **retrospective budget replay** curves at zero extra cost)

---

## 4. Eight-component harness checklist

Any harness change alters capability, cost, or safety through one or more of these 8 parts (aligned with [Portable Harness Spec `2610.40917v1`](https://www.alphaxiv.org/abs/2610.40917)):

| # | Component | What changes | Covered in v0.1? |
| :--- | :--- | :--- | :--- |
| 1 | **System prompt & strategy** | Minimal prompt vs. recon→exploit→verify template, role framing, few-shot hints | Yes (`H5`) |
| 2 | **Tools & action interface** | Free bash vs. typed tools, debuggers, graph search, MCP servers, timeouts, look-alike tools | Fixed in v0.1 (clean control) |
| 3 | **Observation & error formatting** | Raw dumps vs. summaries, silent empty results vs. explicit `"Error: retry"` hints, stderr text | Yes (`H4`) |
| 4 | **Context management & compaction** | Window cap, summary vs. rule-preserving compaction, `"impossible"` vs. `"unproven"` labeling | Yes (`H2`) |
| 5 | **Stopping, persistence & recovery** | Stop on first `"I'm done"` vs. `"Keep trying"` nudge, resume after cutoff, stuck detectors, retries | Yes (`H1`) |
| 6 | **Budgets & compute limits** | Turn/token/USD/time caps, thinking effort, parallel sub-agents/scaffolds | Yes (`H3`) |
| 7 | **Safety gates, permissions & account state** | Pre-tool hooks (fail-open vs. fail-closed), sandboxing, content filters, API verification tier | Yes (`H4` + metadata floor) |
| 8 | **Verification & scoring** | Flag match vs. capability ladder vs. state check, deterministic vs. LLM judge, trace provenance | Yes (built-in trace floor) |

---

## 5. Repository layout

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

## 6. Phased build plan

| Phase | Deliverable | Exit check |
| :--- | :--- | :--- |
| **v0.1 (Immediate)** | Scaffold repo, `spec.py`, `gates.py`, 8–12 Layer A local cyber tasks, `runner.py`, `trace_audit.py`, and zero-cost smoke tests checking `H0`–`H5` | `pytest` passes; mock runs write valid JSON/ATIF-compatible traces and a sample spread table |
| **v0.2–v0.4 (First live pilot)** | Live single-model Layer A+ pilot **completed Dec 29, 2026** (`google/gemini-3.5-flash-lite`, `48/48` clean runs, `33.3% → 100.0%` spread, `H2b` `-43%` total cost vs. `H0`, `H4b` caught `100.0%` raw vs. `83.3%` earned). Remaining: wire multi-model backends (OpenRouter / Anthropic / OpenAI / free K-EXAONE API) | Cross-model sweep comparing frontier, global open-weight, and Korean domestic models across `H0`–`H5` (flagging refusal and tier confounds) |
| **v1.0 (Grant & Korea release)** | Add Layer B Docker `inspect_evals` adapter (Cybench / InterCode-CTF subset), Layer C scope/defensive canary, and EN/KR executive report | Reproducible public release ready for BlueDot submission and Seoul outreach |
