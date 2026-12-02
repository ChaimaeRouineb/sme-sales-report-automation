import json
import sqlite3

import pytest
from openpyxl import load_workbook

from smereport.database import load_queries
from smereport.pipeline import DataQualityError, main, run


def test_outputs_exist(run_output):
    for path in (run_output.excel, run_output.pdf, run_output.dashboard, run_output.quality_log, run_output.database):
        assert path.exists() and path.stat().st_size > 1000
    assert run_output.month == "2025-06"


def test_integrity_checks_pass(run_output):
    assert run_output.summary["integrity"] == {"orphan_products": 0, "orphan_cities": 0, "amount_mismatch": 0,
                                               "month_mismatch": 0}


def test_kpis_match_independent_pandas_totals(run_output, cleaned):
    june = cleaned.clean[cleaned.clean["month"] == "2025-06"]
    headline = run_output.summary["headline"]
    assert headline["revenue"] == pytest.approx(june["amount"].sum(), abs=0.01)
    assert headline["invoices"] == june["invoice"].nunique()
    assert headline["ytd_revenue"] == pytest.approx(cleaned.clean["amount"].sum(), abs=0.01)


def test_database_counts(run_output, cleaned):
    with sqlite3.connect(run_output.database) as con:
        assert con.execute("SELECT COUNT(*) FROM fact_sales").fetchone()[0] == len(cleaned.clean)
        assert con.execute("SELECT COUNT(*) FROM dq_issue").fetchone()[0] == len(cleaned.issues)
        assert con.execute("SELECT COUNT(*) FROM sales_target").fetchone()[0] == 36


def test_all_kpi_queries_are_loaded():
    assert {"monthly_summary", "branch_report_month", "top_products_month", "data_quality_by_rule"} <= set(
        load_queries())


def test_excel_report_content(run_output):
    wb = load_workbook(run_output.excel)
    assert {"Synthèse", "Mensuel", "Produits", "Qualité des données", "Lignes à corriger"} <= set(wb.sheetnames)
    assert wb["Synthèse"]["A1"].value == "Rapport des ventes – juin 2025"
    assert wb["Lignes à corriger"].max_row == run_output.summary["rows_rejected"] + 1


def test_dashboard_is_self_contained(run_output):
    html = run_output.dashboard.read_text(encoding="utf-8")
    assert "<svg" in html and "Données synthétiques" in html
    assert "http://" not in html and "https://" not in html  # no external assets


def test_pdf_is_valid(run_output):
    assert run_output.pdf.read_bytes()[:5] == b"%PDF-"


def test_other_month_and_unknown_month(generated, tmp_path):
    raw, _ = generated
    assert run(raw, tmp_path / "may", month="2025-05").summary["month"] == "2025-05"
    with pytest.raises(ValueError, match="No sales for 2024-01"):
        run(raw, tmp_path / "x", month="2024-01")


def test_stops_when_too_many_rows_are_bad(generated, tmp_path):
    raw, _ = generated
    broken = tmp_path / "raw"
    broken.mkdir()
    for f in raw.iterdir():
        text = f.read_bytes()
        (broken / f.name).write_bytes(text)
    (broken / "sales_rabat_2025-06.csv").write_text(
        "date,invoice_no,customer,city,product_code,qty,unit_price_mad,payment_method\n"
        + "N/A,X,Y,Rabat,TH-001,1,42,Espèces\n" * 5000, encoding="utf-8")
    with pytest.raises(DataQualityError, match="rejected"):
        run(broken, tmp_path / "out")


def test_cli(generated, tmp_path, capsys):
    raw, _ = generated
    main(["run", "--raw", str(raw), "--out", str(tmp_path), "--month", "2025-03"])
    assert "Report 2025-03" in capsys.readouterr().out
    assert json.loads((tmp_path / "run_summary.json").read_text())["month"] == "2025-03"
