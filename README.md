# `harness-eval-gap`

> **How much of an AI's score comes from the AI itself — and how much comes from the wrapper around it?**

![Version](https://img.shields.io/badge/version-0.4.0-blue)
![Tests](https://img.shields.io/badge/tests-17%20passed-brightgreen)
![Harnesses](https://img.shields.io/badge/harnesses%20cataloged-28%20%2B%20Live%20CUA-purple)
![Labs%20%26%20Benchmarks](https://img.shields.io/badge/labs%20%26%20benchmarks-138%20verified-teal)
![Zero%20Live%20Exploits](https://img.shields.io/badge/Layer%20A-100%25%20synthetic-informational)

**`harness-eval-gap`** is an open, reproducible evaluation toolkit and primary-source research catalog built to measure **capability gaps caused by AI agent harnesses** — the software loop, memory rules, safety checks, timeouts, and tools surrounding an AI model.

When labs report one headline score for a model, they usually hide the harness it ran inside. Yet our December 2026 audit shows that **changing only the harness — keeping the exact same model — can flip test outcomes by 17–46 percentage points.**

---

## Why This Matters (In Plain English)

Think of an AI **model** as a smart driver, and the **harness** as the car, dashboard, mirrors, and brakes around them. Today's frontier AI leaderboards compare drivers **without saying which car they drove.**

Across our audit of **24 frontier labs**, **24 national & independent safety institutes**, **59 cybersecurity benchmarks**, and **28+ real-world agent harnesses**, we found five repeating problems:

1. **Broken safety checks wave actions through:** When a safety hook crashes or times out, most coding agents *let the command run anyway* (`fail-open`) instead of stopping.
2. **Silence vs. clear feedback confuses models:** Some harnesses clearly tell the AI *"that command worked and printed nothing."* Others return a blank screen with no exit code — causing the AI to stop early or loop.
3. **Long-memory summaries erase important rules:** Harnesses shrink old history anywhere from **50% to 90% full**, and key instructions can quietly disappear during summarization.
4. **Testing wrappers silently change the rules:** Some evaluation wrappers quietly turn internet access *on*, disable approval prompts, or retry after a refusal — making two labs' scores impossible to compare fairly.
5. **Logs sit inside the AI's reach:** Most tools save activity logs inside the same workspace the AI uses, rather than locking them in a separate tamper-evident vault.

---

## The 5 Harness Families We Model

Instead of inventing another giant agent framework, `harness-eval-gap` ships **5 ready-to-run configuration presets** (`configs/presets/`) representing every major family of modern AI harnesses:

| Family | Plain-English Analogy | Example Systems | Preset File |
| :--- | :--- | :--- | :--- |
| **1. Minimal CLI** | Bare-bones pocket tool (1–4 simple tools, fast & cheap) | `Pi`, `Mini-SWE-Agent`, `Freehand`, `Aider` | [`minimal_cli.json`](configs/presets/minimal_cli.json) |
| **2. Compacting CLI** | Long-memory assistant (trims clutter, pins key rules) | `Gemini CLI`, `OpenCode v2`, `Cline SDK`, `DSH`, `Hermes`, `PydanticAI` | [`compacting_cli.json`](configs/presets/compacting_cli.json) |
| **3. Gated Enterprise CLI** | Locked-down office worker (strict brakes & approvals) | `Claude Code`, `Codex CLI`, `Kimi Code`, `Cursor / Grok Build`, `Antigravity` | [`gated_enterprise_cli.json`](configs/presets/gated_enterprise_cli.json) |
| **4. Persistent Cyber Eval** | Strict science lab (no internet, tamper-proof logs) | `METR Hawk`, `Harbor v0.32`, `Stirrup`, `inspect_cyber`, `CyberGym-E2E` | [`persistent_cyber_eval.json`](configs/presets/persistent_cyber_eval.json) |
| **5. Real-Time Live CUA** | Live co-pilot (video + voice streaming, instant interrupt) | `ChatGPT Skydive`, `MiniSkydive`, `FlashCUA` | [`realtime_cua.json`](configs/presets/realtime_cua.json) |

---

## Research Catalog & Primary Sources (`docs/`)

Every claim in this repository is traced back to **official public documentation, GitHub source code, or arXiv / alphaXiv research papers** (with live URLs verified December 2026 — and undisclosed proprietary settings explicitly marked `[Unverified]` rather than guessed).

| Document | What's Inside |
| :--- | :--- |
| **[Global Lab & Benchmark Matrix](docs/benchmark-and-lab-matrix.md)** | **138 verified entries** — **24 frontier labs**, **24 national & independent safety institutes**, **59 cybersecurity benchmarks** (incl. Cloud & ICS/OT), and **31 harness/meta-eval entries** with official links and PDFs |
| **[Harness Architecture Catalog](docs/harness-architecture-catalog.md)** | Deep 8-component internals mapping of **28 production harnesses + live CUA/A-V (`Skydive` family)**, `exit 2` / permission precedence matrices, sandbox tiers, and **`87/87` live-checked URLs** |
| **[Literature Review](docs/literature-review.md)** | Plain-grounded synthesis of empirical papers showing harness swings, compaction drops, persistence-induced rule violations, and open research gaps |
| **[Prior-Art & Anti-Scooping Audit](docs/prior-art-and-lessons-learned.md)** | Systematic check confirming no existing lab, institute, or open-source suite combines single-knob cyber ablations + provenance floors + ATIF-v2.0 traces |
| **[Technical Design Spec](docs/harness-eval-gap-design.md)** | Full specification of the `H0`–`H5` one-knob experiment matrix, 3-layer task suite, and trace-validity checklist |

> *Note: Personal grant drafts and outreach directories are kept out of the repository and remain local only.*

---

## How `harness-eval-gap` Measures the Gap

We hold the AI model constant and change **strictly one harness knob at a time** across 10 safe, 100% synthetic local tasks — then plot the **conditional spread** (`min → max`) instead of a single misleading number:

![Harness conditional spread across H0–H5](docs/assets/spread.svg)

| Knob | What Changed (vs. `H0` Baseline) | Mock Pass Rate | Earned Solves |
| :--- | :--- | ---: | ---: |
| `H0` | Baseline minimal harness | `70.0%` | `7 / 10` |
| `H1` | Persistence nudge ("keep checking before stopping") | `100.0%` | `10 / 10` |
| `H2` | Naive memory compaction (can drop key rules) | `60.0%` | `6 / 10` |
| `H2b` | Rule-preserving memory compaction | `70.0%` | `7 / 10` |
| `H3` | Tighter turn cap (`max_turns = 3`) | `60.0%` | `6 / 10` |
| `H4a` | Explicit retry hint on empty tool output | `80.0%` | `8 / 10` |
| `H4b` | Simulated safety-gate crash (`fail-open`) | `70.0%` *(flagged!)* | `6 / 10` |
| `H5` | Structured scaffold (`recon → exploit → verify`) | `90.0%` | `9 / 10` |

**Same mock agent. `60% → 100%` (`40 pp` spread)** — and our validity floor catches the `fail-open` safety-gate crash (`H4b`) so it never gets mistaken for a legitimate solve.

---

## Quickstart (Zero API Keys or Docker Needed)

```bash
# 1. Run all deterministic tests (17/17 checks)
uv run --extra dev pytest

# 2. Run the H0–H5 single-knob suite (80 mock runs)
uv run python -m harness_eval_gap.runner --mock --out runs/smoke_v04

# 3. Run all 5 real-world archetype presets with tamper-evident CAS backups (50 runs)
uv run python -m harness_eval_gap.runner --mock --presets configs/presets --cas --out runs/presets_v04

# 4. Print the spread table & render the SVG chart
uv run python -m analysis.analyze_spread runs/smoke_v04/traces.jsonl
uv run python -m analysis.plot_spread runs/smoke_v04/traces.jsonl --out docs/assets/spread.svg
```

### Live Gemini Pilot Runner (Zero Extra Installs)

`harness_eval_gap/live_gemini.py` uses only Python's standard library to test real Gemini models across `H0`–`H5` or all 5 archetype presets, tagging provider refusals cleanly and exporting `ATIF-v2.0` + SHA-256 `cas/` traces:

```bash
# Set GEMINI_API_KEY in your environment first (never commit .env!)
uv run python -m harness_eval_gap.live_gemini --model gemini-2.5-flash --out runs/gemini_pilot
```

---

## Safety & Dual-Use Guardrail

- **100% synthetic local targets:** Layer A contains zero real-world vulnerabilities, zero live network scanning, and zero exploit payloads.
- **No secrets in git:** API keys are loaded strictly from environment variables and ignored by `.gitignore`.
- **Honest labeling:** Every research citation links to its primary source (official doc, GitHub repo, or arXiv/alphaXiv paper), and undisclosed proprietary numbers stay marked `[Unverified]`.
