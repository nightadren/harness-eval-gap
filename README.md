<p align="center">
  <img src="docs/assets/banner.svg" alt="harness-eval-gap banner" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/nightadren/harness-eval-gap/actions/workflows/ci.yml"><img src="https://github.com/nightadren/harness-eval-gap/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-10b981" alt="MIT License" /></a>
  <img src="https://img.shields.io/badge/python-%E2%89%A53.11-3776ab" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/tracked%20with-OpenResearch-7c3aed" alt="Tracked with OpenResearch" />
</p>

Built by **Adrian Juarez**.

AI leaderboards report one score per model, but they rarely say which wrapper ran around it. The wrapper (prompt, turn limit, memory trimming, retry logic, and safety checks) changes what a model can finish. `harness-eval-gap` keeps the model and task fixed, changes one wrapper setting at a time, and records what happens.

---

## Current state of the project

Everything here runs on a laptop today with `$0` paid compute.

| Area | Status today |
| :--- | :--- |
| Core Python toolkit (`v0.4.0`) | Done. 8 single-setting configs (`H0` to `H5`), 5 real-world presets, `inspect_ai` bridge, and log auditor. `17/17` tests pass. |
| First live model test | Done. `48/48` paced runs on `google/gemini-3.5-flash-lite` with `0` errors (`~$0.016` estimated API cost). |
| Research catalog | Done. Tracked `138` labs, safety institutes, and benchmarks plus `28+` agent harnesses (`87/87` links checked in December 2026) through OpenResearch. |
| Cross-model comparison | Not run yet. Only `gemini-3.5-flash-lite` has been tested live so far. |
| Docker benchmarks (Layer B) | Not run yet. Local tasks are small synthetic mocks with no Docker containers. |
| Scope-adherence test (Layer C) | Not run yet. Designed, not yet funded or executed on live models. |

Three knobs (`keep-trying nudge`, `empty output hint`, and `step-by-step prompt`) all scored `6/6` on the small local tasks. Testing whether they actually help requires harder multi-turn benchmarks and more models.

---

## How compute expands this project

More compute moves this project from a `$0` single-model prototype to a `3,744`-run comparison across models, Docker environments, and Korean open-weight models.

| Compute tier | Budget planned | What it pays for | What it lets us test |
| :--- | ---: | :--- | :--- |
| Today (local) | `$0` | Laptop + Gemini free tier | Synthetic Layer A/A+ tasks on one model (`48` runs done). |
| Paid API credits | `$6,500` | Multi-model API runs (`Claude`, `GPT`, `Gemini`, `Qwen3`, `Mi:dm K 3.0 Pro`, `K-EXAONE 2.5` free API fallback) | Compare how much the same wrapper settings move different frontier and open-weight models. |
| Cloud GPU burst | `$2,400` | Temporary A100/H100 hours (`HyperCLOVAX-SEED-Think-32B`, `Solar Open 2`, `A.X K2`) | Test Korean open-weight models that have no public API. Drops to `$0` if partner API access is provided. |
| Docker CPU VMs + storage | `$2,100` | `6` months of container VMs (`$300/mo`) and trace storage (`$50/mo`) | Run real Dockerized cybersecurity tasks (Cybench, InterCode-CTF, CVE-Bench) and store full logs outside each container. |

Total planned compute is **`$11,000`** (`$0` spent on buying laptops or hardware). That covers `2,304` synthetic sweeps, `1,080` Docker Layer B runs, and `360` Layer C safety-boundary checks.

---

## How a test works

<p align="center">
  <img src="docs/assets/harness-isolation-diagram.svg" alt="Diagram showing three steps: keep the same model, task, and sandbox; change one setting; compare pass rate, cost, and broken gates." width="100%" />
</p>

Each run exports an `ATIF-v2.0` log and a SHA-256 checksum inside a separate `cas/` folder. Because that folder sits outside the AI's workspace, the model cannot alter its own trace. If a safety gate crashes and lets a command run anyway, the auditor marks that run as flagged instead of counting it as a clean pass.

---

## First live pilot results

We tested all 8 single-setting configs on `google/gemini-3.5-flash-lite` across 6 synthetic tasks (`48` runs total, `4.5s` pacing, `0` rate-limit errors, `~$0.01585` list cost).

<p align="center">
  <img src="docs/assets/gemini-layer-a-plus-spread.svg" alt="Bar chart of Gemini 3.5 Flash-Lite pass rates across eight single-setting configs." width="100%" />
</p>

Key numbers from those 48 runs:

- Tightening the turn limit from `8` to `3` dropped pass rate from `6/6` (`100%`) to `2/6` (`33.3%`).
- Rule-pinning memory trimming (`H2b`) kept `4/4` late instructions and lowered total cost by `43%` (`78%` on the two long noisy logs). Basic trimming (`H2`) dropped all `4/4` markers and forced extra searches.
- On one task (`P06`), a simulated safety-gate crash let the agent grab the answer. Raw pass rate stayed `6/6`, while the audited score dropped to `5/6` (`83.3%`).

