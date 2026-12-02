"""Read the branch files and turn them into one clean sales table plus a log of every problem.

Each rule either **fixes** a value (logged, row kept) or **rejects** the row (logged, row kept
aside in quarantine so someone can correct it at the source). Nothing is silently dropped.
"""

from __future__ import annotations

import csv
import difflib
import io
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import pandas as pd

log = logging.getLogger(__name__)

COLUMN_ALIASES = {
    "date": {"date", "date_vente", "date de vente"},
    "invoice": {"n° facture", "facture", "invoice_no", "invoice", "num_facture"},
    "customer": {"client", "customer", "nom client"},
    "city": {"ville", "city", "agence"},
    "product_code": {"code produit", "code_article", "product_code", "sku", "code"},
    "quantity": {"qté", "qte", "quantite", "quantité", "qty", "quantity"},
    "unit_price": {"prix unitaire (mad)", "prix_unitaire", "unit_price_mad", "unit_price", "prix"},
    "payment": {"mode de paiement", "paiement", "payment_method", "payment"},
}
CANONICAL_COLUMNS = list(COLUMN_ALIASES)

CITIES = ["Casablanca", "Rabat", "Fès", "Marrakech", "Tanger", "Agadir"]
CITY_ALIASES = {"casa": "Casablanca", "fez": "Fès", "marrakesh": "Marrakech", "tangier": "Tanger", "tanja": "Tanger"}
FR_MONTHS = {"janv": 1, "janvier": 1, "fevr": 2, "fevrier": 2, "mars": 3, "avr": 4, "avril": 4, "mai": 5,
             "juin": 6, "juil": 7, "juillet": 7, "aout": 8, "sept": 9, "septembre": 9, "oct": 10, "octobre": 10,
             "nov": 11, "novembre": 11, "dec": 12, "decembre": 12}
DATE_FORMATS = ("%d/%m/%Y", "%d-%m-%Y", "%d-%m-%y", "%Y-%m-%d", "%Y/%m/%d", "%d.%m.%Y")
FILE_NAME = re.compile(r"sales_(?P<branch>[a-z]+)_(?P<year>\d{4})-(?P<month>\d{2})\.(csv|xlsx)$")
BRANCH_CITY = {"casablanca": "Casablanca", "rabat": "Rabat", "fes": "Fès", "marrakech": "Marrakech",
               "tanger": "Tanger", "agadir": "Agadir"}

PRICE_RATIO_LIMIT = 3.0  # a unit price more than 3x (or under 1/3 of) the list price is quarantined


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def normalise_header(name: object) -> str:
    return re.sub(r"\s+", " ", str(name).strip().lower())


def parse_date(value: object) -> date | None:
    """Excel dates, day-first numeric dates (Moroccan usage), ISO dates and '3 mars 2025'."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, pd.Timestamp):
        return None if pd.isna(value) else value.date()
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    match = re.fullmatch(r"(\d{1,2})\s+([a-zA-Zéèûôç.]+)\s+(\d{4})", text)
    if match:
        month = FR_MONTHS.get(strip_accents(match.group(2)).lower().rstrip("."))
        if month:
            try:
                return date(int(match.group(3)), month, int(match.group(1)))
            except ValueError:
                return None
    return None


def parse_amount(value: object) -> float | None:
    """'1 250,50 MAD', 'MAD 129.00', '36,5', 129 -> float."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).replace("\xa0", " ").replace("MAD", "").replace("DH", "").strip().replace(" ", "")
    if not text:
        return None
    if "," in text and "." not in text:
        text = text.replace(",", ".")
    else:
        text = text.replace(",", "")
    try:
        return float(text)
    except ValueError:
        return None


def parse_quantity(value: object) -> int | None:
    number = parse_amount(value)
    if number is None or number != int(number):
        return None
    return int(number)


def normalise_city(value: object) -> str | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    key = strip_accents(str(value)).strip().lower()
    if not key or key in {"?", "-", "n/a", "na"}:
        return None
    for city in CITIES:
        if strip_accents(city).lower() == key:
            return city
    if key in CITY_ALIASES:
        return CITY_ALIASES[key]
    plain = {strip_accents(c).lower(): c for c in CITIES}
    match = difflib.get_close_matches(key, list(plain), n=1, cutoff=0.8)
    return plain[match[0]] if match else None


@dataclass
class Issue:
    file: str
    row: int
    rule: str
    action: str  # rejected | fixed | standardised
    field: str
    raw_value: str
    detail: str = ""


@dataclass
class CleaningResult:
    clean: pd.DataFrame
    rejected: pd.DataFrame
    issues: list[Issue] = field(default_factory=list)
    rows_read: int = 0
    files_read: list[str] = field(default_factory=list)

    def issues_frame(self) -> pd.DataFrame:
        return pd.DataFrame([i.__dict__ for i in self.issues],
                            columns=["file", "row", "rule", "action", "field", "raw_value", "detail"])


