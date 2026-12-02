"""Formatted Excel workbook: summary, detail tabs and the data-quality log."""

from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .report_data import ReportData, mad, num, pct

HEADER_FILL = PatternFill("solid", fgColor="1F3B5C")
HEADER_FONT = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=16, color="1F3B5C")
SUBTLE = Font(color="666666", italic=True, size=9)
THIN = Border(bottom=Side(style="thin", color="DDDDDD"))
MAD_FMT = '#,##0" MAD"'
PCT_FMT = "0.0%"


def _table(ws, top: int, left: int, frame: pd.DataFrame, headers: list[str], formats: dict[str, str]) -> int:
    for j, header in enumerate(headers):
        cell = ws.cell(row=top, column=left + j, value=header)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for i, record in enumerate(frame.itertuples(index=False), start=1):
        for j, (column, value) in enumerate(zip(frame.columns, record, strict=True)):
            cell = ws.cell(row=top + i, column=left + j, value=None if pd.isna(value) else value)
            cell.border = THIN
            if column in formats:
                cell.number_format = formats[column]
    return top + len(frame) + 1


def _autowidth(ws, minimum: int = 10, maximum: int = 48) -> None:
    for column in ws.columns:
        width = max((len(str(c.value)) for c in column if c.value is not None), default=minimum)
        ws.column_dimensions[get_column_letter(column[0].column)].width = max(minimum, min(maximum, width + 2))


def _sheet_from_frame(wb, title: str, frame: pd.DataFrame, headers: list[str], formats: dict[str, str]) -> None:
    ws = wb.create_sheet(title)
    _table(ws, 1, 1, frame, headers, formats)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    _autowidth(ws)


def write_excel(data: ReportData, charts: dict[str, bytes], rejected: pd.DataFrame, path: Path) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Synthèse"
    ws.sheet_view.showGridLines = False
    ws["A1"] = f"Rapport des ventes – {data.label}"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = f"{data.company}. Données synthétiques de démonstration."
    ws["A2"].font = SUBTLE

    h, q = data.headline, data.quality
    cards = [
        ("Chiffre d'affaires", mad(h["revenue"])),
        ("Évolution vs mois précédent", pct(h["revenue_growth"], signed=True)),
        ("Objectif atteint", pct(h["attainment"])),
        ("Agences à l'objectif", f"{h['branches_on_target']} / {h['branches']}"),
        ("Factures", num(h["invoices"])),
        ("Panier moyen", mad(h["avg_invoice_value"])),
        ("Clients actifs", str(h["active_customers"])),
        ("CA cumulé de l'année", mad(h["ytd_revenue"])),
    ]
    for i, (label, value) in enumerate(cards):
        row, col = 4 + (i // 4) * 3, 1 + (i % 4) * 2
        ws.cell(row=row, column=col, value=label).font = Font(color="666666", size=9)
        ws.cell(row=row + 1, column=col, value=value).font = Font(bold=True, size=13)

    ws.cell(row=11, column=1, value="Agences").font = Font(bold=True, size=12)
    branches = data.branches[["city", "revenue", "target", "attainment", "growth_vs_previous", "invoices"]]
    end = _table(ws, 12, 1, branches, ["Agence", "CA", "Objectif", "Atteinte", "Évol. vs M-1", "Factures"],
                 {"revenue": MAD_FMT, "target": MAD_FMT, "attainment": PCT_FMT, "growth_vs_previous": PCT_FMT})

    ws.cell(row=end + 1, column=1, value="Qualité des données").font = Font(bold=True, size=12)
    ws.merge_cells(start_row=end + 2, start_column=1, end_row=end + 2, end_column=8)
    ws.row_dimensions[end + 2].height = 32
    ws.cell(row=end + 2, column=1).alignment = Alignment(wrap_text=True, vertical="top")
    ws.cell(row=end + 2, column=1,
            value=(f"{num(q['rows_read'])} lignes lues dans {q['files_read']} fichiers ; {num(q['rows_loaded'])} "
                   f"chargées ({pct(q['kept_share'])}), {num(q['rows_rejected'])} mises de côté, "
                   f"{num(q['rows_fixed'])} corrigées. Détail dans l'onglet « Qualité des données »."))
    for column, width in zip("ABCDEFGH", (22, 18, 18, 12, 14, 12, 16, 18), strict=True):
        ws.column_dimensions[column].width = width

    chart_row = end + 5
    for name in ("monthly", "branches", "categories"):
        image = XLImage(io.BytesIO(charts[name]))
        image.width, image.height = 640, int(640 * image.height / image.width)
        ws.add_image(image, f"A{chart_row}")
        chart_row += int(image.height / 20) + 2

    _sheet_from_frame(wb, "Mensuel", data.monthly,
                      ["Mois", "CA", "Factures", "Unités", "Panier moyen", "Clients actifs"],
                      {"revenue": MAD_FMT, "avg_invoice_value": MAD_FMT})
    _sheet_from_frame(wb, "Produits", data.top_products,
                      ["Code", "Produit", "Catégorie", "Unités", "CA"], {"revenue": MAD_FMT})
    _sheet_from_frame(wb, "Clients", data.top_customers, ["Client", "Ville", "Factures", "CA"], {"revenue": MAD_FMT})
    _sheet_from_frame(wb, "Paiements", data.payments, ["Mode", "Factures", "CA", "Part"],
                      {"revenue": MAD_FMT, "share": PCT_FMT})
    _sheet_from_frame(wb, "Qualité des données", data.dq_rules[["label", "action", "rows", "rule"]],
                      ["Contrôle", "Action", "Lignes", "Code règle"], {})
    if not rejected.empty:
        cols = ["source_file", "source_row", "reasons", "date", "invoice", "city", "product_code", "quantity",
                "unit_price"]
        frame = rejected[cols].astype(object).where(pd.notna(rejected[cols]), None)
        _sheet_from_frame(wb, "Lignes à corriger", frame,
                          ["Fichier", "Ligne", "Motif(s)", "Date", "Facture", "Ville", "Produit", "Qté", "Prix"], {})
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path
