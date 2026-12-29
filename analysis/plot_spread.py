"""Pure-stdlib SVG generator for H0–H5 conditional-spread & validity charts."""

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

    width, height = 780, 390
    margin_l, margin_r, margin_t, margin_b = 195, 45, 78, 58
    chart_w = width - margin_l - margin_r
    chart_h = height - margin_t - margin_b
    bar_gap = 12
    bar_h = max(18, (chart_h - bar_gap * (len(rows) - 1)) / len(rows))

    chart_title = title or "harness-eval-gap: H0–H5 Conditional Spread (Mock v0.1 Smoke)"
    subtitle = (
        f"Range: {report['min_rate']*100:.1f}% to {report['max_rate']*100:.1f}% "
        f"(Delta = {report['spread']*100:.1f} pp) | Stacked by Validity Floor"
    )

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="Segoe UI, Arial, sans-serif">',
        '  <rect width="100%" height="100%" fill="#0f172a"/>',
        f'  <text x="28" y="34" fill="#f8fafc" font-size="18" font-weight="600">{escape(chart_title)}</text>',
        f'  <text x="28" y="56" fill="#94a3b8" font-size="12">{escape(subtitle)}</text>',
    ]

    # Grid lines (0% .. 100%)
    for pct in (0, 20, 40, 60, 80, 100):
        x = margin_l + chart_w * (pct / 100.0)
        lines.append(f'  <line x1="{x:.1f}" y1="{margin_t - 6}" x2="{x:.1f}" y2="{margin_t + chart_h}" stroke="#334155" stroke-width="1"/>')
        lines.append(f'  <text x="{x:.1f}" y="{margin_t + chart_h + 18}" fill="#94a3b8" font-size="11" text-anchor="middle">{pct}%</text>')

    # Colors (Okabe-Ito inspired)
    c_earned = "#22c55e"      # green
    c_gate = "#f59e0b"        # amber (gate crash fail-open)
    c_prem = "#38bdf8"        # blue (premature stop)
    c_cap = "#ef4444"         # red (budget cap)

    for idx, r in enumerate(rows):
        y = margin_t + idx * (bar_h + bar_gap)
        total = max(1, int(r["total"]))
        label = f"{r['harness_id']} ({r['knob']})"
        lines.append(f'  <text x="{margin_l - 12}" y="{y + bar_h/2 + 4:.1f}" fill="#e2e8f0" font-size="12" text-anchor="end">{escape(label)}</text>')

        x_cur = float(margin_l)
        segments = [
            (r["earned"], c_earned),
            (r["gate_fail_open"], c_gate),
            (r["premature_stop"], c_prem),
            (r["budget_cap"], c_cap),
        ]
        for count, color in segments:
            if count <= 0:
                continue
            seg_w = chart_w * (count / total)
            lines.append(
                f'  <rect x="{x_cur:.1f}" y="{y:.1f}" width="{seg_w:.1f}" height="{bar_h:.1f}" '
                f'fill="{color}" rx="2"/>'
            )
            x_cur += seg_w

        # Pass rate annotation
        lines.append(
            f'  <text x="{margin_l + chart_w + 8}" y="{y + bar_h/2 + 4:.1f}" fill="#f8fafc" font-size="11" font-weight="600">'
            f'{r["pass_rate"]*100:.0f}%</text>'
        )

    # Legend
    ly = height - 20
    legend = [
        ("Earned solve", c_earned),
        ("Gate crash (fail-open)", c_gate),
        ("Premature stop", c_prem),
        ("Budget cap", c_cap),
    ]
    lx = margin_l
    for text, color in legend:
        lines.append(f'  <rect x="{lx}" y="{ly - 10}" width="11" height="11" fill="{color}" rx="2"/>')
        lines.append(f'  <text x="{lx + 16}" y="{ly}" fill="#cbd5e1" font-size="11">{escape(text)}</text>')
        lx += 145 if len(text) > 15 else 110

    lines.append("</svg>")

    out = Path(out_svg)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Render conditional-spread SVG chart from traces.jsonl.")
    parser.add_argument("trace_file", help="Path to traces.jsonl")
    parser.add_argument("--out", required=True, help="Output SVG path")
    parser.add_argument("--title", default=None, help="Optional chart title")
    args = parser.parse_args()
    out = render_spread_svg(args.trace_file, args.out, title=args.title)
    print(f"Wrote SVG chart to: {out}")


if __name__ == "__main__":
    main()
