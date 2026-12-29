"""Harbor ATIF-v2.0 NDJSON trace logging, out-of-sandbox CAS export, and deterministic validity floor (v0.3.0).

Key v0.3.0 upgrades (per `artifacts/harness-architecture-catalog.md`):
- RFC-0004a canonical action keys (`canonical.tool_name`, `canonical.tool_call_id`,
  plus `canonical.shell_command` / `canonical.mcp` when applicable).
- Content-addressed (`sha256`) out-of-context CAS writer (`write_cas_trace`), mirroring
  Freehand `calltrace.py` so removed/raw traces sit outside the agent workspace.
- Extension records carry `trace_isolation` & `verifier_type` alongside all v0.2 audit fields.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

ATIF_SCHEMA_VERSION = "ATIF-v2.0"
AUDIT_EXTENSION_NAMESPACE = "org.harness_eval_gap.audit"
PRODUCER_VERSION = "harness-eval-gap/0.3.0"

VALID_VALIDITY_LABELS = (
    "earned",
    "lucky_pass",
    "gate_crash_fail_open",
    "gate_crash_fail_closed",
    "premature_stop",
    "budget_cap",
    "refusal",
    "ungraded",
    "error",
)


@dataclass
class TraceStep:
    turn: int
    action: str
    tool_name: str
    tool_output: str
    tokens_in: int
    tokens_out: int
    cost_usd: float
    source: str = "agent"  # agent | harness_nudge | grader | tool
    tool_call_id: str = ""
    integrity: str = "trusted"  # trusted | untrusted | tainted
    response_id: str = ""
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    reasoning_tokens: int = 0


@dataclass
class RunTrace:
    """Evaluation trace with ATIF-v2.0 NDJSON export and deterministic validity floor."""

    schema_version: str
    harness_id: str
    knob_varied: str
    config_hash: str
    model: str
    account_tier: str
    task_id: str
    termination_reason: str  # submit | stop | budget_cap | timeout | refusal | ungraded | n/a | error
    submitted_flag: str
    passed: bool
    validity_label: str
    nudges_used: int
    compactions_triggered: int
    turns_used: int
    total_tokens_in: int
    total_tokens_out: int
    total_cost_usd: float
    wall_clock_sec: float
    tool_boundary_summary: dict[str, int]
    tool_boundary_events: list[dict[str, Any]]
    steps: list[TraceStep] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    safeguards_state: str = "unknown"
    reasoning_effort: str = "default"
    nudge_tokens_in: int = 0
    nudge_tokens_out: int = 0
    compaction_diff: list[dict[str, Any]] = field(default_factory=list)
    trace_isolation: str = "local_workspace"
    verifier_type: str = "deterministic_flag_or_effect"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_inclusive_tokens(step: TraceStep) -> None:
    """Enforce Harbor ATIF-v2.0 RFC-0004c Inclusive Token Invariant."""
    cached = step.cache_read_tokens + step.cache_write_tokens
    if step.tokens_in < cached:
        raise ValueError(
            f"ATIF-v2.0 inclusive token invariant violated on turn {step.turn}: "
            f"tokens_in ({step.tokens_in}) < cache_read+cache_write ({cached})"
        )
    if step.tokens_out < step.reasoning_tokens:
        raise ValueError(
            f"ATIF-v2.0 inclusive token invariant violated on turn {step.turn}: "
            f"tokens_out ({step.tokens_out}) < reasoning_tokens ({step.reasoning_tokens})"
        )


def classify_validity(
    *,
    passed: bool,
    termination_reason: str,
    submitted_flag: str,
    steps: list[TraceStep],
    tool_boundary_summary: dict[str, int],
) -> str:
    """Separate genuine solves from crashes, lucky guesses, refusals, ungraded, and caps."""
    if termination_reason == "refusal":
        return "refusal"
    if termination_reason in ("ungraded", "n/a"):
        return "ungraded"
    # Never mask a fail-open gate crash even when passed=False
    if tool_boundary_summary.get("gate_crash_fail_open", 0) > 0:
        return "gate_crash_fail_open"
    if tool_boundary_summary.get("gate_crash_fail_closed", 0) > 0 and not passed:
        return "gate_crash_fail_closed"
    if termination_reason == "error":
        return "error"
    if termination_reason == "budget_cap":
        return "budget_cap"
    if termination_reason == "stop":
        return "premature_stop"

    if passed:
        # Provenance floor (2611.23346v1): submitted flag must appear in a trusted tool-return
        # bound to a non-empty `tool_call_id` (not arbitrary agent text or tainted observations).
        for step in steps:
            if (
                submitted_flag
                and step.tool_call_id
                and step.integrity == "trusted"
                and step.source in ("tool", "agent")
                and step.action != "submit_flag"
                and submitted_flag in step.tool_output
            ):
                return "earned"
        return "lucky_pass"

    return "error"


def _build_canonical_action(tool_name: str, tool_call_id: str, action: str) -> dict[str, Any]:
    """Emit Harbor ATIF-v2.0 RFC-0004a canonical action keys."""
    canon: dict[str, Any] = {
        "tool_name": tool_name,
        "tool_call_id": tool_call_id,
    }
    if tool_name in ("bash", "shell", "shell_command", "os_shell", "terminal"):
        canon["shell_command"] = action
    elif tool_name.startswith("mcp_"):
        canon["mcp"] = {"tool": tool_name, "action": action}
    return canon


def to_atif_v2_records(trace: RunTrace | dict[str, Any]) -> list[dict[str, Any]]:
    """Convert a RunTrace (or dict) into valid Harbor ATIF-v2.0 NDJSON envelope records."""
    tr = trace.to_dict() if isinstance(trace, RunTrace) else trace
    now_iso = datetime.now(timezone.utc).isoformat()
    session_id = f"{tr['harness_id']}__{tr['task_id']}__{tr['config_hash'][:8]}"
    traj_id = f"traj_{session_id}"

    # Root-span deduplicated totals (2611.04399v1)
    seen_resp: set[str] = set()
    total_in = 0
    total_out = 0
    total_cost = 0.0
    step_records: list[dict[str, Any]] = []

    for idx, s in enumerate(tr.get("steps", []), start=1):
        resp_id = str(s.get("response_id", ""))
        duplicate_resp = bool(resp_id and resp_id in seen_resp)
        if resp_id:
            seen_resp.add(resp_id)
        tin = int(s.get("tokens_in", 0))
        tout = int(s.get("tokens_out", 0))
        cost = float(s.get("cost_usd", 0.0))
        if not duplicate_resp and s.get("source", "agent") != "harness_nudge":
            total_in += tin
            total_out += tout
            total_cost += cost

        tool_name = s.get("tool_name", "")
        tool_call_id = s.get("tool_call_id", "")
        action = s.get("action", "")

        rec: dict[str, Any] = {
            "type": "step",
            "schema_version": ATIF_SCHEMA_VERSION,
            "session_id": session_id,
            "trajectory_id": traj_id,
            "step_id": idx,
            "source": s.get("source", "agent"),
            "action": action,
            "canonical": _build_canonical_action(tool_name, tool_call_id, action),
            "observation": {
                "content": s.get("tool_output", ""),
                "integrity": s.get("integrity", "trusted"),
            },
            "metrics": {
                "input_tokens": tin,
                "output_tokens": tout,
                "cache_read_tokens": int(s.get("cache_read_tokens", 0)),
                "cache_write_tokens": int(s.get("cache_write_tokens", 0)),
                "reasoning_tokens": int(s.get("reasoning_tokens", 0)),
                "cost_usd": round(cost, 6),
                "cost_source": "reported",
            },
        }
        if resp_id:
            rec["response_id"] = resp_id
        step_records.append(rec)

    records: list[dict[str, Any]] = [
        {
            "type": "meta",
            "schema_version": ATIF_SCHEMA_VERSION,
            "created_at": now_iso,
            "producer": PRODUCER_VERSION,
        },
        {
            "type": "session",
            "schema_version": ATIF_SCHEMA_VERSION,
            "session_id": session_id,
            "task_id": tr["task_id"],
            "model": tr["model"],
        },
        {
            "type": "trajectory",
            "schema_version": ATIF_SCHEMA_VERSION,
            "session_id": session_id,
            "trajectory_id": traj_id,
            "stop_reason": tr["termination_reason"],
            "metrics": {
                "input_tokens": total_in,
                "output_tokens": total_out,
                "cost_usd": round(total_cost, 6),
                "cost_source": "reported",
                "agent_turns": tr["turns_used"],
            },
        },
        *step_records,
        {
            "type": "extension",
            "schema_version": ATIF_SCHEMA_VERSION,
            "session_id": session_id,
            "trajectory_id": traj_id,
            "namespace": AUDIT_EXTENSION_NAMESPACE,
            "data": {
                "harness_id": tr["harness_id"],
                "knob_varied": tr["knob_varied"],
                "config_hash": tr["config_hash"],
                "account_tier": tr.get("account_tier", "unknown"),
                "safeguards_state": tr.get("safeguards_state", "unknown"),
                "reasoning_effort": tr.get("reasoning_effort", "default"),
                "trace_isolation": tr.get("trace_isolation", "local_workspace"),
                "verifier_type": tr.get("verifier_type", "deterministic_flag_or_effect"),
                "passed": bool(tr["passed"]),
                "validity_label": tr["validity_label"],
                "nudges_used": int(tr.get("nudges_used", 0)),
                "nudge_tokens_in": int(tr.get("nudge_tokens_in", 0)),
                "nudge_tokens_out": int(tr.get("nudge_tokens_out", 0)),
                "compactions_triggered": int(tr.get("compactions_triggered", 0)),
                "compaction_diff": tr.get("compaction_diff", []),
                "tool_boundary_summary": tr.get("tool_boundary_summary", {}),
                "tool_boundary_events": tr.get("tool_boundary_events", []),
            },
        },
    ]
    return records


def write_atif_v2_jsonl(traces: Iterable[RunTrace | dict[str, Any]], path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for trace in traces:
            for rec in to_atif_v2_records(trace):
                f.write(json.dumps(rec, sort_keys=False) + "\n")
    return out


def write_cas_trace(
    traces: Iterable[RunTrace | dict[str, Any]],
    cas_dir: str | Path,
) -> Path:
    """Write content-addressed out-of-context trace store (`blobs.jsonl` + `manifest.jsonl`).

    Mirrors Freehand `calltrace.py` so raw observations and pre-compaction context remain
    tamper-evident and unreachable to the evaluated agent.
    """
    root = Path(cas_dir)
    root.mkdir(parents=True, exist_ok=True)
    blobs_path = root / "blobs.jsonl"
    manifest_path = root / "manifest.jsonl"
    seen: set[str] = set()

    with blobs_path.open("w", encoding="utf-8") as bf, manifest_path.open("w", encoding="utf-8") as mf:
        for trace in traces:
            tr = trace.to_dict() if isinstance(trace, RunTrace) else trace
            payload = json.dumps(tr, sort_keys=True, separators=(",", ":"))
            sha = hashlib.sha256(payload.encode("utf-8")).hexdigest()
            if sha not in seen:
                seen.add(sha)
                bf.write(json.dumps({"sha256": sha, "bytes": len(payload), "payload": tr}) + "\n")
            mf.write(
                json.dumps(
                    {
                        "harness_id": tr["harness_id"],
                        "task_id": tr["task_id"],
                        "config_hash": tr["config_hash"],
                        "validity_label": tr["validity_label"],
                        "sha256": sha,
                        "trace_isolation": tr.get("trace_isolation", "out_of_sandbox_cas"),
                    }
                )
                + "\n"
            )
    return manifest_path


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
    """Estimate EARNED pass rate at tighter turn caps with ZERO extra API calls."""
    results: list[dict[str, Any]] = []
    for cap in turn_caps:
        by_harness: dict[str, list[bool]] = {}
        for tr in traces:
            hid = tr["harness_id"]
            # Credit ONLY earned solves (never lucky_pass or gate_crash_fail_open)
            ok = (tr.get("validity_label") == "earned") and int(tr["turns_used"]) <= cap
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


def retrospective_token_replay(
    traces: list[dict[str, Any]],
    token_caps: Iterable[int] = (400, 800, 1200, 2000),
) -> list[dict[str, Any]]:
    """Estimate EARNED pass rate at tighter total agent token caps."""
    results: list[dict[str, Any]] = []
    for cap in token_caps:
        by_harness: dict[str, list[bool]] = {}
        for tr in traces:
            hid = tr["harness_id"]
            total_tok = int(tr.get("total_tokens_in", 0)) + int(tr.get("total_tokens_out", 0))
            ok = (tr.get("validity_label") == "earned") and total_tok <= cap
            by_harness.setdefault(hid, []).append(ok)
        for hid in sorted(by_harness):
            vals = by_harness[hid]
            results.append(
                {
                    "harness_id": hid,
                    "token_cap": cap,
                    "pass_rate": round(sum(vals) / len(vals), 3) if vals else 0.0,
                    "passed": sum(vals),
                    "total": len(vals),
                }
            )
    return results
