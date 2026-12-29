# Contributing to `harness-eval-gap`

Thanks for helping measure how agent environments change AI evaluation results.

## Local setup

No API keys or Docker are required to run the synthetic Layer A suite or tests:

```bash
uv run --extra dev pytest
uv run python -m harness_eval_gap.runner --mock --out runs/dev_check
uv run python -m analysis.analyze_spread runs/dev_check/traces.jsonl
```

## Ways to contribute

- **Update the research catalogs** (`docs/benchmark-and-lab-matrix.md` and `docs/harness-architecture-catalog.md`): link every claim to a primary source (official doc, GitHub repo, government assessment, or arXiv/alphaXiv paper). Mark undisclosed proprietary settings `[Unverified]`.
- **Add or refine a harness preset** (`configs/presets/`): follow the 8-component schema in `harness_eval_gap/spec.py` and keep one-knob test configs isolated from `H0`.
- **Add a synthetic Layer A task** (`harness_eval_gap/tasks/local_ctf.py`): tasks must be deterministic, local-only, and safe to run without network access.
- **Report a live pilot sweep**: include the pinned `harness_spec.json` hash, model version, account tier, refusal counts, and validity breakdown alongside raw pass rates.

## Safety and hygiene rules

- Do not add live exploits, real CVE targets, or external scanning code to Layer A.
- Never commit API keys, `.env` files, or private trace logs.
- Run `uv run --extra dev pytest` before opening a pull request.
