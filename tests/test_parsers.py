from datetime import date

import pandas as pd
import pytest

from smereport.cleaning import normalise_city, parse_amount, parse_date, parse_quantity


@pytest.mark.parametrize("value, expected", [
    ("05/03/2025", date(2025, 3, 5)),          # day first (Moroccan usage)
    ("05-03-25", date(2025, 3, 5)),
    ("2025-03-05", date(2025, 3, 5)),
    ("2025/03/05", date(2025, 3, 5)),
    ("5 mars 2025", date(2025, 3, 5)),
    ("12 févr. 2025", date(2025, 2, 12)),
    ("1 août 2025", date(2025, 8, 1)),
    (pd.Timestamp("2025-06-30"), date(2025, 6, 30)),
    (date(2025, 1, 2), date(2025, 1, 2)),
])
def test_parse_date(value, expected):
    assert parse_date(value) == expected


@pytest.mark.parametrize("value", ["31/02/2025", "N/A", "", None, "2025-13-05", "hier", float("nan")])
def test_parse_date_rejects(value):
    assert parse_date(value) is None


@pytest.mark.parametrize("value, expected", [
    ("1 250,50 MAD", 1250.5), ("MAD 129.00", 129.0), ("36,5", 36.5), ("1,250.50", 1250.5),
    (129, 129.0), ("24,00", 24.0), ("1\xa0250,00 DH", 1250.0),
])
def test_parse_amount(value, expected):
    assert parse_amount(value) == pytest.approx(expected)


@pytest.mark.parametrize("value", ["", None, "abc", float("nan")])
def test_parse_amount_rejects(value):
    assert parse_amount(value) is None


def test_parse_quantity():
    assert parse_quantity("12") == 12 and parse_quantity(3.0) == 3
    assert parse_quantity("2,5") is None and parse_quantity("") is None


@pytest.mark.parametrize("raw, city", [
    ("FES", "Fès"), ("fès", "Fès"), ("Fez", "Fès"), ("Casa", "Casablanca"), ("casablanca ", "Casablanca"),
    ("Marrakesh", "Marrakech"), ("Marakech", "Marrakech"), ("Tangier", "Tanger"), ("Tanja", "Tanger"),
    ("RABAT", "Rabat"), ("agadir", "Agadir"),
])
def test_normalise_city(raw, city):
    assert normalise_city(raw) == city


@pytest.mark.parametrize("raw", ["", "?", None, "Paris", "N/A"])
def test_normalise_city_unknown(raw):
    assert normalise_city(raw) is None
