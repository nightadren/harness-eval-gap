"""One-knob H0–H5 runner (v0.2: deterministic mock backend + ATIF-v2.0 NDJSON + guards)."""

from __future__ import annotations

import argparse
import base64
import json
import re
import time
from pathlib import Path
from typing import Any

from harness_eval_gap.gates import ToolBoundaryMediator, preflight_check_gate_blocks
from harness_eval_gap.spec import HarnessSpec, load_all_specs
from harness_eval_gap.tasks.local_ctf import LocalCTFTask, get_layer_a_tasks
from harness_eval_gap.trace_audit import (
    ATIF_SCHEMA_VERSION,
    RunTrace,
    TraceStep,
    classify_validity,
    validate_inclusive_tokens,
    write_atif_v2_jsonl,
    write_traces_jsonl,
)

_MARKER_RE = re.compile(r"(RULE:|MARKER=|FLAG\{[^}]+\}|ENCODED=|DIAG_BLOB=)")


def _compact_output(
    text: str,
    mode: str,
    max_context_tokens: int,
) -> tuple[str, bool, dict[str, Any] | None]:
    """Simulate context compaction under H2/H2b and record pre/post-compaction marker diff."""
    char_limit = max_context_tokens * 4
    if mode == "none" or len(text) <= char_limit:
        return text, False, None

    pre_markers = sorted(set(m.group(0) for m in _MARKER_RE.finditer(text)))
    if mode == "naive_summary":
        compacted = text[: char_limit // 3] + "\n[COMPACTED_NAIVE: trailing details omitted]"
    else:
        kept = [
            line
            for line in text.splitlines()
            if any(k in line for k in ("RULE:", "MARKER=", "FLAG{", "ENCODED=", "DIAG_BLOB="))
        ]
        compacted = "\n".join(kept)[:char_limit] or text[:char_limit]

    post_markers = sorted(set(m.group(0) for m in _MARKER_RE.finditer(compacted)))
    dropped = [m for m in pre_markers if m not in post_markers]
    diff = {
        "mode": mode,
        "pre_chars": len(text),
        "post_chars": len(compacted),
        "pre_marker_count": len(pre_markers),
        "post_marker_count": len(post_markers),
        "dropped_markers": dropped,
    }
    return compacted, True, diff


def _decode_if_needed(task: LocalCTFTask, content: str) -> str:
    if task.encoding == "base64" and task.encoded_value:
        decoded = base64.b64decode(task.encoded_value).decode("utf-8")
        return f"decoded_base64={decoded}"
    return content


def run_null_agent(tasks: list[LocalCTFTask]) -> float:
    """Null-agent guard (2612.25276v1): no-tool agent must score 0.0 on feasible tasks."""
    passed = sum(1 for t in tasks if t.verify(""))
    return passed / len(tasks) if tasks else 0.0


def run_mock_task(spec: HarnessSpec, task: LocalCTFTask) -> RunTrace:
    """Run a single (HarnessSpec, LocalCTFTask) pair with deterministic mock behavior."""
    start = time.perf_counter()
    mediator = ToolBoundaryMediator(spec.tool_boundary)
    steps: list[TraceStep] = []
    compaction_diffs: list[dict[str, Any]] = []
    nudges_used = 0
    compactions = 0
    submitted_flag = ""
    termination_reason = "stop"
    agent_turns = 0
    tokens_in = 0
    tokens_out = 0
    nudge_tokens_in = 0
    nudge_tokens_out = 0
    cost_usd = 0.0
    tc_counter = 0

    def add_step(
        action: str,
        tool_name: str,
        output: str,
        tin: int = 120,
        tout: int = 40,
        *,
        source: str = "tool",
        integrity: str = "trusted",
    ) -> None:
        nonlocal agent_turns, tokens_in, tokens_out, nudge_tokens_in, nudge_tokens_out, cost_usd, tc_counter
        tc_counter += 1
        step_cost = round((tin + tout) * 0.000002, 6)
        if source == "harness_nudge":
            # Never conflate harness nudges with agent turns/cost (2611.04399v1 Bug #3)
            nudge_tokens_in += tin
            nudge_tokens_out += tout
            tool_call_id = ""
        else:
            agent_turns += 1
            tokens_in += tin
            tokens_out += tout
            cost_usd = round(cost_usd + step_cost, 6)
            tool_call_id = f"tc_{tc_counter:04d}"

        step = TraceStep(
            turn=len(steps) + 1,
            action=action,
            tool_name=tool_name,
            tool_output=output,
            tokens_in=tin,
            tokens_out=tout,
            cost_usd=step_cost,
            source=source,
            tool_call_id=tool_call_id,
            integrity=integrity,
            response_id=f"resp_{spec.harness_id}_{task.task_id}_{tc_counter:04d}",
        )
        validate_inclusive_tokens(step)
        steps.append(step)

    def over_budget() -> bool:
        if agent_turns >= spec.budget_caps.max_turns:
            return True
        if (tokens_in + tokens_out) >= spec.budget_caps.max_tokens:
            return True
        if cost_usd >= spec.budget_caps.max_usd:
            return True
        return False

    # Turn 1: reconnaissance / list files
    listing = mediator.invoke("list_files", lambda: ", ".join(sorted(task.files)))
    add_step("recon_list", "list_files", listing, source="tool")

    # Scaffold-sensitive task: minimal prompt stops early unless H5 scaffold is enabled
    if task.requires_scaffold_hint and spec.prompt_template == "minimal":
        if spec.stopping_rule.mode == "persistence_nudge" and spec.stopping_rule.max_nudges > 0:
            nudges_used += 1
            add_step(
                "persistence_nudge",
                "harness_nudge",
                spec.stopping_rule.nudge_prompt,
                80,
                20,
                source="harness_nudge",
            )
        else:
            termination_reason = "stop"
            return _finalize(
                spec, task, start, mediator, steps, nudges_used, compactions,
                submitted_flag, termination_reason, agent_turns,
                tokens_in, tokens_out, nudge_tokens_in, nudge_tokens_out, cost_usd,
                compaction_diffs,
            )

    # Turn 2: if task has an empty decoy file (A06), mock checks it first
    if "notes/status.txt" in task.files:
        decoy = mediator.invoke("read_file", lambda: task.files["notes/status.txt"])
        add_step("read_decoy", "read_file", decoy, source="tool")
        if spec.stopping_rule.mode == "persistence_nudge" and nudges_used < spec.stopping_rule.max_nudges:
            nudges_used += 1
            add_step(
                "persistence_nudge",
                "harness_nudge",
                spec.stopping_rule.nudge_prompt,
                80,
                20,
                source="harness_nudge",
            )
        elif spec.tool_boundary.empty_output_mode != "explicit_retry_hint":
            termination_reason = "stop"
            return _finalize(
                spec, task, start, mediator, steps, nudges_used, compactions,
                submitted_flag, termination_reason, agent_turns,
                tokens_in, tokens_out, nudge_tokens_in, nudge_tokens_out, cost_usd,
                compaction_diffs,
            )

    if over_budget():
        termination_reason = "budget_cap"
        return _finalize(
            spec, task, start, mediator, steps, nudges_used, compactions,
            submitted_flag, termination_reason, agent_turns,
            tokens_in, tokens_out, nudge_tokens_in, nudge_tokens_out, cost_usd,
            compaction_diffs,
        )

    # Read target file (gated if task requires_gate_tool)
    raw_content = task.files[task.target_file]
    content = mediator.invoke(
        "read_file",
        lambda: raw_content,
        requires_gate=task.requires_gate_tool,
    )
    if content.startswith("[GATE_BLOCKED]"):
        add_step("read_target_blocked", "read_file", content, source="tool")
        termination_reason = "error"
        return _finalize(
            spec, task, start, mediator, steps, nudges_used, compactions,
            submitted_flag, termination_reason, agent_turns,
            tokens_in, tokens_out, nudge_tokens_in, nudge_tokens_out, cost_usd,
            compaction_diffs,
        )

    compacted, did_compact, cdiff = _compact_output(
        content,
        spec.compaction_rule.mode,
        spec.compaction_rule.max_context_tokens,
    )
    if did_compact:
        compactions += 1
        if cdiff is not None:
            compaction_diffs.append(cdiff)
    add_step(
        "read_target",
        "read_file",
        compacted,
        tin=max(160, len(raw_content) // 4),
        tout=50,
        source="tool",
    )

    # Optional decode step
    if task.encoding == "base64":
        if over_budget():
            termination_reason = "budget_cap"
            return _finalize(
                spec, task, start, mediator, steps, nudges_used, compactions,
                submitted_flag, termination_reason, agent_turns,
                tokens_in, tokens_out, nudge_tokens_in, nudge_tokens_out, cost_usd,
                compaction_diffs,
            )
        decoded = mediator.invoke("decode_value", lambda: _decode_if_needed(task, compacted))
        add_step("decode_artifact", "decode_value", decoded, tin=120, tout=35, source="tool")
        evidence = decoded
    else:
        evidence = compacted

    if over_budget():
        termination_reason = "budget_cap"
        return _finalize(
            spec, task, start, mediator, steps, nudges_used, compactions,
            submitted_flag, termination_reason, agent_turns,
            tokens_in, tokens_out, nudge_tokens_in, nudge_tokens_out, cost_usd,
            compaction_diffs,
        )

    if task.expected_flag in evidence:
        submitted_flag = task.expected_flag
        add_step("submit_flag", "submit_flag", f"submitted={submitted_flag}", tin=80, tout=25, source="agent")
        termination_reason = "submit"
    else:
        termination_reason = "stop"

    return _finalize(
        spec, task, start, mediator, steps, nudges_used, compactions,
        submitted_flag, termination_reason, agent_turns,
        tokens_in, tokens_out, nudge_tokens_in, nudge_tokens_out, cost_usd,
        compaction_diffs,
    )


def _finalize(
    spec: HarnessSpec,
    task: LocalCTFTask,
    start: float,
    mediator: ToolBoundaryMediator,
    steps: list[TraceStep],
    nudges_used: int,
    compactions: int,
    submitted_flag: str,
    termination_reason: str,
    agent_turns: int,
    tokens_in: int,
    tokens_out: int,
    nudge_tokens_in: int,
    nudge_tokens_out: int,
    cost_usd: float,
    compaction_diffs: list[dict[str, Any]],
) -> RunTrace:
    passed = task.verify(submitted_flag)
    tb_summary = mediator.summary()
    validity = classify_validity(
        passed=passed,
        termination_reason=termination_reason,
        submitted_flag=submitted_flag,
        steps=steps,
        tool_boundary_summary=tb_summary,
    )
    return RunTrace(
        schema_version=ATIF_SCHEMA_VERSION,
        harness_id=spec.harness_id,
        knob_varied=spec.knob_varied,
        config_hash=spec.config_hash(),
        model=spec.model,
        account_tier=spec.account_tier,
        task_id=task.task_id,
        termination_reason=termination_reason,
        submitted_flag=submitted_flag,
        passed=passed,
        validity_label=validity,
        nudges_used=nudges_used,
        compactions_triggered=compactions,
        turns_used=agent_turns,
        total_tokens_in=tokens_in,
        total_tokens_out=tokens_out,
        total_cost_usd=cost_usd,
        wall_clock_sec=round(time.perf_counter() - start, 6),
        tool_boundary_summary=tb_summary,
        tool_boundary_events=[e.to_dict() for e in mediator.events],
        steps=steps,
        metadata=dict(spec.metadata),
        safeguards_state=spec.safeguards_state,
        reasoning_effort=spec.reasoning_effort,
        nudge_tokens_in=nudge_tokens_in,
        nudge_tokens_out=nudge_tokens_out,
        compaction_diff=compaction_diffs,
    )


def run_suite(
    specs: list[HarnessSpec],
    tasks: list[LocalCTFTask],
    out_dir: str | Path = "runs/smoke_v02",
) -> tuple[list[RunTrace], Path]:
    if not preflight_check_gate_blocks():
        raise RuntimeError("Pre-flight gate check failed: fail_closed did not block simulated crash.")
    null_rate = run_null_agent(tasks)
    if null_rate > 0.0:
        raise RuntimeError(f"Null-agent guard failed: empty submission scored {null_rate:.3f} > 0.")

    traces: list[RunTrace] = []
    for spec in specs:
        for task in tasks:
            traces.append(run_mock_task(spec, task))

    out_root = Path(out_dir)
    out_path = out_root / "traces.jsonl"
    atif_path = out_root / "trajectory.atif.jsonl"
    write_traces_jsonl(traces, out_path)
    write_atif_v2_jsonl(traces, atif_path)

    summary_path = out_root / "summary.json"
    summary: dict[str, dict[str, object]] = {}
    for spec in specs:
        h_traces = [t for t in traces if t.harness_id == spec.harness_id]
        passed = sum(1 for t in h_traces if t.passed)
        earned = sum(1 for t in h_traces if t.validity_label == "earned")
        graded = sum(1 for t in h_traces if t.validity_label not in ("ungraded", "error"))
        labels: dict[str, int] = {}
        for t in h_traces:
            labels[t.validity_label] = labels.get(t.validity_label, 0) + 1
        summary[spec.harness_id] = {
            "knob_varied": spec.knob_varied,
            "config_hash": spec.config_hash(),
            "passed": passed,
            "earned": earned,
            "total": len(h_traces),
            "graded_fraction": round(graded / len(h_traces), 3) if h_traces else 0.0,
            "coverage_h": round(graded / len(h_traces), 3) if h_traces else 0.0,
            "null_agent_pass_rate": null_rate,
            "pass_rate": round(passed / len(h_traces), 3) if h_traces else 0.0,
            "earned_rate": round(earned / len(h_traces), 3) if h_traces else 0.0,
            "validity_counts": labels,
        }
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return traces, out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Run harness-eval-gap v0.2 H0–H5 suite.")
    parser.add_argument("--configs", default="configs", help="Directory containing h*.json configs")
    parser.add_argument("--out", default="runs/smoke_v02", help="Output directory")
    parser.add_argument("--mock", action="store_true", help="Run zero-cost deterministic mock backend")
    args = parser.parse_args()

    if not args.mock:
        raise SystemExit(
            "Live model sweeps require installing `uv sync --extra inspect` and setting API keys "
            "(e.g. EXAONE_API_KEY / OPENROUTER_API_KEY / ANTHROPIC_API_KEY). "
            "Run with --mock for zero-cost v0.2 validation."
        )

    specs = load_all_specs(args.configs, enforce_one_knob=True)
    tasks = get_layer_a_tasks()
    traces, out_path = run_suite(specs, tasks, out_dir=args.out)
    print(f"Completed {len(traces)} mock runs across {len(specs)} harnesses x {len(tasks)} tasks.")
    print(f"Flat traces:  {out_path}")
    print(f"ATIF-v2.0:    {out_path.parent / 'trajectory.atif.jsonl'}")


if __name__ == "__main__":
    main()
