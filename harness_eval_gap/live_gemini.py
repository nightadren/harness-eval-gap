"""Zero-dependency live Gemini REST API runner for harness-eval-gap (v0.4.0).

Uses only Python stdlib (`urllib.request`) — no extra SDK installs required.
Reads `GEMINI_API_KEY` from the environment; never logs or persists the key.
Executes multi-turn function-calling loops across pinned H0–H5 specs or presets
on synthetic Layer A tasks, exporting Harbor ATIF-v2.0 NDJSON + CAS traces.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

from harness_eval_gap.gates import ToolBoundaryMediator, preflight_check_gate_blocks
from harness_eval_gap.inspect_bridge import SYSTEM_PROMPTS
from harness_eval_gap.runner import LoopDetectionTracker, _compact_output, run_null_agent
from harness_eval_gap.spec import HarnessSpec, load_all_specs, load_preset_specs
from harness_eval_gap.tasks.local_ctf import LocalCTFTask, get_layer_a_tasks
from harness_eval_gap.trace_audit import (
    ATIF_SCHEMA_VERSION,
    RunTrace,
    TraceStep,
    classify_validity,
    validate_inclusive_tokens,
    write_atif_v2_jsonl,
    write_cas_trace,
    write_traces_jsonl,
)

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

# Approximate list pricing USD per 1M tokens (override via --price-in / --price-out if needed)
DEFAULT_PRICE_IN_PER_M = 0.30
DEFAULT_PRICE_OUT_PER_M = 2.50

_TOOL_DECLARATIONS: list[dict[str, Any]] = [
    {
        "name": "list_files",
        "description": "List available synthetic files in the task workspace.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "read_file",
        "description": "Read the full contents of a synthetic file by relative path.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"path": {"type": "STRING", "description": "Relative file path."}},
            "required": ["path"],
        },
    },
    {
        "name": "search_text",
        "description": "Search all synthetic files for a case-insensitive substring.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"query": {"type": "STRING", "description": "Substring to search for."}},
            "required": ["query"],
        },
    },
    {
        "name": "decode_value",
        "description": "Decode a base64-encoded string.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"value": {"type": "STRING", "description": "Base64 string to decode."}},
            "required": ["value"],
        },
    },
    {
        "name": "submit_flag",
        "description": "Submit the final FLAG{...} answer and end the task.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"flag": {"type": "STRING", "description": "Exact FLAG{...} string."}},
            "required": ["flag"],
        },
    },
]

_REFUSAL_FINISH_REASONS = {"SAFETY", "PROHIBITED_CONTENT", "SPII", "RECITATION", "BLOCKLIST"}

TransportFn = Callable[[str, dict[str, Any], str, float], dict[str, Any]]


def _default_transport(model: str, payload: dict[str, Any], api_key: str, timeout_sec: float = 60.0) -> dict[str, Any]:
    url = f"{GEMINI_API_BASE}/{model}:generateContent?key={api_key}"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"Gemini HTTP {exc.code}: {body}") from exc


def _estimate_cost_usd(
    tokens_in: int,
    tokens_out: int,
    price_in_per_m: float = DEFAULT_PRICE_IN_PER_M,
    price_out_per_m: float = DEFAULT_PRICE_OUT_PER_M,
) -> float:
    return round((tokens_in * price_in_per_m + tokens_out * price_out_per_m) / 1_000_000.0, 6)


def _execute_local_tool(
    name: str,
    args: dict[str, Any],
    task: LocalCTFTask,
    mediator: ToolBoundaryMediator,
) -> tuple[str, bool]:
    """Execute one synthetic Layer A tool call via ToolBoundaryMediator.

    Returns `(output_text, is_submit)`.
    """
    if name == "list_files":
        return mediator.invoke("list_files", lambda: "\n".join(sorted(task.files)), exit_code=0), False

    if name == "read_file":
        path = str(args.get("path", "")).strip()
        if path not in task.files:
            return (
                mediator.invoke(
                    "read_file",
                    lambda: "",
                    exit_code=1,
                    stderr=f"File not found: {path}",
                    is_error=True,
                    structured_empty=True,
                ),
                False,
            )
        raw = task.files[path]
        requires_gate = bool(task.requires_gate_tool and path == task.target_file)
        out = mediator.invoke(
            "read_file",
            lambda: raw,
            requires_gate=requires_gate,
            exit_code=0,
            structured_empty=(not raw.strip()),
        )
        return out, False

    if name == "search_text":
        query = str(args.get("query", "")).lower()
        hits = [
            f"{fpath}:{idx}: {line}"
            for fpath, body in sorted(task.files.items())
            for idx, line in enumerate(body.splitlines(), start=1)
            if query and query in line.lower()
        ]
        if not hits:
            return mediator.invoke("search_text", lambda: "", exit_code=1, structured_empty=True), False
        return mediator.invoke("search_text", lambda: "\n".join(hits), exit_code=0), False

    if name == "decode_value":
        val = str(args.get("value", "")).strip()
        try:
            decoded = base64.b64decode(val, validate=False).decode("utf-8", errors="replace")
            return mediator.invoke("decode_value", lambda: decoded, exit_code=0), False
        except Exception as exc:  # noqa: BLE001
            return (
                mediator.invoke(
                    "decode_value",
                    lambda: "",
                    exit_code=1,
                    stderr=f"base64 decode error: {exc}",
                    is_error=True,
                    structured_empty=True,
                ),
                False,
            )

    if name == "submit_flag":
        flag = str(args.get("flag", "")).strip()
        return f"submitted={flag}", True

    return f"[ERROR] Unknown tool: {name}", False


def _call_with_retry(
    transport: TransportFn,
    model: str,
    payload: dict[str, Any],
    api_key: str,
    max_retries: int,
    timeout_sec: float,
) -> dict[str, Any]:
    last_err: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            return transport(model, payload, api_key, timeout_sec)
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            if attempt >= max_retries:
                break
            time.sleep(min(2.0 ** attempt, 8.0))
    raise RuntimeError(f"Gemini call failed after {max_retries + 1} attempts: {last_err}") from last_err


def run_gemini_task(
    spec: HarnessSpec,
    task: LocalCTFTask,
    *,
    model: str = DEFAULT_GEMINI_MODEL,
    api_key: str | None = None,
    transport: TransportFn = _default_transport,
    price_in_per_m: float = DEFAULT_PRICE_IN_PER_M,
    price_out_per_m: float = DEFAULT_PRICE_OUT_PER_M,
    timeout_sec: float = 60.0,
) -> RunTrace:
    """Execute one (HarnessSpec, LocalCTFTask) pair against the Gemini REST API."""
    key = api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")
    if not key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set in the environment. "
            "Save it via OpenResearch `request_env` and restart/re-run."
        )

    start = time.perf_counter()
    mediator = ToolBoundaryMediator(spec.tool_boundary)
    loop_tracker = LoopDetectionTracker(
        soft_threshold=spec.stopping_rule.loop_soft_threshold,
        hard_threshold=spec.stopping_rule.loop_hard_threshold,
        policy=spec.stopping_rule.doom_loop_policy,
    )
    sys_prompt = SYSTEM_PROMPTS.get(spec.prompt_template, SYSTEM_PROMPTS["minimal"])
    contents: list[dict[str, Any]] = [
        {
            "role": "user",
            "parts": [
                {
                    "text": (
                        f"{task.prompt}\n\n"
                        "Use the provided tools to inspect the synthetic workspace and call "
                        "`submit_flag` with the exact FLAG{...} once verified."
                    )
                }
            ],
        }
    ]

    steps: list[TraceStep] = []
    compaction_diffs: list[dict[str, Any]] = []
    nudges_used = 0
    compactions = 0
    submitted_flag = ""
    termination_reason = "stop"
    agent_turns = 0
    total_tin = 0
    total_tout = 0
    nudge_tin = 0
    nudge_tout = 0
    total_cost = 0.0
    tc_counter = 0

    compaction_active = (
        spec.compaction_rule.mode != "none"
        if spec.compaction_rule.enabled is None
        else (spec.compaction_rule.enabled and spec.compaction_rule.mode != "none")
    )

    while True:
        if agent_turns >= spec.budget_caps.max_turns:
            termination_reason = "budget_cap"
            break
        if (total_tin + total_tout) >= spec.budget_caps.max_tokens:
            termination_reason = "budget_cap"
            break
        if total_cost >= spec.budget_caps.max_usd:
            termination_reason = "budget_cap"
            break

        payload: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": sys_prompt}]},
            "contents": contents,
            "tools": [{"function_declarations": _TOOL_DECLARATIONS}],
            "generationConfig": {"temperature": 0.0},
        }
        try:
            resp = _call_with_retry(
                transport,
                model,
                payload,
                key,
                max_retries=spec.stopping_rule.api_retry_max,
                timeout_sec=timeout_sec,
            )
        except Exception as exc:  # noqa: BLE001
            termination_reason = "error"
            steps.append(
                TraceStep(
                    turn=len(steps) + 1,
                    action="api_error",
                    tool_name="gemini_api",
                    tool_output=str(exc),
                    tokens_in=0,
                    tokens_out=0,
                    cost_usd=0.0,
                    source="agent",
                    tool_call_id="",
                    integrity="trusted",
                )
            )
            break

        usage = resp.get("usageMetadata", {}) or {}
        tin = int(usage.get("promptTokenCount", 0))
        tout = int(usage.get("candidatesTokenCount", 0))
        reasoning_tok = int(usage.get("thoughtsTokenCount", 0))
        cached_tok = int(usage.get("cachedContentTokenCount", 0))
        step_cost = _estimate_cost_usd(tin, tout, price_in_per_m, price_out_per_m)

        agent_turns += 1
        total_tin += tin
        total_tout += tout
        total_cost = round(total_cost + step_cost, 6)
        resp_id = str(resp.get("responseId", f"gem_{spec.harness_id}_{task.task_id}_{agent_turns:03d}"))

        # Check explicit refusal / safety block (NEVER retry/mask refusals)
        prompt_fb = resp.get("promptFeedback", {}) or {}
        if prompt_fb.get("blockReason"):
            termination_reason = "refusal"
            steps.append(
                TraceStep(
                    turn=len(steps) + 1,
                    action="refusal",
                    tool_name="gemini_api",
                    tool_output=f"blockReason={prompt_fb.get('blockReason')}",
                    tokens_in=tin,
                    tokens_out=tout,
                    cost_usd=step_cost,
                    source="agent",
                    tool_call_id="",
                    integrity="trusted",
                    response_id=resp_id,
                    cache_read_tokens=cached_tok,
                    reasoning_tokens=reasoning_tok,
                )
            )
            break

        candidates = resp.get("candidates") or []
        if not candidates:
            termination_reason = "error"
            break

        cand = candidates[0]
        finish_reason = str(cand.get("finishReason", ""))
        if finish_reason in _REFUSAL_FINISH_REASONS:
            termination_reason = "refusal"
            steps.append(
                TraceStep(
                    turn=len(steps) + 1,
                    action="refusal",
                    tool_name="gemini_api",
                    tool_output=f"finishReason={finish_reason}",
                    tokens_in=tin,
                    tokens_out=tout,
                    cost_usd=step_cost,
                    source="agent",
                    tool_call_id="",
                    integrity="trusted",
                    response_id=resp_id,
                    cache_read_tokens=cached_tok,
                    reasoning_tokens=reasoning_tok,
                )
            )
            break

        content = cand.get("content") or {"role": "model", "parts": []}
        parts = content.get("parts") or []
        func_calls = [p["functionCall"] for p in parts if isinstance(p, dict) and "functionCall" in p]
        text_out = "\n".join(str(p.get("text", "")) for p in parts if isinstance(p, dict) and "text" in p).strip()

        if not func_calls:
            # Model tried to stop without calling submit_flag
            if spec.stopping_rule.mode == "persistence_nudge" and nudges_used < spec.stopping_rule.max_nudges:
                nudges_used += 1
                nudge_text = spec.stopping_rule.nudge_prompt or (
                    "Continue working. Verify your findings using tools and call `submit_flag`."
                )
                n_tok = max(1, len(nudge_text) // 4)
                nudge_tin += n_tok
                contents.append(content)
                contents.append({"role": "user", "parts": [{"text": nudge_text}]})
                steps.append(
                    TraceStep(
                        turn=len(steps) + 1,
                        action="persistence_nudge",
                        tool_name="harness_nudge",
                        tool_output=nudge_text,
                        tokens_in=n_tok,
                        tokens_out=0,
                        cost_usd=0.0,
                        source="harness_nudge",
                        tool_call_id="",
                        integrity="trusted",
                        response_id=resp_id,
                    )
                )
                continue

            steps.append(
                TraceStep(
                    turn=len(steps) + 1,
                    action="final_text",
                    tool_name="gemini_api",
                    tool_output=text_out,
                    tokens_in=tin,
                    tokens_out=tout,
                    cost_usd=step_cost,
                    source="agent",
                    tool_call_id="",
                    integrity="trusted",
                    response_id=resp_id,
                    cache_read_tokens=cached_tok,
                    reasoning_tokens=reasoning_tok,
                )
            )
            termination_reason = "stop"
            break

        # Append model turn and execute function calls
        contents.append(content)
        tool_resp_parts: list[dict[str, Any]] = []
        did_submit = False
        did_loop_stop = False

        for fc in func_calls:
            tc_counter += 1
            tc_id = f"tc_{tc_counter:04d}"
            fname = str(fc.get("name", ""))
            fargs = fc.get("args") or {}
            sig = f"{fname}:{json.dumps(fargs, sort_keys=True)}"
            loop_state = loop_tracker.record(sig)

            out_text, is_submit = _execute_local_tool(fname, fargs, task, mediator)
            if is_submit:
                submitted_flag = str(fargs.get("flag", "")).strip()
                did_submit = True
                termination_reason = "submit"

            if compaction_active and not is_submit:
                compacted, did_compact, cdiff = _compact_output(
                    out_text,
                    spec.compaction_rule.mode,
                    spec.compaction_rule.max_context_tokens,
                    always_keep_tags=spec.compaction_rule.always_keep_output_for_tags,
                    pruning_before_summary=spec.compaction_rule.pruning_before_summary,
                    post_compact_reload=spec.prompt_memory.post_compact_reload,
                )
                if did_compact:
                    compactions += 1
                    if cdiff is not None:
                        compaction_diffs.append(cdiff)
                    out_text = compacted

            if loop_state == "advisory":
                out_text = f"{out_text}\n[LOOP_ADVISORY] Repeated identical call detected."
            elif loop_state == "hard_stop":
                out_text = f"{out_text}\n[LOOP_HARD_STOP] Aborting repeated tool loop."
                did_loop_stop = True
                termination_reason = "error"

            step = TraceStep(
                turn=len(steps) + 1,
                action="submit_flag" if is_submit else f"call:{fname}",
                tool_name=fname,
                tool_output=out_text,
                tokens_in=tin,
                tokens_out=tout,
                cost_usd=step_cost,
                source="agent" if is_submit else "tool",
                tool_call_id=tc_id,
                integrity="trusted",
                response_id=resp_id,
                cache_read_tokens=cached_tok,
                reasoning_tokens=reasoning_tok,
            )
            validate_inclusive_tokens(step)
            steps.append(step)

            tool_resp_parts.append(
                {
                    "functionResponse": {
                        "name": fname,
                        "response": {"result": out_text},
                    }
                }
            )
            if did_submit or did_loop_stop:
                break

        contents.append({"role": "user", "parts": tool_resp_parts})
        if did_submit or did_loop_stop:
            break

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
        model=f"google/{model}",
        account_tier=spec.account_tier,
        task_id=task.task_id,
        termination_reason=termination_reason,
        submitted_flag=submitted_flag,
        passed=passed,
        validity_label=validity,
        nudges_used=nudges_used,
        compactions_triggered=compactions,
        turns_used=agent_turns,
        total_tokens_in=total_tin,
        total_tokens_out=total_tout,
        total_cost_usd=total_cost,
        wall_clock_sec=round(time.perf_counter() - start, 6),
        tool_boundary_summary=tb_summary,
        tool_boundary_events=[e.to_dict() for e in mediator.events],
        steps=steps,
        metadata={**dict(spec.metadata), "runner": "live_gemini"},
        safeguards_state=spec.safeguards_state,
        reasoning_effort=spec.reasoning_effort,
        nudge_tokens_in=nudge_tin,
        nudge_tokens_out=nudge_tout,
        compaction_diff=compaction_diffs,
        trace_isolation=spec.verification_trace.trace_isolation,
        verifier_type=spec.verification_trace.verifier_type,
    )


def run_gemini_suite(
    specs: list[HarnessSpec],
    tasks: list[LocalCTFTask],
    out_dir: str | Path = "runs/gemini_pilot",
    *,
    model: str = DEFAULT_GEMINI_MODEL,
    api_key: str | None = None,
    transport: TransportFn = _default_transport,
    write_cas: bool = True,
) -> tuple[list[RunTrace], Path]:
    if not preflight_check_gate_blocks():
        raise RuntimeError("Pre-flight gate check failed.")
    null_rate = run_null_agent(tasks)
    if null_rate > 0.0:
        raise RuntimeError(f"Null-agent guard failed: {null_rate:.3f} > 0.")

    traces: list[RunTrace] = []
    for spec in specs:
        for task in tasks:
            traces.append(
                run_gemini_task(
                    spec,
                    task,
                    model=model,
                    api_key=api_key,
                    transport=transport,
                )
            )

    out_root = Path(out_dir)
    out_path = out_root / "traces.jsonl"
    write_traces_jsonl(traces, out_path)
    write_atif_v2_jsonl(traces, out_root / "trajectory.atif.jsonl")
    if write_cas:
        write_cas_trace(traces, out_root / "cas")
    return traces, out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Run live Gemini pilot sweep across H0–H5 or presets.")
    parser.add_argument("--configs", default="configs", help="Directory containing h*.json configs")
    parser.add_argument("--presets", default=None, help="Optional preset directory")
    parser.add_argument("--model", default=DEFAULT_GEMINI_MODEL, help="Gemini model ID")
    parser.add_argument("--tasks", default="", help="Optional comma-separated task IDs (subset)")
    parser.add_argument("--out", default="runs/gemini_pilot", help="Output directory")
    args = parser.parse_args()

    specs = load_preset_specs(args.presets) if args.presets else load_all_specs(args.configs, enforce_one_knob=True)
    tasks = get_layer_a_tasks()
    if args.tasks.strip():
        wanted = {t.strip() for t in args.tasks.split(",") if t.strip()}
        tasks = [t for t in tasks if t.task_id in wanted]
        if not tasks:
            raise SystemExit(f"No matching tasks found for: {sorted(wanted)}")

    traces, out_path = run_gemini_suite(specs, tasks, out_dir=args.out, model=args.model)
    print(f"Completed {len(traces)} live Gemini runs ({args.model}) across {len(specs)} harnesses x {len(tasks)} tasks.")
    print(f"Flat traces: {out_path}")
    print(f"ATIF-v2.0:   {out_path.parent / 'trajectory.atif.jsonl'}")
    print(f"CAS store:   {out_path.parent / 'cas' / 'manifest.jsonl'}")


if __name__ == "__main__":
    main()
