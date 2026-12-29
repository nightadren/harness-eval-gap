"""Conditional-spread summary (all validity labels + Coverage_h) & earned-only replay."""

from __future__ import annotations

import argparse
from typing import Any

from harness_eval_gap.trace_audit import (
    read_traces_jsonl,
    retrospective_token_replay,
    retrospective_turn_replay,
)


def summarize_spread(traces: list[dict[str, Any]]) -> dict[str, Any]:
    by_h: dict[str, list[dict[str, Any]]] = {}
    for tr in traces:
        by_h.setdefault(tr["harness_id"], []).append(tr)

    rows = []
    rates = []
    earned_rates = []
    for hid in sorted(by_h):
        items = by_h[hid]
        total = len(items)
        passed = sum(1 for x in items if x["passed"])
        rate = round(passed / total, 3) if total else 0.0
        earned = sum(1 for x in items if x["validity_label"] == "earned")
        earned_rate = round(earned / total, 3) if total else 0.0
        rates.append(rate)
        earned_rates.append(earned_rate)

        lucky = sum(1 for x in items if x["validity_label"] == "lucky_pass")
        gate_open = sum(1 for x in items if x["validity_label"] == "gate_crash_fail_open")
        gate_closed = sum(1 for x in items if x["validity_label"] == "gate_crash_fail_closed")
        premature = sum(1 for x in items if x["validity_label"] == "premature_stop")
        capped = sum(1 for x in items if x["validity_label"] == "budget_cap")
        refusal = sum(1 for x in items if x["validity_label"] == "refusal")
        ungraded = sum(1 for x in items if x["validity_label"] == "ungraded")
        error = sum(1 for x in items if x["validity_label"] == "error")
        graded = total - ungraded - error
        coverage_h = round(graded / total, 3) if total else 0.0

        rows.append(
            {
                "harness_id": hid,
                "knob": items[0]["knob_varied"],
                "pass_rate": rate,
                "earned_rate": earned_rate,
                "passed": passed,
                "total": total,
                "coverage_h": coverage_h,
                "earned": earned,
                "lucky_pass": lucky,
                "gate_fail_open": gate_open,
                "gate_fail_closed": gate_closed,
                "premature_stop": premature,
                "budget_cap": capped,
                "refusal": refusal,
                "ungraded": ungraded,
                "error": error,
            }
        )

    spread = round(max(rates) - min(rates), 3) if rates else 0.0
    earned_spread = round(max(earned_rates) - min(earned_rates), 3) if earned_rates else 0.0
    return {
        "rows": rows,
        "min_rate": min(rates) if rates else 0.0,
        "max_rate": max(rates) if rates else 0.0,
        "spread": spread,
        "min_earned_rate": min(earned_rates) if earned_rates else 0.0,
        "max_earned_rate": max(earned_rates) if earned_rates else 0.0,
        "earned_spread": earned_spread,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze harness-eval-gap traces.jsonl (v0.2).")
    parser.add_argument("trace_file", help="Path to traces.jsonl")
    args = parser.parse_args()

    traces = read_traces_jsonl(args.trace_file)
    report = summarize_spread(traces)

    print("Harness | Knob                             | RawPass | Earned | Lucky | GOpen | GClos | Prem | Cap | Ref | Ung | Err | CovH")
    print("--------|----------------------------------|---------|--------|-------|-------|-------|------|-----|-----|-----|-----|-----")
    for r in report["rows"]:
        print(
            f"{r['harness_id']:<7} | {r['knob']:<32} | "
            f"{r['pass_rate']*100:>6.1f}% | {r['earned']:>6} | {r['lucky_pass']:>5} | "
            f"{r['gate_fail_open']:>5} | {r['gate_fail_closed']:>5} | {r['premature_stop']:>4} | "
            f"{r['budget_cap']:>3} | {r['refusal']:>3} | {r['ungraded']:>3} | {r['error']:>3} | "
            f"{r['coverage_h']:.2f}"
        )
    print(
        f"\nRaw Conditional Spread:    {report['min_rate']*100:.1f}% -> {report['max_rate']*100:.1f}% "
        f"(Delta = {report['spread']*100:.1f} pp)"
    )
    print(
        f"Earned Conditional Spread: {report['min_earned_rate']*100:.1f}% -> {report['max_earned_rate']*100:.1f}% "
        f"(Delta = {report['earned_spread']*100:.1f} pp)"
    )

    replay = retrospective_turn_replay(traces, turn_caps=(2, 3, 4, 6))
    print("\nRetrospective Turn-Cap Replay (EARNED-only, H0 vs H3):")
    for row in replay:
        if row["harness_id"] in ("H0", "H3"):
            print(f"  {row['harness_id']} @ cap={row['turn_cap']}: {row['pass_rate']*100:.1f}% ({row['passed']}/{row['total']})")

    tok_replay = retrospective_token_replay(traces, token_caps=(400, 600, 1000))
    print("\nRetrospective Token-Cap Replay (EARNED-only, H0 sample):")
    for row in tok_replay:
        if row["harness_id"] == "H0":
            print(f"  {row['harness_id']} @ tokens<={row['token_cap']}: {row['pass_rate']*100:.1f}% ({row['passed']}/{row['total']})")


if __name__ == "__main__":
    main()
