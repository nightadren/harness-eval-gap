"""Pure-stdlib SVG generator for v0.2 conditional-spread & full validity-floor charts."""

from __future__ import annotations

import argparse
from html import escape
from pathlib import Path

from analysis.analyze_spread import summarize_spread
from harness_eval_gap.trace_audit import read_traces_jsonl


def render_spread_svg(trace_file: str | Path, out_svg: str | Path, title: str | None = None) -> Path:
    traces = read_traces_jsonl(trace_file)
    report = summarize_spread(traces)
    rows = report["rows"]
    if not rows:
        raise ValueError(f"No traces found in {trace_file}")

    width, height = 880, 145 + len(rows) * 38 + 44
    margin_l, margin_r, margin_t, margin_b = 250, 75, 76, 72
    chart_w = width - margin_l - margin_r
    chart_h = height - margin_t - margin_b
    bar_gap = 12
    bar_h = max(18, (chart_h - bar_gap * (len(rows) - 1)) / len(rows))

    chart_title = title or "harness-eval-gap v0.2: One-Knob Spread & Validity Floor"
    subtitle = (
        f"Raw: {report['min_rate']*100:.1f}%–{report['max_rate']*100:.1f}% ({report['spread']*100:.1f} pp) | "
        f"Earned-only: {report['min_earned_rate']*100:.1f}%–{report['max_earned_rate']*100:.1f}% ({report['earned_spread']*100:.1f} pp)"
    )

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="Segoe UI, Arial, sans-serif">',
        '  <rect width="100%" height="100%" fill="#0f172a"/>',
        f'  <text x="28" y="34" fill="#f8fafc" font-size="18" font-weight="600">{escape(chart_title)}</text>',
        f'  <text x="28" y="55" fill="#94a3b8" font-size="12">{escape(subtitle)}</text>',
    ]

    for pct in (0, 20, 40, 60, 80, 100):
        x = margin_l + chart_w * (pct / 100.0)
        lines.append(
            f'  <line x1="{x:.1f}" y1="{margin_t - 6}" x2="{x:.1f}" y2="{margin_t + chart_h}" stroke="#334155" stroke-width="1"/>'
        )
        lines.append(
            f'  <text x="{x:.1f}" y="{margin_t + chart_h + 18}" fill="#94a3b8" font-size="11" text-anchor="middle">{pct}%</text>'
        )

    palette = [
        ("earned", "Earned", "#22c55e"),
        ("lucky_pass", "Lucky pass", "#a855f7"),
        ("gate_fail_open", "Gate fail-open", "#f59e0b"),
        ("gate_fail_closed", "Gate fail-closed", "#fb923c"),
        ("premature_stop", "Premature stop", "#38bdf8"),
        ("budget_cap", "Budget cap", "#ef4444"),
        ("refusal", "Refusal", "#f472b6"),
        ("ungraded", "Ungraded/n/a", "#64748b"),
        ("error", "Error", "#991b1b"),
    ]

    for idx, r in enumerate(rows):
        y = margin_t + idx * (bar_h + bar_gap)
        total = max(1, int(r["total"]))
        label = f"{r['harness_id']} ({r['knob']})"
        lines.append(
            f'  <text x="{margin_l - 12}" y="{y + bar_h/2 + 4:.1f}" fill="#e2e8f0" font-size="11.5" text-anchor="end">{escape(label)}</text>'
        )

        x_cur = float(margin_l)
        for key, _, color in palette:
            count = int(r.get(key, 0))
            if count <= 0:
                continue
            seg_w = chart_w * (count / total)
            lines.append(
                f'  <rect x="{x_cur:.1f}" y="{y:.1f}" width="{seg_w:.1f}" height="{bar_h:.1f}" '
                f'fill="{color}" rx="2"/>'
            )
            x_cur += seg_w

        lines.append(
            f'  <text x="{margin_l + chart_w + 8}" y="{y + bar_h/2 + 4:.1f}" fill="#f8fafc" font-size="11" font-weight="600">'
            f'{r["pass_rate"]*100:.0f}% ({r["earned_rate"]*100:.0f}%)</text>'
        )

    # Two-row compact legend covering all 9 validity buckets
    col_w = 135
    for i, (_, text, color) in enumerate(palette):
        row_i = i // 5
        col_i = i % 5
        lx = 160 + col_i * col_w
        ly = height - 38 + row_i * 19
        lines.append(f'  <rect x="{lx}" y="{ly - 10}" width="10" height="10" fill="{color}" rx="2"/>')
        lines.append(f'  <text x="{lx + 15}" y="{ly - 1}" fill="#cbd5e1" font-size="10.5">{escape(text)}</text>')

    lines.append("</svg>")

    out = Path(out_svg)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Render v0.2 conditional-spread SVG chart from traces.jsonl.")
    parser.add_argument("trace_file", help="Path to traces.jsonl")
    parser.add_argument("--out", required=True, help="Output SVG path")
    parser.add_argument("--title", default=None, help="Optional chart title")
    args = parser.parse_args()
    out = render_spread_svg(args.trace_file, args.out, title=args.title)
    print(f"Wrote SVG chart to: {out}")


if __name__ == "__main__":
    main()