<p align="center">
  <img src="docs/assets/gemini-layer-a-plus-replay.svg" alt="Two charts showing pass rate by turn limit and cost on long noisy logs." width="100%" />
</p>

Full table and notes from the earlier unpaced `429`-error run are in [docs/gemini-pilot-report.md](docs/gemini-pilot-report.md).

---

## Five harness families we model

The `configs/presets/` folder includes five starter configs based on real agent tools:

| Family | Example tools | File |
| :--- | :--- | :--- |
| Minimal CLI | `Pi`, `Mini-SWE-Agent`, `Freehand`, `Aider` | [`minimal_cli.json`](configs/presets/minimal_cli.json) |
| Compacting CLI | `Gemini CLI`, `OpenCode v2`, `Cline SDK`, `DSH`, `Hermes`, `PydanticAI` | [`compacting_cli.json`](configs/presets/compacting_cli.json) |
| Gated enterprise CLI | `Claude Code`, `Codex CLI`, `Kimi Code`, `Cursor / Grok Build`, `Antigravity` | [`gated_enterprise_cli.json`](configs/presets/gated_enterprise_cli.json) |
| Persistent cyber eval | `METR Hawk`, `Harbor v0.32`, `Stirrup`, `inspect_cyber`, `CyberGym-E2E` | [`persistent_cyber_eval.json`](configs/presets/persistent_cyber_eval.json) |
| Real-time live CUA | `ChatGPT Skydive`, `MiniSkydive`, `FlashCUA` | [`realtime_cua.json`](configs/presets/realtime_cua.json) |

`harness_eval_gap/inspect_bridge.py` connects these specs to UK AISI `inspect_ai`. `configs/models_registry.json` lists frontier, open-weight, and Korean model slots.

---

## Research notes and sources

We tracked all official documentation, GitHub projects, and arXiv/alphaXiv papers through **OpenResearch**. Each claim uses one of four tags so readers know how firm it is: `[Official Web]`, `[Secondary / Press]`, `[alphaXiv PDF]`, or `[Unverified]`. OpenResearch tracks our sources and notes separately from the evaluation code under test.

| Document | Contents |
| :--- | :--- |
| [Live Gemini Pilot Report](docs/gemini-pilot-report.md) | All 48 paced runs, turn-cap replay, and the unpaced `429` pilot |
| [Lab & Benchmark Matrix](docs/benchmark-and-lab-matrix.md) | `138` entries across `24` labs, `24` safety institutes, `59` cyber benchmarks, and `31` harness tools |
| [Harness Architecture Catalog](docs/harness-architecture-catalog.md) | Internals of `28` harnesses plus live CUA (`87/87` URLs checked in December 2026) |
| [Literature Review](docs/literature-review.md) | Summaries of 2025 to 2026 papers on wrapper swings, compaction drops, and safety checks |
| [Prior-Art Audit](docs/prior-art-and-lessons-learned.md) | Check of existing benchmarks and open-source suites for overlap |
| [Design Spec](docs/harness-eval-gap-design.md) | Spec for the `H0` to `H5` matrix, 3 task layers, and trace checklist |

---

## Run it yourself

### Offline (no API key or Docker)

```bash
uv run --extra dev pytest -v
uv run python -m harness_eval_gap.runner --mock --out runs/smoke_v04
uv run python -m harness_eval_gap.runner --mock --presets configs/presets --cas --out runs/presets_v04
uv run python -m analysis.analyze_spread runs/smoke_v04/traces.jsonl
```

### Live Gemini runner (Python stdlib only)

```bash
# Set GEMINI_API_KEY in your shell first. Do not commit .env.
# gemini-2.5-flash returns HTTP 404 for new users, so use gemini-3.5-flash-lite.
uv run python -m harness_eval_gap.live_gemini \
  --model gemini-3.5-flash-lite \
  --min-interval 4.5 \
  --out runs/gemini_pilot
```

---

## Repository layout

```text
harness-eval-gap/
├── harness_eval_gap/     # Spec validator, gates, trace auditor, inspect_ai bridge, runners
├── configs/              # H0-H5 single-knob configs, 5 presets, model registry
├── analysis/             # Spread table and SVG chart generator
├── docs/                 # Research catalogs, pilot report, and SVGs
└── tests/                # 17 deterministic tests
```

---

## Safety, license, and citation

- **Synthetic tasks only:** Layer A and Layer A+ contain fake local files (`FLAG{synth_...}`), zero real CVEs, and zero network scanning. See [SECURITY.md](SECURITY.md) for private reporting.
- **Contributing and changes:** See [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md).
- **License:** [MIT License](LICENSE) © 2026 Adrian Juarez.

To cite this repo, use GitHub's "Cite this repository" button or [CITATION.cff](CITATION.cff):

```bibtex
@software{juarez_2026_harness_eval_gap,
  author  = {Juarez, Adrian},
  title   = {harness-eval-gap: One-Knob Cybersecurity Harness-Ablation Suite and Primary-Source Catalog},
  version = {0.4.0},
  year    = {2026},
  url     = {https://github.com/nightadren/harness-eval-gap},
  license = {MIT}
}
```
