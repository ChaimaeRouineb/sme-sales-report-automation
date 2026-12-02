"""SQLite storage and KPI queries."""

from __future__ import annotations

import logging
import re
import sqlite3
from datetime import datetime
from importlib import resources
from pathlib import Path

import pandas as pd

from .cleaning import CleaningResult

log = logging.getLogger(__name__)


def _sql(name: str) -> str:
    return resources.files("smereport.sql").joinpath(name).read_text(encoding="utf-8")


def load_queries() -> dict[str, str]:
    queries: dict[str, str] = {}
    for block in re.split(r"^-- name: ", _sql("kpis.sql"), flags=re.MULTILINE)[1:]:
        name, _, body = block.partition("\n")
        queries[name.strip()] = body.strip().rstrip(";")
    return queries


def build_database(path: Path, result: CleaningResult, products: pd.DataFrame, targets: pd.DataFrame) -> None:
    """(Re)create the database in one transaction: either everything is loaded or nothing changes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    try:
        con.execute("PRAGMA foreign_keys = ON")
        with con:
            con.executescript(_sql("schema.sql"))
            product_rows = products[["product_code", "product_name", "category", "list_price_mad"]]
            con.executemany("INSERT INTO dim_product VALUES (?, ?, ?, ?)", product_rows.itertuples(index=False))
            cities = sorted(set(result.clean["city"]) | set(targets["city"]))
            con.executemany("INSERT INTO dim_branch VALUES (?)", [(c,) for c in cities])
            sales = result.clean.assign(sale_date=result.clean["date"].astype(str))
            con.executemany(
                "INSERT INTO fact_sales (sale_date, month, invoice, customer, city, product_code, quantity, "
                "unit_price, amount, payment, source_file, source_row) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                sales[["sale_date", "month", "invoice", "customer", "city", "product_code", "quantity",
                       "unit_price", "amount", "payment", "source_file", "source_row"]].itertuples(index=False))
            con.executemany("INSERT INTO sales_target VALUES (?, ?, ?)",
                            targets[["month", "city", "target_mad"]].itertuples(index=False))
            issues = result.issues_frame()
            con.executemany("INSERT INTO dq_issue VALUES (?, ?, ?, ?, ?, ?, ?)", issues.itertuples(index=False))
            con.execute("INSERT INTO run_log VALUES (?, ?, ?, ?, ?)",
                        (datetime.now().isoformat(timespec="seconds"), len(result.files_read), result.rows_read,
                         len(result.clean), len(result.rejected)))
        con.close()
        tmp.replace(path)
    except Exception:
        con.close()
        tmp.unlink(missing_ok=True)
        raise
    log.info("Database written to %s (%d sales rows)", path, len(result.clean))


def run_kpis(path: Path, month: str) -> dict[str, pd.DataFrame]:
    year, mon = map(int, month.split("-"))
    previous = f"{year - (mon == 1)}-{12 if mon == 1 else mon - 1:02d}"
    params = {"month": month, "previous_month": previous}
    with sqlite3.connect(path) as con:
        return {name: pd.read_sql_query(sql, con, params=params) for name, sql in load_queries().items()}


def integrity_checks(path: Path) -> dict[str, int]:
    """Counts that must all be zero after a load."""
    checks = {
        "orphan_products": "SELECT COUNT(*) FROM fact_sales s LEFT JOIN dim_product p USING (product_code) "
                           "WHERE p.product_code IS NULL",
        "orphan_cities": "SELECT COUNT(*) FROM fact_sales s LEFT JOIN dim_branch b USING (city) WHERE b.city IS NULL",
        "amount_mismatch": "SELECT COUNT(*) FROM fact_sales WHERE ABS(amount - quantity * unit_price) > 0.01",
        "month_mismatch": "SELECT COUNT(*) FROM fact_sales WHERE substr(sale_date, 1, 7) <> month",
    }
    with sqlite3.connect(path) as con:
        return {name: con.execute(sql).fetchone()[0] for name, sql in checks.items()}
