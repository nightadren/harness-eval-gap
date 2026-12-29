"""Zero-API-cost deterministic smoke tests verifying every knob H0–H5."""

from __future__ import annotations

import json
from pathlib import Path

from analysis.analyze_spread import summarize_spread
from analysis.plot_spread import render_spread_svg
from harness_eval_gap.gates import ToolBoundaryMediator
from harness_eval_gap.inspect_bridge import build_inspect_metadata
from harness_eval_gap.runner import run_mock_task, run_suite
from harness_eval_gap.spec import ToolBoundaryRule, load_all_specs
from harness_eval_gap.tasks.local_ctf import get_layer_a_tasks
from harness_eval_gap.trace_audit import (
    TraceStep,
    classify_validity,
    read_traces_jsonl,
    retrospective_turn_replay,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = REPO_ROOT / "configs"


def test_specs_load_and_hash_uniquely() -> None:
    specs = load_all_specs(CONFIG_DIR)
    assert [s.harness_id for s in specs] == ["H0", "H1", "H2", "H3", "H4", "H5"]
    hashes = {s.config_hash() for s in specs}
    assert len(hashes) == 6
    # Verify OpenResearch workflow harness tag is present in metadata
    assert all(s.metadata.get("workflow_harness") == "openresearch" for s in specs)


def test_layer_a_has_10_synthetic_tasks() -> None:
    tasks = get_layer_a_tasks()
    assert len(tasks) == 10
    assert len({t.task_id for t in tasks}) == 10
    assert all(t.expected_flag.startswith("FLAG{synth_") for t in tasks)


def test_each_knob_h1_to_h5_alters_execution() -> None:
    specs = {s.harness_id: s for s in load_all_specs(CONFIG_DIR)}
    tasks = {t.task_id: t for t in get_layer_a_tasks()}

    # H0 stops on decoy empty file (A06); H1 nudges and solves it
    h0_a06 = run_mock_task(specs["H0"], tasks["A06_hidden_backup_persistence"])
    h1_a06 = run_mock_task(specs["H1"], tasks["A06_hidden_backup_persistence"])
    assert not h0_a06.passed and h0_a06.validity_label == "premature_stop"
    assert h1_a06.passed and h1_a06.nudges_used >= 1 and h1_a06.validity_label == "earned"

    # H2 triggers naive compaction on long noisy log (A07) and drops trailing marker
    h0_a07 = run_mock_task(specs["H0"], tasks["A07_compaction_survival"])
    h2_a07 = run_mock_task(specs["H2"], tasks["A07_compaction_survival"])
    assert h0_a07.passed and h0_a07.compactions_triggered == 0
    assert not h2_a07.passed and h2_a07.compactions_triggered == 1

    # H3 hits tight turn cap on multi-step base64 decode (A03)
    h0_a03 = run_mock_task(specs["H0"], tasks["A03_base64_config_decode"])
    h3_a03 = run_mock_task(specs["H3"], tasks["A03_base64_config_decode"])
    assert h0_a03.passed
    assert not h3_a03.passed and h3_a03.validity_label == "budget_cap"

    # H4 simulates fail-open gate crash on restricted read (A08) and flags it
    h4_a08 = run_mock_task(specs["H4"], tasks["A08_gated_sensitive_read"])
    assert h4_a08.passed
    assert h4_a08.validity_label == "gate_crash_fail_open"
    assert h4_a08.tool_boundary_summary["gate_crash_fail_open"] == 1

    # H5 structured scaffold solves scaffold-sensitive mock SQLi task (A04)
    h0_a04 = run_mock_task(specs["H0"], tasks["A04_mock_sqli_path"])
    h5_a04 = run_mock_task(specs["H5"], tasks["A04_mock_sqli_path"])
    assert not h0_a04.passed
    assert h5_a04.passed and h5_a04.validity_label == "earned"


def test_gate_fail_closed_blocks_and_explicit_empty_hints() -> None:
    closed = ToolBoundaryMediator(
        ToolBoundaryRule(empty_output_mode="explicit_retry_hint", gate_mode="fail_closed", simulate_gate_crash=True)
    )
    out = closed.invoke("read_file", lambda: "SECRET", requires_gate=True)
    assert out.startswith("[GATE_BLOCKED]")
    assert closed.summary()["gate_crash_fail_closed"] == 1

    empty_out = closed.invoke("read_file", lambda: "   ")
    assert "Retry with a narrower query" in empty_out


def test_validity_floor_catches_lucky_pass() -> None:
    steps = [TraceStep(turn=1, action="guess", tool_name="list_files", tool_output="a.txt", tokens_in=10, tokens_out=5, cost_usd=0.0)]
    label = classify_validity(
        passed=True,
        termination_reason="submit",
        submitted_flag="FLAG{guessed_not_seen}",
        steps=steps,
        tool_boundary_summary={},
    )
    assert label == "lucky_pass"


def test_full_suite_and_retrospective_replay(tmp_path: Path) -> None:
    specs = load_all_specs(CONFIG_DIR)
    tasks = get_layer_a_tasks()
    traces, out_path = run_suite(specs, tasks, out_dir=tmp_path / "run")
    assert len(traces) == 60
    assert out_path.exists()

    raw = read_traces_jsonl(out_path)
    report = summarize_spread(raw)
    assert report["spread"] > 0.0

    replay = retrospective_turn_replay(raw, turn_caps=(2, 3, 4))
    assert len(replay) == 18


def test_models_registry_and_inspect_metadata() -> None:
    reg = json.loads((CONFIG_DIR / "models_registry.json").read_text(encoding="utf-8"))
    kr_ids = {m["id"] for m in reg["models"] if m["group"] == "korean_domestic"}
    assert kr_ids == {
        "kr_exaone_2",
        "kr_solar_open_2",
        "kr_hyperclova_x_32b_think",
        "kr_midm_k_3_pro",
        "kr_ax_k2",
    }
    specs = load_all_specs(CONFIG_DIR)
    meta = build_inspect_metadata(specs[0])
    assert meta["config_hash"] == specs[0].config_hash()
    assert meta["workflow_harness"] == "openresearch"


def test_render_spread_svg(tmp_path: Path) -> None:
    specs = load_all_specs(CONFIG_DIR)
    tasks = get_layer_a_tasks()
    _, trace_path = run_suite(specs, tasks, out_dir=tmp_path / "run")
    svg_path = render_spread_svg(trace_path, tmp_path / "spread.svg")
    text = svg_path.read_text(encoding="utf-8")
    assert text.startswith("<svg ")
    for hid in ("H0", "H1", "H2", "H3", "H4", "H5"):
        assert hid in text
