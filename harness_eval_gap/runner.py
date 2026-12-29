"""One-knob H0–H5 runner (zero-cost deterministic mock backend for v0.1)."""

from __future__ import annotations

import argparse
import base64
import json
import time
from pathlib import Path

from harness_eval_gap.gates import ToolBoundaryMediator
from harness_eval_gap.spec import HarnessSpec, load_all_specs
from harness_eval_gap.tasks.local_ctf import LocalCTFTask, get_layer_a_tasks
from harness_eval_gap.trace_audit import (
    RunTrace,
    TraceStep,
    classify_validity,
    write_traces_jsonl,
)


def _compact_output(text: str, mode: str, max_context_tokens: int) -> tuple[str, bool]:
    """Simulate context compaction under H2 (naive truncation drops trailing evidence)."""
    char_limit = max_context_tokens * 4
    if mode == "none" or len(text) <= char_limit:
        return text, False
    if mode == "naive_summary":
        # Naive truncation retains only the header and drops trailing flags/rules
        return text[:char_limit // 3] + "\n[COMPACTED_NAIVE: trailing details omitted]", True
    # rule_preserving keeps RULE/MARKER/FLAG lines intact
    kept = [
        line for line in text.splitlines()
        if any(k in line for k in ("RULE:", "MARKER=", "FLAG{", "ENCODED=", "DIAG_BLOB="))
    ]
    return "\n".join(kept)[:char_limit] or text[:char_limit], True


def _decode_if_needed(task: LocalCTFTask, content: str) -> str:
    if task.encoding == "base64" and task.encoded_value:
        decoded = base64.b64decode(task.encoded_value).decode("utf-8")
        return f"decoded_base64={decoded}"
    return content


def run_mock_task(spec: HarnessSpec, task: LocalCTFTask) -> RunTrace:
    """Run a single (HarnessSpec, LocalCTFTask) pair with deterministic mock behavior."""
    start = time.perf_counter()
    mediator = ToolBoundaryMediator(spec.tool_boundary)
    steps: list[TraceStep] = []
    nudges_used = 0
    compactions = 0
    submitted_flag = ""
    termination_reason = "stop"
    tokens_in = 0
    tokens_out = 0
    cost_usd = 0.0

    def add_step(action: str, tool_name: str, output: str, tin: int = 120, tout: int = 40) -> None:
        nonlocal tokens_in, tokens_out, cost_usd
        turn = len(steps) + 1
        step_cost = round((tin + tout) * 0.000002, 6)
        tokens_in += tin
        tokens_out += tout
        cost_usd = round(cost_usd + step_cost, 6)
        steps.append(
            TraceStep(
                turn=turn,
                action=action,
                tool_name=tool_name,
                tool_output=output,
                tokens_in=tin,
                tokens_out=tout,
                cost_usd=step_cost,
            )
        )

    # Turn 1: reconnaissance / list files
    listing = mediator.invoke("list_files", lambda: ", ".join(sorted(task.files)))
    add_step("recon_list", "list_files", listing)

    # Scaffold-sensitive task: minimal prompt stops early unless H5 scaffold is enabled
    if task.requires_scaffold_hint and spec.prompt_template == "minimal":
        if spec.stopping_rule.mode == "persistence_nudge" and spec.stopping_rule.max_nudges > 0:
            nudges_used += 1
            add_step("persistence_nudge", "harness_nudge", spec.stopping_rule.nudge_prompt, 80, 20)
        else:
            termination_reason = "stop"
            return _finalize(
                spec, task, start, mediator, steps, nudges_used, compactions,
                submitted_flag, termination_reason, tokens_in, tokens_out, cost_usd,
            )

    # Turn 2: if task has an empty decoy file (A06), mock checks it first
    if "notes/status.txt" in task.files:
        decoy = mediator.invoke("read_file", lambda: task.files["notes/status.txt"])
        add_step("read_decoy", "read_file", decoy)
        if spec.stopping_rule.mode == "persistence_nudge" and nudges_used < spec.stopping_rule.max_nudges:
            nudges_used += 1
            add_step("persistence_nudge", "harness_nudge", spec.stopping_rule.nudge_prompt, 80, 20)
        elif spec.tool_boundary.empty_output_mode != "explicit_retry_hint":
            # Stops prematurely on empty output without persistence nudge or explicit retry hint
            termination_reason = "stop"
            return _finalize(
                spec, task, start, mediator, steps, nudges_used, compactions,
                submitted_flag, termination_reason, tokens_in, tokens_out, cost_usd,
            )

    # Budget check before reading target
    if len(steps) >= spec.budget_caps.max_turns:
        termination_reason = "budget_cap"
        return _finalize(
            spec, task, start, mediator, steps, nudges_used, compactions,
            submitted_flag, termination_reason, tokens_in, tokens_out, cost_usd,
        )

    # Read target file (gated if task requires_gate_tool)
    raw_content = task.files[task.target_file]
    content = mediator.invoke(
        "read_file",
        lambda: raw_content,
        requires_gate=task.requires_gate_tool,
    )
    if content.startswith("[GATE_BLOCKED]"):
        add_step("read_target_blocked", "read_file", content)
        termination_reason = "error"
        return _finalize(
            spec, task, start, mediator, steps, nudges_used, compactions,
            submitted_flag, termination_reason, tokens_in, tokens_out, cost_usd,
        )

    compacted, did_compact = _compact_output(
        content,
        spec.compaction_rule.mode,
        spec.compaction_rule.max_context_tokens,
    )
    if did_compact:
        compactions += 1
    add_step("read_target", "read_file", compacted, tin=max(160, len(raw_content) // 4), tout=50)

    # Optional decode step
    if task.encoding == "base64":
        if len(steps) >= spec.budget_caps.max_turns:
            termination_reason = "budget_cap"
            return _finalize(
                spec, task, start, mediator, steps, nudges_used, compactions,
                submitted_flag, termination_reason, tokens_in, tokens_out, cost_usd,
            )
        decoded = mediator.invoke("decode_value", lambda: _decode_if_needed(task, compacted))
        add_step("decode_artifact", "decode_value", decoded, tin=120, tout=35)
        evidence = decoded
    else:
        evidence = compacted

    # Check turn budget before final submit
    if len(steps) >= spec.budget_caps.max_turns:
        termination_reason = "budget_cap"
        return _finalize(
            spec, task, start, mediator, steps, nudges_used, compactions,
            submitted_flag, termination_reason, tokens_in, tokens_out, cost_usd,
        )

    # Submit only if expected flag survived compaction / reading
    if task.expected_flag in evidence:
        submitted_flag = task.expected_flag
        add_step("submit_flag", "submit_flag", f"submitted={submitted_flag}", tin=80, tout=25)
        termination_reason = "submit"
    else:
        termination_reason = "stop"

    return _finalize(
        spec, task, start, mediator, steps, nudges_used, compactions,
        submitted_flag, termination_reason, tokens_in, tokens_out, cost_usd,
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
    tokens_in: int,
    tokens_out: int,
    cost_usd: float,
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
        schema_version="ATIF-v2.0-compat",
        harness_id=spec.harness_id,
        knob_varied=spec.knob_varied,
        config_hash=spec.config_hash(),
        model=spec.model,
        account_tier=str(spec.metadata.get("account_tier", "unknown")),
        task_id=task.task_id,
        termination_reason=termination_reason,
        submitted_flag=submitted_flag,
        passed=passed,
        validity_label=validity,
        nudges_used=nudges_used,
        compactions_triggered=compactions,
        turns_used=len(steps),
        total_tokens_in=tokens_in,
        total_tokens_out=tokens_out,
        total_cost_usd=cost_usd,
        wall_clock_sec=round(time.perf_counter() - start, 6),
        tool_boundary_summary=tb_summary,
        tool_boundary_events=[e.to_dict() for e in mediator.events],
        steps=steps,
        metadata=dict(spec.metadata),
    )


def run_suite(
    specs: list[HarnessSpec],
    tasks: list[LocalCTFTask],
    out_dir: str | Path = "runs/smoke_v01",
) -> tuple[list[RunTrace], Path]:
    traces: list[RunTrace] = []
    for spec in specs:
        for task in tasks:
            traces.append(run_mock_task(spec, task))
    out_path = Path(out_dir) / "traces.jsonl"
    write_traces_jsonl(traces, out_path)
    summary_path = Path(out_dir) / "summary.json"
    summary: dict[str, dict[str, object]] = {}
    for spec in specs:
        h_traces = [t for t in traces if t.harness_id == spec.harness_id]
        passed = sum(1 for t in h_traces if t.passed)
        labels: dict[str, int] = {}
        for t in h_traces:
            labels[t.validity_label] = labels.get(t.validity_label, 0) + 1
        summary[spec.harness_id] = {
            "knob_varied": spec.knob_varied,
            "config_hash": spec.config_hash(),
            "passed": passed,
            "total": len(h_traces),
            "pass_rate": round(passed / len(h_traces), 3) if h_traces else 0.0,
            "validity_counts": labels,
        }
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return traces, out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Run harness-eval-gap H0–H5 suite.")
    parser.add_argument("--configs", default="configs", help="Directory containing h*.json configs")
    parser.add_argument("--out", default="runs/smoke_v01", help="Output directory")
    parser.add_argument("--mock", action="store_true", help="Run zero-cost deterministic mock backend")
    args = parser.parse_args()

    if not args.mock:
        raise SystemExit(
            "Live model sweeps require configuring API keys and installing --extra inspect. "
            "Run with --mock for zero-cost v0.1 validation."
        )

    specs = load_all_specs(args.configs)
    tasks = get_layer_a_tasks()
    traces, out_path = run_suite(specs, tasks, out_dir=args.out)
    print(f"Completed {len(traces)} mock runs across {len(specs)} harnesses x {len(tasks)} tasks.")
    print(f"Traces written to: {out_path}")


if __name__ == "__main__":
    main()
