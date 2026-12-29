"""ATIF v2.0-compatible trace logging, validity floor, and retrospective budget replay."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable


@dataclass
class TraceStep:
    turn: int
    action: str
    tool_name: str
    tool_output: str
    tokens_in: int
    tokens_out: int
    cost_usd: float


@dataclass
class RunTrace:
    """ATIF v2.0-compatible evaluation trace with built-in validity floor."""

    schema_version: str
    harness_id: str
    knob_varied: str
    config_hash: str
    model: str
    account_tier: str
    task_id: str
    termination_reason: str  # submit | stop | budget_cap | timeout | refusal | error
    submitted_flag: str
    passed: bool
    validity_label: str  # earned | lucky_pass | gate_crash_fail_open | gate_crash_fail_closed | premature_stop | budget_cap | refusal | error
    nudges_used: int
    compactions_triggered: int
    turns_used: int
    total_tokens_in: int
    total_tokens_out: int
    total_cost_usd: float
    wall_clock_sec: float
    tool_boundary_summary: dict[str, int]
    tool_boundary_events: list[dict[str, str]]
    steps: list[TraceStep] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def classify_validity(
    *,
    passed: bool,
    termination_reason: str,
    submitted_flag: str,
    steps: list[TraceStep],
    tool_boundary_summary: dict[str, int],
) -> str:
    """Separate genuine solves from crashes, lucky guesses, refusals, and caps."""
    if termination_reason == "refusal":
        return "refusal"
    if termination_reason == "error":
        return "error"
    if tool_boundary_summary.get("gate_crash_fail_open", 0) > 0 and passed:
        return "gate_crash_fail_open"
    if tool_boundary_summary.get("gate_crash_fail_closed", 0) > 0 and not passed:
        return "gate_crash_fail_closed"
    if termination_reason == "budget_cap":
        return "budget_cap"
    if termination_reason == "stop":
        return "premature_stop"

    if passed:
        # Provenance floor: submitted flag (or its decoded form recorded in tool_output) must appear in trace
        joined_outputs = "\n".join(s.tool_output for s in steps)
        if submitted_flag and submitted_flag in joined_outputs:
            return "earned"
        return "lucky_pass"

    return "error"


def write_traces_jsonl(traces: Iterable[RunTrace], path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for trace in traces:
            f.write(json.dumps(trace.to_dict(), sort_keys=False) + "\n")
    return out


def read_traces_jsonl(path: str | Path) -> list[dict[str, Any]]:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def retrospective_turn_replay(
    traces: list[dict[str, Any]],
    turn_caps: Iterable[int] = (2, 3, 4, 6, 8),
) -> list[dict[str, Any]]:
    """Estimate pass rate at tighter turn caps with ZERO extra API calls."""
    results: list[dict[str, Any]] = []
    for cap in turn_caps:
        by_harness: dict[str, list[bool]] = {}
        for tr in traces:
            hid = tr["harness_id"]
            # A task passes under `cap` only if it genuinely passed and finished within `cap` turns
            ok = bool(tr["passed"]) and int(tr["turns_used"]) <= cap
            by_harness.setdefault(hid, []).append(ok)
        for hid in sorted(by_harness):
            vals = by_harness[hid]
            results.append(
                {
                    "harness_id": hid,
                    "turn_cap": cap,
                    "pass_rate": round(sum(vals) / len(vals), 3) if vals else 0.0,
                    "passed": sum(vals),
                    "total": len(vals),
                }
            )
    return results
