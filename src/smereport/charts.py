"""Static charts (PNG) for the PDF and Excel reports.

Single-series charts in one blue, the report month emphasised with the full-strength step and the
other months in a light step of the same hue; targets drawn as dark ticks with a legend.
"""

from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

from .report_data import ReportData, month_short  # noqa: E402

BLUE = "#257de0"
BLUE_LIGHT = "#a9cbf2"
INK = "#191919"
INK_2 = "#666666"
GRID = "#e6e6e6"


def _style(ax) -> None:
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(INK_2)
    ax.tick_params(colors=INK_2, labelsize=8, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _thousands(x, _pos) -> str:
    return f"{x / 1000:,.0f} k".replace(",", "\xa0")


def _png(fig) -> bytes:
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=200, bbox_inches="tight")
    plt.close(fig)
    return buffer.getvalue()


def monthly_revenue(data: ReportData) -> bytes:
    fig, ax = plt.subplots(figsize=(6.4, 2.2))
    months = list(data.monthly["month"])
    colors = [BLUE if m == data.month else BLUE_LIGHT for m in months]
    ax.bar(range(len(months)), data.monthly["revenue"], color=colors, width=0.6, edgecolor="white", linewidth=1)
    ax.set_xticks(range(len(months)), [month_short(m) for m in months])
    ax.yaxis.set_major_formatter(FuncFormatter(_thousands))
    _style(ax)
    ax.set_title("Chiffre d'affaires mensuel (MAD)", loc="left", fontsize=10, color=INK)
    return _png(fig)


def branch_vs_target(data: ReportData) -> bytes:
    b = data.branches.sort_values("revenue")
    fig, ax = plt.subplots(figsize=(6.4, 2.3))
    y = range(len(b))
    ax.barh(y, b["revenue"], color=BLUE, height=0.55, label="Réalisé")
    ax.scatter(b["target"], y, marker="|", s=260, color=INK, linewidths=2, label="Objectif", zorder=3)
    ax.set_yticks(list(y), b["city"])
    ax.xaxis.set_major_formatter(FuncFormatter(_thousands))
    _style(ax)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    ax.set_title(f"CA par agence vs objectif, {data.label} (MAD)", loc="left", fontsize=10, color=INK)
    return _png(fig)


def category_revenue(data: ReportData) -> bytes:
    c = data.categories[data.categories["month"] == data.month].sort_values("revenue")
    fig, ax = plt.subplots(figsize=(6.4, 2.4))
    ax.barh(range(len(c)), c["revenue"], color=BLUE, height=0.55)
    ax.set_yticks(range(len(c)), c["category"])
    ax.xaxis.set_major_formatter(FuncFormatter(_thousands))
    _style(ax)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_title(f"CA par catégorie, {data.label} (MAD)", loc="left", fontsize=10, color=INK)
    return _png(fig)


def all_charts(data: ReportData) -> dict[str, bytes]:
    return {"monthly": monthly_revenue(data), "branches": branch_vs_target(data), "categories": category_revenue(data)}
