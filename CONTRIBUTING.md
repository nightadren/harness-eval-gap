# Contributing to `harness-eval-gap`

Thanks for helping make AI agent evaluations more transparent and reproducible.

## Core Design Principles

1. **One knob at a time:** Single-knob ablation configs (`configs/h*.json`) must differ from `configs/h0_baseline.json` in **strictly one** dimension. `enforce_single_knob()` in `harness_eval_gap/spec.py` rejects bundled diffs.
2. **100% synthetic Layer A:** Keep all default local tasks free of live CVEs, real targets, or network access.
3. **Traceable claims:** When updating any catalog in `docs/`, cite primary sources (official documentation, GitHub source code, or arXiv/alphaXiv PDFs) and tag each claim with `[Official Web]`, `[Secondary / Press]`, `[alphaXiv PDF]`, or `[Unverified]`. We track all sources, GitHub repositories, and papers through **OpenResearch**.

## Common Contributions

### Add a New Real-World Harness Preset
1. Copy an existing file in `configs/presets/` (e.g., `minimal_cli.json`).
2. Fill in all 8 catalog-grounded components (prompt, tools, compaction, stopping rule, budget caps, tool boundary / exit-2 semantics, sandboxing, and streaming media rule).
3. Cite the official docs or source commit for every non-default setting; mark undisclosed proprietary behavior `[Unverified]`.
4. Run the full test suite and preset smoke sweep:
   ```bash
   uv run --extra dev pytest -v
   uv run python -m harness_eval_gap.runner --mock --presets configs/presets --cas --out runs/presets_check
   ```

### Add a New Model Entry
Update `configs/models_registry.json` with provider ID, serving status (API-ready vs. open-weights self-hosted), and official documentation link. Never commit API keys.

### Run Checks Before Opening a Pull Request
```bash
uv run --extra dev pytest -v
uv run python -m harness_eval_gap.runner --mock --out runs/smoke_check
```
Make sure `runs/` and `.env` remain untracked (`.gitignore` handles both).
