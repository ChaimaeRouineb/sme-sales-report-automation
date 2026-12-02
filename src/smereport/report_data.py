"""Collect everything the three report formats need, from the database, in one object."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .database import integrity_checks, run_kpis

FR_MONTH_NAMES = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
                  "octobre", "novembre", "décembre"]
RULE_LABELS = {
    "duplicate": "Ligne en double",
    "invalid_date": "Date illisible",
    "date_outside_period": "Date hors du mois du fichier",
    "unknown_product": "Code produit inconnu",
    "missing_quantity": "Quantité manquante",
    "invalid_quantity": "Quantité nulle ou négative",
    "price_outlier": "Prix unitaire aberrant",
    "missing_price_imputed": "Prix manquant, remplacé par le prix catalogue",
    "missing_city_inferred": "Ville manquante, déduite du fichier",
    "city_standardised": "Nom de ville harmonisé",
}
COMPANY = "Atlas Distribution (entreprise fictive)"


FR_MONTH_SHORT = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def month_short(month: str) -> str:
    return FR_MONTH_SHORT[int(month[5:7]) - 1]


def month_label(month: str) -> str:
    year, mon = month.split("-")
    return f"{FR_MONTH_NAMES[int(mon) - 1]} {year}"


def mad(value: float) -> str:
    """French formatting: 1 234 567 MAD."""
    return f"{value:,.0f}".replace(",", "\xa0") + " MAD"


def num(value: int) -> str:
    return f"{value:,}".replace(",", "\xa0")


def pct(value: float | None, signed: bool = False) -> str:
    if value is None or pd.isna(value):
        return "–"
    text = f"{value * 100:+.1f} %" if signed else f"{value * 100:.1f} %"
    return text.replace(".", ",")


@dataclass
class ReportData:
    month: str
    previous_month: str | None
    company: str
    monthly: pd.DataFrame
    branches: pd.DataFrame
    categories: pd.DataFrame
    top_products: pd.DataFrame
    top_customers: pd.DataFrame
    payments: pd.DataFrame
    dq_rules: pd.DataFrame
    dq_files: pd.DataFrame
    headline: dict
    quality: dict
    integrity: dict

    @property
    def label(self) -> str:
        return month_label(self.month)


def collect(db_path: Path, month: str | None, rows_read: int, files_read: int) -> ReportData:
    kpis = run_kpis(db_path, month or "0000-01")
    monthly = kpis["monthly_summary"]
    if monthly.empty:
        raise ValueError("The database contains no sales")
    month = month or monthly["month"].iloc[-1]
    if month not in set(monthly["month"]):
        raise ValueError(f"No sales for {month}; available months: {', '.join(monthly['month'])}")
    kpis = run_kpis(db_path, month)
    monthly = kpis["monthly_summary"]
    index = list(monthly["month"]).index(month)
    current = monthly.iloc[index]
    previous = monthly.iloc[index - 1] if index > 0 else None
    branches = kpis["branch_report_month"]
    target_total = branches["target"].sum(skipna=True)
    ytd = monthly[(monthly["month"] <= month) & (monthly["month"].str[:4] == month[:4])]
    headline = {
        "revenue": float(current["revenue"]),
        "revenue_growth": float(current["revenue"]) / float(previous["revenue"]) - 1 if previous is not None else None,
        "invoices": int(current["invoices"]),
        "avg_invoice_value": float(current["avg_invoice_value"]),
        "active_customers": int(current["active_customers"]),
        "target": float(target_total) if target_total else None,
        "attainment": float(current["revenue"]) / target_total if target_total else None,
        "branches_on_target": int((branches["attainment"] >= 1).sum()),
        "branches": len(branches),
        "ytd_revenue": float(ytd["revenue"].sum()),
    }
    rules = kpis["data_quality_by_rule"]
    rejected = int(rules.loc[rules["action"] == "rejected", "rows"].sum())
    fixed = int(rules.loc[rules["action"] == "fixed", "rows"].sum())
    standardised = int(rules.loc[rules["action"] == "standardised", "rows"].sum())
    quality = {
        "files_read": files_read,
        "rows_read": rows_read,
        "rows_loaded": rows_read - rejected,
        "rows_rejected": rejected,
        "rows_fixed": fixed,
        "values_standardised": standardised,
        "kept_share": (rows_read - rejected) / rows_read if rows_read else 0,
    }
    return ReportData(
        month=month,
        previous_month=previous["month"] if previous is not None else None,
        company=COMPANY,
        monthly=monthly,
        branches=branches,
        categories=kpis["category_month"],
        top_products=kpis["top_products_month"],
        top_customers=kpis["top_customers_month"],
        payments=kpis["payment_mix_month"],
        dq_rules=rules.assign(label=rules["rule"].map(RULE_LABELS).fillna(rules["rule"])),
        dq_files=kpis["data_quality_by_file"],
        headline=headline,
        quality=quality,
        integrity=integrity_checks(db_path),
    )
