import pandas as pd
import pytest

from smereport.cleaning import clean_sales, read_raw_file

REJECT_RULES = {"duplicate", "invalid_date", "date_outside_period", "unknown_product", "missing_quantity",
                "invalid_quantity", "price_outlier"}


def test_every_injected_issue_is_detected(cleaned, generated):
    _, truth = generated
    issues = cleaned.issues_frame()
    found = set(zip(issues["file"], issues["row"], issues["rule"], strict=True))
    missed = [t for t in truth.itertuples() if (t.file, t.row, t.issue) not in found]
    assert not missed, missed[:5]


def test_no_flag_outside_the_injected_issues(cleaned, generated):
    _, truth = generated
    expected = set(zip(truth["file"], truth["row"], truth["issue"], strict=True))
    issues = cleaned.issues_frame()
    issues = issues[issues["action"] != "standardised"]
    extra = [i for i in issues.itertuples() if (i.file, i.row, i.rule) not in expected]
    assert not extra, extra[:5]


def test_rows_are_conserved(cleaned):
    assert len(cleaned.clean) + len(cleaned.rejected) == cleaned.rows_read


def test_rejected_rows_match_rejection_issues(cleaned, generated):
    _, truth = generated
    assert len(cleaned.rejected) == truth["issue"].isin(REJECT_RULES).sum()


def test_clean_table_is_valid(cleaned, products):
    clean = cleaned.clean
    assert clean["city"].isin(["Casablanca", "Rabat", "Fès", "Marrakech", "Tanger", "Agadir"]).all()
    assert clean["product_code"].isin(products["product_code"]).all()
    assert (clean["quantity"] > 0).all() and (clean["unit_price"] > 0).all()
    assert (clean["amount"] - clean["quantity"] * clean["unit_price"]).abs().max() < 0.01
    key = ["invoice", "product_code", "quantity", "unit_price", "date"]
    assert not clean.duplicated(key).any()
    assert (pd.to_datetime(clean["date"]).dt.strftime("%Y-%m") == clean["month"]).all()


def test_imputed_prices_use_the_catalogue(cleaned, products):
    issues = cleaned.issues_frame()
    imputed = issues[issues["rule"] == "missing_price_imputed"].iloc[0]
    row = cleaned.clean[(cleaned.clean["source_file"] == imputed.file) & (cleaned.clean["source_row"] == imputed.row)]
    catalogue = products.set_index("product_code")["list_price_mad"]
    assert row["unit_price"].iloc[0] == catalogue[row["product_code"].iloc[0]]


def test_reads_all_three_file_styles(generated):
    raw, _ = generated
    for name in ("sales_casablanca_2025-01.xlsx", "sales_fes_2025-01.csv", "sales_rabat_2025-01.csv"):
        frame = read_raw_file(raw / name)
        assert list(frame.columns[2:]) == ["date", "invoice", "customer", "city", "product_code", "quantity",
                                           "unit_price", "payment"]
        assert len(frame) > 10


def test_missing_column_is_reported(tmp_path):
    (tmp_path / "sales_fes_2025-01.csv").write_text("date;ville;quantite\n01/01/2025;Fès;2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing columns"):
        read_raw_file(tmp_path / "sales_fes_2025-01.csv")


def test_no_files(tmp_path, products):
    with pytest.raises(FileNotFoundError):
        clean_sales(tmp_path, products)