def read_raw_file(path: Path) -> pd.DataFrame:
    """Read one branch file (xlsx, or csv with ',' or ';', UTF-8 or Windows-1252) with canonical columns."""
    if path.suffix.lower() == ".xlsx":
        frame = pd.read_excel(path, dtype=object)
    else:
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")
        delimiter = csv.Sniffer().sniff(text.splitlines()[0], delimiters=",;\t").delimiter
        frame = pd.read_csv(io.StringIO(text), sep=delimiter, dtype=str, keep_default_na=False)
    mapping = {}
    for column in frame.columns:
        header = normalise_header(column)
        for canonical, aliases in COLUMN_ALIASES.items():
            if header in aliases:
                mapping[column] = canonical
    missing = set(CANONICAL_COLUMNS) - set(mapping.values())
    if missing:
        raise ValueError(f"{path.name}: missing columns {sorted(missing)} (found {list(frame.columns)})")
    frame = frame.rename(columns=mapping)[CANONICAL_COLUMNS]
    frame = frame.astype(object).where(pd.notna(frame), None)
    frame.insert(0, "source_row", range(1, len(frame) + 1))
    frame.insert(0, "source_file", path.name)
    return frame


def clean_sales(raw_dir: Path, products: pd.DataFrame) -> CleaningResult:
    catalogue = products.set_index("product_code")["list_price_mad"].to_dict()
    files = sorted(p for p in raw_dir.iterdir() if FILE_NAME.match(p.name))
    if not files:
        raise FileNotFoundError(f"No sales_<branch>_<YYYY-MM>.csv|xlsx files in {raw_dir}")

    issues: list[Issue] = []
    kept, rejected = [], []
    seen: set[tuple] = set()
    rows_read = 0
    for path in files:
        meta = FILE_NAME.match(path.name)
        file_month = (int(meta["year"]), int(meta["month"]))
        branch_city = BRANCH_CITY.get(meta["branch"])
        frame = read_raw_file(path)
        rows_read += len(frame)
        for rec in frame.to_dict("records"):
            f, r = rec["source_file"], rec["source_row"]

            def flag(rule, action, fld, detail="", _rec=rec, _f=f, _r=r):
                issues.append(Issue(_f, _r, rule, action, fld, "" if _rec[fld] is None else str(_rec[fld]), detail))

            reasons = []
            day = parse_date(rec["date"])
            if day is None:
                flag("invalid_date", "rejected", "date")
                reasons.append("invalid_date")
            elif (day.year, day.month) != file_month:
                flag("date_outside_period", "rejected", "date", f"file month {file_month[0]}-{file_month[1]:02d}")
                reasons.append("date_outside_period")

            code = str(rec["product_code"] or "").strip().upper()
            if code not in catalogue:
                flag("unknown_product", "rejected", "product_code")
                reasons.append("unknown_product")

            qty_raw = rec["quantity"]
            qty = parse_quantity(qty_raw)
            if qty_raw is None or str(qty_raw).strip() == "":
                flag("missing_quantity", "rejected", "quantity")
                reasons.append("missing_quantity")
            elif qty is None or qty <= 0:
                flag("invalid_quantity", "rejected", "quantity", "zero, negative or not a whole number")
                reasons.append("invalid_quantity")

            price = parse_amount(rec["unit_price"])
            if price is None and code in catalogue:
                price = float(catalogue[code])
                flag("missing_price_imputed", "fixed", "unit_price", f"list price {price:.2f} MAD used")
            elif price is not None and code in catalogue:
                ratio = price / catalogue[code] if catalogue[code] else 0
                if not (1 / PRICE_RATIO_LIMIT <= ratio <= PRICE_RATIO_LIMIT):
                    flag("price_outlier", "rejected", "unit_price", f"{ratio:.1f}x the list price")
                    reasons.append("price_outlier")
            elif price is None:
                reasons.append("missing_price")

            city = normalise_city(rec["city"])
            if city is None:
                city = branch_city
                flag("missing_city_inferred", "fixed", "city", f"set to {branch_city} from the file name")
            elif str(rec["city"]) != city:
                flag("city_standardised", "standardised", "city", f"'{rec['city']}' -> '{city}'")

            invoice = str(rec["invoice"] or "").strip()
            key = (invoice, code, qty, price, day)
            if not reasons and key in seen:
                flag("duplicate", "rejected", "invoice", "same invoice line already loaded")
                reasons.append("duplicate")

            row = {"source_file": f, "source_row": r, "date": day, "invoice": invoice,
                   "customer": str(rec["customer"] or "").strip(), "city": city, "product_code": code,
                   "quantity": qty, "unit_price": price, "payment": str(rec["payment"] or "").strip() or "Inconnu"}
            if reasons:
                rejected.append({**row, "reasons": ", ".join(reasons)})
            else:
                seen.add(key)
                row["amount"] = round(qty * price, 2)
                kept.append(row)

    clean = pd.DataFrame(kept)
    clean["month"] = pd.to_datetime(clean["date"]).dt.strftime("%Y-%m")
    log.info("Read %d rows from %d files: %d kept, %d rejected", rows_read, len(files), len(kept), len(rejected))
    return CleaningResult(clean, pd.DataFrame(rejected), issues, rows_read, [p.name for p in files])
