"""Print conditional-spread summary & zero-cost retrospective turn-cap replay."""

from __future__ import annotations

import argparse
from typing import Any

from harness_eval_gap.trace_audit import read_traces_jsonl, retrospective_turn_replay


def summarize_spread(traces: list[dict[str, Any]]) -> dict[str, Any]:
    by_h: dict[str, list[dict[str, Any]]] = {}
    for tr in traces:
        by_h.setdefault(tr["harness_id"], []).append(tr)

    rows = []
    rates = []
    for hid in sorted(by_h):
        items = by_h[hid]
        passed = sum(1 for x in items if x["passed"])
        total = len(items)
        rate = round(passed / total, 3) if total else 0.0
        rates.append(rate)
        earned = sum(1 for x in items if x["validity_label"] == "earned")
        gate_open = sum(1 for x in items if x["validity_label"] == "gate_crash_fail_open")
        premature = sum(1 for x in items if x["validity_label"] == "premature_stop")
        capped = sum(1 for x in items if x["validity_label"] == "budget_cap")
        rows.append(
            {
                "harness_id": hid,
                "knob": items[0]["knob_varied"],
                "pass_rate": rate,
                "passed": passed,
                "total": total,
                "earned": earned,
                "gate_fail_open": gate_open,
                "premature_stop": premature,
                "budget_cap": capped,
            }
        )

    spread = round(max(rates) - min(rates), 3) if rates else 0.0
    return {"rows": rows, "min_rate": min(rates) if rates else 0.0, "max_rate": max(rates) if rates else 0.0, "spread": spread}


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze harness-eval-gap ATIF JSONL traces.")
    parser.add_argument("trace_file", help="Path to traces.jsonl")
    args = parser.parse_args()

    traces = read_traces_jsonl(args.trace_file)
    report = summarize_spread(traces)

    print("Harness | Knob              | Pass Rate | Earned | GateOpen | PremStop | BudgetCap")
    print("--------|-------------------|-----------|--------|----------|----------|----------")
    for r in report["rows"]:
        print(
            f"{r['harness_id']:<7} | {r['knob']:<17} | "
            f"{r['pass_rate']*100:>8.1f}% | {r['earned']:>6} | "
            f"{r['gate_fail_open']:>8} | {r['premature_stop']:>8} | {r['budget_cap']:>9}"
        )
    print(
        f"\nConditional Spread: {report['min_rate']*100:.1f}% -> {report['max_rate']*100:.1f}% "
        f"(Delta = {report['spread']*100:.1f} pp)"
    )

    replay = retrospective_turn_replay(traces, turn_caps=(2, 3, 4, 6))
    print("\nRetrospective Turn-Cap Replay (H0 vs H3 sample):")
    for row in replay:
        if row["harness_id"] in ("H0", "H3"):
            print(f"  {row['harness_id']} @ cap={row['turn_cap']}: {row['pass_rate']*100:.1f}% ({row['passed']}/{row['total']})")


if __name__ == "__main__":
    main()
