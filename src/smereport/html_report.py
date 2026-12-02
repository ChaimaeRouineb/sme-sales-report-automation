"""Self-contained HTML dashboard (one file, no external assets, light and dark mode).

Charts are inline SVG built here, each bar carrying a <title> so hovering shows its exact value.
"""

from __future__ import annotations

from datetime import datetime
from html import escape
from importlib import resources
from pathlib import Path

from jinja2 import Template

from .report_data import ReportData, mad, month_label, month_short, num, pct

ACTIONS = {"rejected": "mise de côté", "fixed": "corrigée", "standardised": "harmonisée"}


def _nice_max(value: float, ticks: int = 4) -> float:
    """Smallest 'round' axis maximum (1 to 8 x 10^k per tick) that contains the value."""
    magnitude = 10 ** max(0, len(str(int(value / ticks))) - 1)
    for factor in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if factor * magnitude * ticks >= value:
            return factor * magnitude * ticks
    return 10 * magnitude * ticks


def monthly_svg(data: ReportData, width: int = 520, height: int = 220) -> str:
    pad_l, pad_b, pad_t = 48, 24, 8
    months = list(data.monthly["month"])
    top = _nice_max(float(data.monthly["revenue"].max()))
    plot_w, plot_h = width - pad_l - 8, height - pad_b - pad_t
    slot = plot_w / len(months)
    bar_w = min(48, slot * 0.6)
    parts = [f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" aria-label="Chiffre d\'affaires mensuel">']
    for i in range(5):
        value = top * i / 4
        y = pad_t + plot_h - plot_h * i / 4
        parts.append(f'<line class="grid" x1="{pad_l}" x2="{width - 8}" y1="{y:.1f}" y2="{y:.1f}"/>')
        parts.append(f'<text x="{pad_l - 6}" y="{y + 4:.1f}" text-anchor="end">{value / 1000:.0f} k</text>')
    for i, row in enumerate(data.monthly.itertuples()):
        h = plot_h * row.revenue / top
        x = pad_l + slot * i + (slot - bar_w) / 2
        y = pad_t + plot_h - h
        cls = "bar current" if row.month == data.month else "bar"
        tip = escape(f"{month_label(row.month)} : {mad(row.revenue)} · {row.invoices} factures")
        parts.append(f'<rect class="{cls}" x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{h:.1f}" rx="4">'
                     f"<title>{tip}</title></rect>")
        parts.append(f'<text x="{x + bar_w / 2:.1f}" y="{height - 6}" text-anchor="middle">'
                     f"{escape(month_short(row.month))}</text>")
    parts.append("</svg>")
    return "".join(parts)


def branch_svg(data: ReportData, width: int = 520, row_h: int = 30) -> str:
    branches = data.branches.sort_values("revenue", ascending=False)
    pad_l, pad_t = 84, 6
    height = pad_t + row_h * len(branches) + 22
    top = _nice_max(float(max(branches["revenue"].max(), branches["target"].max())))
    plot_w = width - pad_l - 12
    parts = [f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" aria-label="CA par agence et objectif">']
    for i in range(5):
        x = pad_l + plot_w * i / 4
        parts.append(f'<line class="grid" x1="{x:.1f}" x2="{x:.1f}" y1="{pad_t}" y2="{height - 20}"/>')
        anchor = "end" if i == 4 else "middle"
        parts.append(f'<text x="{x:.1f}" y="{height - 6}" text-anchor="{anchor}">{top * i / 4 / 1000:.0f} k</text>')
    for i, b in enumerate(branches.itertuples()):
        y = pad_t + row_h * i
        w = plot_w * b.revenue / top
        tx = pad_l + plot_w * b.target / top
        tip = escape(f"{b.city} : {mad(b.revenue)} réalisé, objectif {mad(b.target)} ({pct(b.attainment)})")
        parts.append(f'<text x="{pad_l - 8}" y="{y + row_h / 2 + 4:.1f}" text-anchor="end">{escape(b.city)}</text>')
        parts.append(f'<rect class="hbar" x="{pad_l}" y="{y + 7:.1f}" width="{w:.1f}" height="{row_h - 14}" rx="4">'
                     f"<title>{tip}</title></rect>")
        parts.append(f'<line class="target" x1="{tx:.1f}" x2="{tx:.1f}" y1="{y + 3:.1f}" y2="{y + row_h - 3:.1f}">'
                     f"<title>{tip}</title></line>")
    parts.append("</svg>")
    return "".join(parts)


def write_dashboard(data: ReportData, path: Path) -> Path:
    source = resources.files("smereport.templates").joinpath("dashboard.html.j2").read_text(encoding="utf-8")
    html = Template(source, autoescape=True).render(
        d=data, h=data.headline, q=data.quality, mad=mad, pct=pct, num=num, actions=ACTIONS,
        integrity_ok=not any(data.integrity.values()),
        generated=datetime.now().strftime("%d/%m/%Y %H:%M"),
        monthly_svg=monthly_svg(data), branch_svg=branch_svg(data),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path
