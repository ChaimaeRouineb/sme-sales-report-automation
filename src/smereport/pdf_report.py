"""Two-page PDF report for managers (ReportLab)."""

from __future__ import annotations

import io
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .report_data import ReportData, mad, pct

NAVY = colors.HexColor("#1F3B5C")
GREY = colors.HexColor("#666666")


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=base["Title"], fontSize=18, textColor=NAVY, alignment=0, spaceAfter=2),
        "sub": ParagraphStyle("s", parent=base["Normal"], fontSize=8.5, textColor=GREY, spaceAfter=10),
        "h2": ParagraphStyle("h", parent=base["Heading2"], fontSize=12, textColor=NAVY, spaceBefore=8, spaceAfter=4),
        "body": ParagraphStyle("b", parent=base["Normal"], fontSize=9, leading=12),
        "small": ParagraphStyle("sm", parent=base["Normal"], fontSize=7.5, textColor=GREY, leading=10),
    }


def _grid(rows: list[list], widths: list[float], numeric_from: int = 1) -> Table:
    table = Table(rows, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("ALIGN", (numeric_from, 1), (-1, -1), "RIGHT"),
        ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor("#DDDDDD")),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
    ]))
    return table


def _chart(png: bytes, width: float) -> Image:
    image = Image(io.BytesIO(png))
    image.drawHeight = width * image.imageHeight / image.imageWidth
    image.drawWidth = width
    return image


def write_pdf(data: ReportData, charts: dict[str, bytes], path: Path) -> Path:
    s = _styles()
    h, q = data.headline, data.quality
    width = A4[0] - 30 * mm
    story = [
        Paragraph(f"Rapport des ventes – {data.label}", s["title"]),
        Paragraph(f"{data.company} · données entièrement fictives, générées pour la démonstration · "
                  "rapport généré automatiquement", s["sub"]),
    ]
    cards = [
        ["Chiffre d'affaires", "Évol. vs mois préc.", "Objectif atteint", "Panier moyen"],
        [mad(h["revenue"]), pct(h["revenue_growth"], signed=True), pct(h["attainment"]), mad(h["avg_invoice_value"])],
        ["Factures", "Clients actifs", "Agences à l'objectif", "CA cumulé de l'année"],
        [f"{h['invoices']}", f"{h['active_customers']}", f"{h['branches_on_target']} / {h['branches']}",
         mad(h["ytd_revenue"])],
    ]
    card_table = Table(cards, colWidths=[width / 4] * 4)
    card_table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, 0), 8), ("FONTSIZE", (0, 2), (-1, 2), 8),
        ("TEXTCOLOR", (0, 0), (-1, 0), GREY), ("TEXTCOLOR", (0, 2), (-1, 2), GREY),
        ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"), ("FONTNAME", (0, 3), (-1, 3), "Helvetica-Bold"),
        ("FONTSIZE", (0, 1), (-1, 1), 13), ("FONTSIZE", (0, 3), (-1, 3), 13),
        ("BOTTOMPADDING", (0, 1), (-1, 1), 10),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#DDDDDD")),
    ]))
    story += [card_table, Spacer(1, 6), _chart(charts["monthly"], width), _chart(charts["branches"], width)]

    rows = [["Agence", "CA", "Objectif", "Atteinte", "Objectif atteint", "Évol. vs M-1"]]
    for b in data.branches.itertuples():
        rows.append([b.city, mad(b.revenue), mad(b.target) if b.target == b.target else "–", pct(b.attainment),
                     "oui" if b.attainment >= 1 else "non", pct(b.growth_vs_previous, signed=True)])
    story += [Paragraph("Agences", s["h2"]), _grid(rows, [width * x for x in (0.18, 0.19, 0.19, 0.13, 0.16, 0.15)])]

    story += [PageBreak(), _chart(charts["categories"], width), Paragraph("Top 10 produits", s["h2"])]
    rows = [["Produit", "Catégorie", "Unités", "CA"]]
    rows += [[p.product_name, p.category, str(p.units), mad(p.revenue)] for p in data.top_products.itertuples()]
    story.append(_grid(rows, [width * x for x in (0.42, 0.22, 0.14, 0.22)], numeric_from=2))

    story.append(Paragraph("Qualité des données", s["h2"]))
    story.append(Paragraph(
        f"{q['rows_read']} lignes lues dans {q['files_read']} fichiers d'agences : {q['rows_loaded']} chargées "
        f"({pct(q['kept_share'])}), <b>{q['rows_rejected']} mises de côté</b> pour correction, "
        f"{q['rows_fixed']} corrigées automatiquement, {q['values_standardised']} noms de ville harmonisés. "
        "La liste des lignes à corriger est dans le classeur Excel.", s["body"]))
    story.append(Spacer(1, 4))
    rows = [["Contrôle", "Action", "Lignes"]]
    action_fr = {"rejected": "mise de côté", "fixed": "corrigée", "standardised": "harmonisée"}
    rows += [[r.label, action_fr.get(r.action, r.action), str(r.rows)] for r in data.dq_rules.itertuples()]
    story.append(_grid(rows, [width * 0.6, width * 0.22, width * 0.18], numeric_from=2))

    path.parent.mkdir(parents=True, exist_ok=True)
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm,
                      bottomMargin=14 * mm, title=f"Rapport des ventes {data.month}").build(story)
    return path
