"""One command from raw branch files to the three reports.

    sme-report run                      # latest month in the data
    sme-report run --month 2025-05 --raw data/raw --out output
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from . import charts
from .cleaning import CITIES, clean_sales, normalise_city
from .database import build_database
from .excel_report import write_excel
from .html_report import write_dashboard
from .pdf_report import write_pdf
from .report_data import collect

log = logging.getLogger("smereport")
ROOT = Path(__file__).resolve().parents[2]

MAX_REJECTED_SHARE = 0.20  # stop instead of publishing a report built on less than 80 % of the rows


class DataQualityError(RuntimeError):
    pass


@dataclass
class RunOutput:
    month: str
    database: Path
    excel: Path
    pdf: Path
    dashboard: Path
    quality_log: Path
    summary: dict


def load_products(raw_dir: Path) -> pd.DataFrame:
    products = pd.read_csv(raw_dir / "products.csv")
    products["product_code"] = products["product_code"].str.strip().str.upper()
    if products["product_code"].duplicated().any():
        raise DataQualityError("products.csv contains duplicate product codes")
    return products


def load_targets(raw_dir: Path) -> pd.DataFrame:
    targets = pd.read_excel(raw_dir / "targets.xlsx")
    targets.columns = ["month", "city", "target_mad"]
    targets["month"] = targets["month"].astype(str).str[:7]
    targets["city"] = targets["city"].map(normalise_city)
    if targets["city"].isna().any():
        raise DataQualityError(f"targets.xlsx contains cities outside {CITIES}")
    return targets


def run(raw_dir: Path, out_dir: Path, month: str | None = None) -> RunOutput:
    start = time.perf_counter()
    products, targets = load_products(raw_dir), load_targets(raw_dir)
    result = clean_sales(raw_dir, products)
    rejected_share = len(result.rejected) / result.rows_read
    if rejected_share > MAX_REJECTED_SHARE:
        raise DataQualityError(f"{rejected_share:.0%} of the rows were rejected (limit {MAX_REJECTED_SHARE:.0%}); "
                               "check the source files before publishing a report")

    out_dir.mkdir(parents=True, exist_ok=True)
    db_path = out_dir / "sales.db"
    build_database(db_path, result, products, targets)
    data = collect(db_path, month, result.rows_read, len(result.files_read))
    if any(data.integrity.values()):
        raise DataQualityError(f"Integrity checks failed after loading: {data.integrity}")

    quality_log = out_dir / f"data_quality_{data.month}.csv"
    result.issues_frame().to_csv(quality_log, index=False, encoding="utf-8-sig")  # opens cleanly in Excel
    images = charts.all_charts(data)
    excel = write_excel(data, images, result.rejected, out_dir / f"rapport_ventes_{data.month}.xlsx")
    pdf = write_pdf(data, images, out_dir / f"rapport_ventes_{data.month}.pdf")
    dashboard = write_dashboard(data, out_dir / f"dashboard_{data.month}.html")

    summary = {"month": data.month, **data.quality, "headline": data.headline, "integrity": data.integrity,
               "seconds": round(time.perf_counter() - start, 2)}
    (out_dir / "run_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("Report for %s written to %s in %.1f s", data.month, out_dir, summary["seconds"])
    return RunOutput(data.month, db_path, excel, pdf, dashboard, quality_log, summary)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="sme-report", description="Monthly sales report from branch files")
    sub = parser.add_subparsers(dest="command", required=True)
    cmd = sub.add_parser("run", help="clean, validate, load and produce the Excel, PDF and HTML reports")
    cmd.add_argument("--raw", type=Path, default=ROOT / "data" / "raw", help="folder with the branch files")
    cmd.add_argument("--out", type=Path, default=ROOT / "output", help="where to write the reports")
    cmd.add_argument("--month", help="report month YYYY-MM (default: latest month in the data)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        out = run(args.raw, args.out, args.month)
    except DataQualityError as exc:
        log.error("Stopped: %s", exc)
        raise SystemExit(2) from exc
    q = out.summary
    print(f"\nReport {out.month}: {q['rows_loaded']}/{q['rows_read']} rows loaded, {q['rows_rejected']} set aside, "
          f"{q['rows_fixed']} fixed.\n  {out.excel}\n  {out.pdf}\n  {out.dashboard}\n  {out.quality_log}")


if __name__ == "__main__":
    main()
