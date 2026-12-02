"""Generate the synthetic raw files of a fictional Moroccan distributor, "Atlas Distribution".

Everything is invented: company, customers, products, prices and sales. The goal is to imitate
what an SME's branches really send each month: one file per branch, in different formats
(Excel, CSV with ';' and decimal commas, CSV with ','), different column names, and the usual
mistakes. Known problems are injected on purpose and listed in ``data/ground_truth/`` so the
tests can check that the pipeline catches them. The pipeline never reads that folder.

    python scripts/generate_data.py --seed 42
"""

from __future__ import annotations

import argparse
import csv
import random
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]

PRODUCTS = [
    # code, name, category, unit price MAD
    ("TH-001", "Thé vert gunpowder 500 g", "Thé & infusions", 42.0),
    ("TH-002", "Thé vert Chaara 1 kg", "Thé & infusions", 78.0),
    ("TH-003", "Verveine séchée 200 g", "Thé & infusions", 25.0),
    ("CF-001", "Café moulu 250 g", "Café", 36.5),
    ("CF-002", "Café en grains 1 kg", "Café", 129.0),
    ("EP-001", "Cumin moulu 250 g", "Épices", 28.0),
    ("EP-002", "Ras el hanout 250 g", "Épices", 45.0),
    ("EP-003", "Safran 1 g", "Épices", 39.0),
    ("EP-004", "Paprika doux 250 g", "Épices", 22.5),
    ("HU-001", "Huile d'olive vierge extra 1 L", "Huiles", 89.0),
    ("HU-002", "Huile d'argan alimentaire 250 ml", "Huiles", 145.0),
    ("CO-001", "Couscous moyen 1 kg", "Épicerie", 18.5),
    ("CO-002", "Couscous complet 1 kg", "Épicerie", 24.0),
    ("SU-001", "Sucre en pain 2 kg", "Épicerie", 21.0),
    ("DT-001", "Dattes Mejhoul 1 kg", "Fruits secs", 115.0),
    ("AM-001", "Amandes décortiquées 500 g", "Fruits secs", 68.0),
]

# branch: (canonical city, file style, spelling variants that appear in that branch's files)
BRANCHES = {
    "casablanca": ("Casablanca", "xlsx", ["Casablanca", "CASABLANCA", "Casa", "casablanca "]),
    "rabat": ("Rabat", "csv_en", ["Rabat", "RABAT", "rabat"]),
    "fes": ("Fès", "csv_fr", ["Fès", "Fes", "FES", "Fez", "fès"]),
    "marrakech": ("Marrakech", "csv_fr", ["Marrakech", "Marrakesh", "MARRAKECH", "Marakech"]),
    "tanger": ("Tanger", "xlsx", ["Tanger", "Tangier", "TANGER", "Tanja"]),
    "agadir": ("Agadir", "csv_en", ["Agadir", "AGADIR", "agadir"]),
}
BRANCH_WEIGHT = {"casablanca": 3.0, "rabat": 1.8, "fes": 1.4, "marrakech": 1.3, "tanger": 1.0, "agadir": 0.8}
PAYMENTS = ["Espèces", "Virement", "Chèque", "Carte bancaire"]
MONTHS = [(2025, m) for m in range(1, 7)]
FR_MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]

HEADERS = {
    "xlsx": ["Date", "N° facture", "Client", "Ville", "Code produit", "Qté", "Prix unitaire (MAD)", "Mode de paiement"],
    "csv_fr": ["date_vente", "facture", "client", "ville", "code_article", "quantite", "prix_unitaire", "paiement"],
    "csv_en": ["date", "invoice_no", "customer", "city", "product_code", "qty", "unit_price_mad", "payment_method"],
}


@dataclass
class Line:
    day: date
    invoice: str
    customer: str
    city: str
    product: str
    qty: int
    price: float
    payment: str


