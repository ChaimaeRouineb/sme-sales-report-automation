import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import generate_data  # noqa: E402


@pytest.fixture(scope="session")
def generated(tmp_path_factory):
    """Fresh synthetic data set (same generator and seed as the committed one)."""
    base = tmp_path_factory.mktemp("data")
    raw, truth = base / "raw", base / "ground_truth"
    generate_data.generate(seed=42, raw_dir=raw, truth_dir=truth)
    return raw, pd.read_csv(truth / "injected_issues.csv")


@pytest.fixture(scope="session")
def products(generated):
    return pd.read_csv(generated[0] / "products.csv")


@pytest.fixture(scope="session")
def cleaned(generated, products):
    from smereport.cleaning import clean_sales

    return clean_sales(generated[0], products)


@pytest.fixture(scope="session")
def run_output(generated, tmp_path_factory):
    from smereport.pipeline import run

    return run(generated[0], tmp_path_factory.mktemp("out"))
