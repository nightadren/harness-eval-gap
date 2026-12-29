# Changelog

All notable changes to `harness-eval-gap` are documented here.

## [0.4.0] - 2026-12-29

### Added
- **Live Gemini REST runner** (`harness_eval_gap/live_gemini.py`) using Python stdlib only — multi-turn function calling, request pacing (`--min-interval`), refusal tagging, `ATIF-v2.0` NDJSON export, and SHA-256 `cas/` trace vault.
- **Real-time live CUA & full-duplex A/V support** via `StreamingMediaRule` and `configs/presets/realtime_cua.json` (`PRESET_REALTIME_CUA`).
- **Live Gemini Layer A+ pilot report** (`docs/gemini-pilot-report.md`): `48/48` clean runs on `google/gemini-3.5-flash-lite` (`0` errors, `33.3% → 100.0%` spread, `H2b` `−43%` total cost / `−78%` on noisy logs, `H4b` fail-open catch `100.0%` raw vs `83.3%` earned).
- **Research catalogs & assets:** `docs/benchmark-and-lab-matrix.md` (138 entries), `docs/harness-architecture-catalog.md` (28 harnesses + live CUA, `87/87` live-checked URLs), `docs/literature-review.md`, `docs/prior-art-and-lessons-learned.md`, hero banner, and **"How `harness-eval-gap` Isolates the Harness"** diagram.
- **Open-source hygiene:** MIT `LICENSE`, GitHub Actions CI (`.github/workflows/ci.yml`), `SECURITY.md`, `CITATION.cff`, `CONTRIBUTING.md`, and `CHANGELOG.md`.

### Fixed
- Updated `DEFAULT_GEMINI_MODEL` in `harness_eval_gap/live_gemini.py` and `README.md` Quickstart from deprecated `gemini-2.5-flash` (HTTP 404) to `gemini-3.5-flash-lite`.
- Replaced stale `v0.2` mock spread chart in `README.md` with the new isolation diagram and verified `v0.4.0` live Gemini Layer A+ charts.

## [0.3.0] - 2026-12-29

### Added
- 8-component catalog-grounded `HarnessSpec` with 4 production presets (`minimal_cli`, `compacting_cli`, `gated_enterprise_cli`, `persistent_cyber_eval`).
- 4-way `exit 2` hook/gate semantics in `harness_eval_gap/gates.py` and anti-inversion wrapper guards in `harness_eval_gap/inspect_bridge.py`.
- Tamper-evident content-addressed trace storage (`cas/`) outside the agent workspace.

## [0.2.0] - 2026-12-28

### Added
- Strict single-knob validator (`enforce_single_knob()`) splitting `H2b` (rule-preserving compaction), `H4a` (empty-output hint), and `H4b` (fail-open gate crash).
- Harbor `ATIF-v2.0` NDJSON trace export and provenance validity floor.
- Null-agent sanity check (`0.0%`) and `K-EXAONE 2.5` registry slot (`configs/models_registry.json`).

## [0.1.0] - 2026-12-28

### Added
- Initial `H0`–`H5` ablation configs, 10 synthetic Layer A tasks (`harness_eval_gap/tasks/local_ctf.py`), deterministic mock runner, `inspect_ai` bridge, spread analyzer, and SVG plotter.