def _customers(rng: random.Random, branch: str, n: int = 25) -> list[str]:
    kinds = ["Épicerie", "Supérette", "Café", "Restaurant", "Hôtel", "Mini-market", "Riad"]
    names = ["Al Amal", "Nour", "Atlas", "Yasmine", "Al Baraka", "Assalam", "Zitoune", "Saada", "Al Wifaq",
             "Bab Al Bahr", "Les Oliviers", "Al Andalous", "Majorelle", "Oasis", "Al Fath"]
    return sorted({f"{rng.choice(kinds)} {rng.choice(names)} {branch[:3].upper()}-{i:02d}" for i in range(n)})


def _seasonality(month: int) -> float:
    return {1: 0.9, 2: 0.95, 3: 1.25, 4: 1.05, 5: 1.0, 6: 1.1}[month]  # Ramadan peak in March 2025


def make_clean_lines(rng: random.Random, branch: str, year: int, month: int) -> list[Line]:
    city = BRANCHES[branch][0]
    customers = _customers(random.Random(f"{branch}-customers"), branch)
    n_invoices = int(40 * BRANCH_WEIGHT[branch] * _seasonality(month) * rng.uniform(0.9, 1.1))
    first = date(year, month, 1)
    days = (date(year + month // 12, month % 12 + 1, 1) - first).days
    lines: list[Line] = []
    for k in range(n_invoices):
        day = first + timedelta(days=rng.randrange(days))
        invoice = f"{branch[:3].upper()}-{year % 100:02d}{month:02d}-{k + 1:04d}"
        customer, payment = rng.choice(customers), rng.choice(PAYMENTS)
        for code, _, _, price in rng.sample(PRODUCTS, rng.randint(1, 4)):
            qty = rng.choice([1, 2, 3, 4, 5, 6, 10, 12, 20, 24])
            lines.append(Line(day, invoice, customer, city, code, qty, price, payment))
    return sorted(lines, key=lambda x: (x.day, x.invoice))


def fmt_date(d: date, style: str, rng: random.Random):
    if style == "xlsx":  # real Excel dates, sometimes typed as text
        return d if rng.random() > 0.15 else d.strftime("%d/%m/%Y")
    if style == "csv_fr":
        roll = rng.random()
        if roll < 0.7:
            return d.strftime("%d/%m/%Y")
        if roll < 0.85:
            return d.strftime("%d-%m-%y")
        return f"{d.day} {FR_MONTHS[d.month - 1]} {d.year}"
    return d.isoformat() if rng.random() > 0.1 else d.strftime("%Y/%m/%d")


def fmt_price(p: float, style: str, rng: random.Random):
    if style == "csv_fr":
        text = f"{p:,.2f}".replace(",", " ").replace(".", ",")
        return text + (" MAD" if rng.random() < 0.3 else "")
    if style == "csv_en":
        return f"{p:.2f}" if rng.random() > 0.2 else f"MAD {p:.2f}"
    return p


def inject(rng: random.Random, rows: list[list], style: str, branch: str, truth: list[dict],
           file_name: str) -> list[list]:
    """Inject known problems. Row numbers in the ground truth are 1-based data rows (header excluded)."""
    out: list[list] = []
    issues: list[tuple[int, str]] = []
    for row in rows:
        row = list(row)
        issue = None
        r = rng.random()
        if r < 0.012:
            row[0] = rng.choice(["31/02/2025", "N/A", "", "2025-13-05"])
            issue = "invalid_date"
        elif r < 0.020:
            row[5] = rng.choice(["", None])
            issue = "missing_quantity"
        elif r < 0.028:
            row[5] = rng.choice([0, -2, -5])
            issue = "invalid_quantity"
        elif r < 0.034:
            row[4] = rng.choice(["XX-999", "TH-0O1", "CF001-B"])
            issue = "unknown_product"
        elif r < 0.040:
            row[6] = "" if style != "xlsx" else None
            issue = "missing_price_imputed"
        elif r < 0.046:
            price = float(str(row[6]).replace("MAD", "").replace(" ", "").replace(",", ".")) if row[6] else 0
            row[6] = fmt_price(price * 100, style, rng)  # decimal point typed in the wrong place
            issue = "price_outlier"
        elif r < 0.050:
            future = date(2026, rng.randint(1, 12), rng.randint(1, 28))
            row[0] = fmt_date(future, style, rng)
            issue = "date_outside_period"
        elif r < 0.055:
            row[3] = rng.choice(["", "?"])
            issue = "missing_city_inferred"
        out.append(row)
        issues.append((len(out), issue))
        if rng.random() < 0.03 and issue is None:  # exact duplicate line (copy-paste)
            out.append(list(row))
            issues.append((len(out), "duplicate"))
    for row_number, issue in issues:
        if issue:
            truth.append({"file": file_name, "row": row_number, "issue": issue})
    return out


def write_file(path: Path, style: str, rows: list[list]) -> None:
    headers = HEADERS[style]
    if style == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = "Ventes"
        ws.append(headers)
        for row in rows:
            ws.append(row)
        for cell in ws["A"][1:]:
            if isinstance(cell.value, date):
                cell.number_format = "DD/MM/YYYY"
        wb.save(path)
    else:
        delimiter = ";" if style == "csv_fr" else ","
        encoding = "cp1252" if style == "csv_fr" else "utf-8"  # Windows exports
        with path.open("w", newline="", encoding=encoding) as handle:
            writer = csv.writer(handle, delimiter=delimiter)
            writer.writerow(headers)
            writer.writerows(["" if v is None else v for v in row] for row in rows)


def write_reference(out: Path, rng: random.Random) -> None:
    with (out / "products.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["product_code", "product_name", "category", "list_price_mad"])
        writer.writerows(PRODUCTS)
    wb = Workbook()
    ws = wb.active
    ws.title = "Objectifs"
    ws.append(["Mois", "Agence", "Objectif CA (MAD)"])
    for year, month in MONTHS:
        for branch, (city, _, _) in BRANCHES.items():
            expected = 40 * BRANCH_WEIGHT[branch] * _seasonality(month) * 1270  # about 1,270 MAD per invoice
            target = round(expected * rng.uniform(0.92, 1.12) / 1000) * 1000
            ws.append([f"{year}-{month:02d}", city, target])
    wb.save(out / "targets.xlsx")


def generate(seed: int = 42, raw_dir: Path = ROOT / "data" / "raw",
             truth_dir: Path = ROOT / "data" / "ground_truth") -> int:
    rng = random.Random(seed)
    raw_dir.mkdir(parents=True, exist_ok=True)
    truth_dir.mkdir(parents=True, exist_ok=True)
    for old in list(raw_dir.glob("sales_*")):
        old.unlink()
    truth: list[dict] = []
    total = 0
    for year, month in MONTHS:
        for branch, (_, style, variants) in BRANCHES.items():
            lines = make_clean_lines(rng, branch, year, month)
            rows = [[fmt_date(x.day, style, rng), x.invoice, x.customer, rng.choice(variants), x.product,
                     x.qty, fmt_price(x.price, style, rng), x.payment] for x in lines]
            ext = "xlsx" if style == "xlsx" else "csv"
            name = f"sales_{branch}_{year}-{month:02d}.{ext}"
            rows = inject(rng, rows, style, branch, truth, name)
            write_file(raw_dir / name, style, rows)
            total += len(rows)
    write_reference(raw_dir, random.Random(seed + 1))
    with (truth_dir / "injected_issues.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["file", "row", "issue"])
        writer.writeheader()
        writer.writerows(truth)
    return total


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    total = generate(args.seed)
    print(f"Wrote {total} rows in {len(MONTHS) * len(BRANCHES)} branch files to data/raw/")


if __name__ == "__main__":
    main()
