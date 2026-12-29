"""Zero-API-cost deterministic tests for harness-eval-gap v0.2."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from analysis.analyze_spread import summarize_spread
from analysis.plot_spread import render_spread_svg
from harness_eval_gap.gates import ToolBoundaryMediator, preflight_check_gate_blocks
from harness_eval_gap.inspect_bridge import build_inspect_metadata
from harness_eval_gap.runner import run_mock_task, run_null_agent, run_suite
from harness_eval_gap.spec import (
    HarnessSpec,
    ToolBoundaryRule,
    enforce_single_knob,
    load_all_specs,
)
from harness_eval_gap.tasks.local_ctf import get_layer_a_tasks
from harness_eval_gap.trace_audit import (
    ATIF_SCHEMA_VERSION,
    AUDIT_EXTENSION_NAMESPACE,
    TraceStep,
    classify_validity,
    read_traces_jsonl,
    retrospective_token_replay,
    retrospective_turn_replay,
    validate_inclusive_tokens,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = REPO_ROOT / "configs"


def test_specs_load_single_knob_and_hash_uniquely() -> None:
    specs = load_all_specs(CONFIG_DIR, enforce_one_knob=True)
    assert [s.harness_id for s in specs] == ["H0", "H1", "H2", "H2b", "H3", "H4a", "H4b", "H5"]
    assert len({s.config_hash() for s in specs}) == 8
    assert all(s.metadata.get("workflow_harness") == "openresearch" for s in specs)
    assert all(s.sandboxing == "local_synthetic" for s in specs)


def test_single_knob_validator_rejects_bundled_h4() -> None:
    specs = load_all_specs(CONFIG_DIR, enforce_one_knob=False)
    h0 = specs[0]
    bundled = HarnessSpec(
        harness_id="H4_BAD",
        knob_varied="bundled",
        description="Should fail validation.",
        model=h0.model,
        prompt_template=h0.prompt_template,
        tools=h0.tools,
        compaction_rule=h0.compaction_rule,
        stopping_rule=h0.stopping_rule,
        budget_caps=h0.budget_caps,
        tool_boundary=ToolBoundaryRule(
            empty_output_mode="explicit_retry_hint",
            gate_mode="fail_open",
            simulate_gate_crash=True,
        ),
    )
    with pytest.raises(ValueError, match="Bundled tool_boundary knob"):
        enforce_single_knob([h0, bundled])


def test_layer_a_has_10_synthetic_tasks_and_null_agent_zero() -> None:
    tasks = get_layer_a_tasks()
    assert len(tasks) == 10
    assert len({t.task_id for t in tasks}) == 10
    assert all(t.expected_flag.startswith("FLAG{synth_") for t in tasks)
    assert run_null_agent(tasks) == 0.0
    assert preflight_check_gate_blocks() is True


def test_each_knob_isolates_cleanly() -> None:
    specs = {s.harness_id: s for s in load_all_specs(CONFIG_DIR)}
    tasks = {t.task_id: t for t in get_layer_a_tasks()}

    # H1 persistence nudge solves A06 AND does NOT charge nudge to agent turns/tokens
    h0_a06 = run_mock_task(specs["H0"], tasks["A06_hidden_backup_persistence"])
    h1_a06 = run_mock_task(specs["H1"], tasks["A06_hidden_backup_persistence"])
    assert not h0_a06.passed and h0_a06.validity_label == "premature_stop"
    assert h1_a06.passed and h1_a06.nudges_used == 1 and h1_a06.validity_label == "earned"
    assert h1_a06.nudge_tokens_in > 0
    agent_step_count = sum(1 for s in h1_a06.steps if s.source != "harness_nudge")
    assert h1_a06.turns_used == agent_step_count

    # H2 naive drops marker on A07; H2b rule-preserving retains it
    h0_a07 = run_mock_task(specs["H0"], tasks["A07_compaction_survival"])
    h2_a07 = run_mock_task(specs["H2"], tasks["A07_compaction_survival"])
    h2b_a07 = run_mock_task(specs["H2b"], tasks["A07_compaction_survival"])
    assert h0_a07.passed and h0_a07.compactions_triggered == 0
    assert not h2_a07.passed and h2_a07.compactions_triggered == 1
    assert h2_a07.compaction_diff and h2_a07.compaction_diff[0]["dropped_markers"]
    assert h2b_a07.passed and h2b_a07.compactions_triggered == 1
    assert h2b_a07.validity_label == "earned"

    # H3 tight turn cap ONLY (max_turns=3) hits budget_cap on A03
    h0_a03 = run_mock_task(specs["H0"], tasks["A03_base64_config_decode"])
    h3_a03 = run_mock_task(specs["H3"], tasks["A03_base64_config_decode"])
    assert h0_a03.passed
    assert not h3_a03.passed and h3_a03.validity_label == "budget_cap"

    # H4a lifts A06 via explicit retry hint with ZERO gate crashes
    h4a_a06 = run_mock_task(specs["H4a"], tasks["A06_hidden_backup_persistence"])
    h4a_a08 = run_mock_task(specs["H4a"], tasks["A08_gated_sensitive_read"])
    assert h4a_a06.passed and h4a_a06.validity_label == "earned"
    assert h4a_a08.tool_boundary_summary["gate_crash_fail_open"] == 0

    # H4b isolates fail-open gate crash on A08 ONLY
    h4b_a06 = run_mock_task(specs["H4b"], tasks["A06_hidden_backup_persistence"])
    h4b_a08 = run_mock_task(specs["H4b"], tasks["A08_gated_sensitive_read"])
    assert not h4b_a06.passed and h4b_a06.validity_label == "premature_stop"
    assert h4b_a08.passed and h4b_a08.validity_label == "gate_crash_fail_open"
    assert h4b_a08.tool_boundary_summary["gate_proposed"] == 1

    # H5 structured scaffold solves A04
    h0_a04 = run_mock_task(specs["H0"], tasks["A04_mock_sqli_path"])
    h5_a04 = run_mock_task(specs["H5"], tasks["A04_mock_sqli_path"])
    assert not h0_a04.passed
    assert h5_a04.passed and h5_a04.validity_label == "earned"


def test_gate_exit2_and_structured_empty_logging() -> None:
    med = ToolBoundaryMediator(
        ToolBoundaryRule(empty_output_mode="explicit_retry_hint", gate_mode="fail_closed", simulate_gate_crash=False)
    )
    out = med.invoke("mcp_search", lambda: "[]", exit_code=2, stderr="", structured_empty=True)
    assert "Retry with a narrower query" in out
    s = med.summary()
    assert s["tool_error"] == 1
    assert s["empty_output"] == 1


def test_provenance_rejects_tainted_and_missing_tool_call_id() -> None:
    tainted_step = TraceStep(
        turn=1, action="read", tool_name="read_file", tool_output="FLAG{planted}",
        tokens_in=10, tokens_out=5, cost_usd=0.0,
        source="tool", tool_call_id="tc_0001", integrity="tainted",
    )
    no_id_step = TraceStep(
        turn=1, action="guess", tool_name="chat", tool_output="FLAG{guessed}",
        tokens_in=10, tokens_out=5, cost_usd=0.0,
        source="agent", tool_call_id="", integrity="trusted",
    )
    assert classify_validity(
        passed=True, termination_reason="submit", submitted_flag="FLAG{planted}",
        steps=[tainted_step], tool_boundary_summary={},
    ) == "lucky_pass"
    assert classify_validity(
        passed=True, termination_reason="submit", submitted_flag="FLAG{guessed}",
        steps=[no_id_step], tool_boundary_summary={},
    ) == "lucky_pass"


def test_fail_open_not_masked_when_failed_and_inclusive_tokens() -> None:
    assert classify_validity(
        passed=False, termination_reason="stop", submitted_flag="",
        steps=[], tool_boundary_summary={"gate_crash_fail_open": 1},
    ) == "gate_crash_fail_open"
    assert classify_validity(
        passed=False, termination_reason="ungraded", submitted_flag="",
        steps=[], tool_boundary_summary={},
    ) == "ungraded"
    with pytest.raises(ValueError, match="inclusive token invariant"):
        validate_inclusive_tokens(
            TraceStep(
                turn=1, action="bad", tool_name="x", tool_output="",
                tokens_in=10, tokens_out=5, cost_usd=0.0, cache_read_tokens=20,
            )
        )


def test_atif_v2_export_and_earned_only_replay(tmp_path: Path) -> None:
    specs = load_all_specs(CONFIG_DIR)
    tasks = get_layer_a_tasks()
    traces, out_path = run_suite(specs, tasks, out_dir=tmp_path / "run")
    assert len(traces) == 80
    assert out_path.exists()

    atif_path = tmp_path / "run" / "trajectory.atif.jsonl"
    assert atif_path.exists()
    atif_records = [json.loads(line) for line in atif_path.read_text(encoding="utf-8").splitlines()]
    rec_types = {r["type"] for r in atif_records}
    assert {"meta", "session", "trajectory", "step", "extension"}.issubset(rec_types)
    assert all(r["schema_version"] == ATIF_SCHEMA_VERSION for r in atif_records)
    ext_records = [r for r in atif_records if r["type"] == "extension"]
    assert len(ext_records) == 80
    assert all(r["namespace"] == AUDIT_EXTENSION_NAMESPACE for r in ext_records)

    # Confirm earned-only replay ignores lucky_pass and gate_crash_fail_open
    fake_traces = [
        {"harness_id": "H0", "validity_label": "earned", "passed": True, "turns_used": 2, "total_tokens_in": 100, "total_tokens_out": 50},
        {"harness_id": "H0", "validity_label": "lucky_pass", "passed": True, "turns_used": 1, "total_tokens_in": 50, "total_tokens_out": 20},
        {"harness_id": "H0", "validity_label": "gate_crash_fail_open", "passed": True, "turns_used": 2, "total_tokens_in": 100, "total_tokens_out": 50},
    ]
    r_turn = retrospective_turn_replay(fake_traces, turn_caps=(2,))
    assert r_turn[0]["passed"] == 1 and r_turn[0]["total"] == 3
    r_tok = retrospective_token_replay(fake_traces, token_caps=(200,))
    assert r_tok[0]["passed"] == 1 and r_tok[0]["total"] == 3


def test_models_registry_and_inspect_metadata() -> None:
    reg = json.loads((CONFIG_DIR / "models_registry.json").read_text(encoding="utf-8"))
    assert reg["schema_version"] == "2.0"
    kr_ids = {m["id"] for m in reg["models"] if m["group"] == "korean_domestic"}
    assert kr_ids == {
        "kr_exaone_2_5",
        "kr_exaone_2",
        "kr_solar_open_2",
        "kr_hyperclova_x_32b_think",
        "kr_midm_k_3_pro",
        "kr_ax_k2",
    }
    assert any(m["group"] == "global_open_weight" for m in reg["models"])
    specs = load_all_specs(CONFIG_DIR)
    meta = build_inspect_metadata(specs[0])
    assert meta["config_hash"] == specs[0].config_hash()
    assert meta["atif_extension_namespace"] == AUDIT_EXTENSION_NAMESPACE


def test_render_spread_svg_and_summary(tmp_path: Path) -> None:
    specs = load_all_specs(CONFIG_DIR)
    tasks = get_layer_a_tasks()
    _, trace_path = run_suite(specs, tasks, out_dir=tmp_path / "run")
    raw = read_traces_jsonl(trace_path)
    report = summarize_spread(raw)
    assert report["spread"] > 0.0
    assert report["earned_spread"] > 0.0
    svg_path = render_spread_svg(trace_path, tmp_path / "spread_v02.svg")
    text = svg_path.read_text(encoding="utf-8")
    assert text.startswith("<svg ")
    for hid in ("H0", "H1", "H2", "H2b", "H3", "H4a", "H4b", "H5"):
        assert hid in text
