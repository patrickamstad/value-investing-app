"""T16: the stock screener and this package give the same numbers for the same inputs."""
import importlib.util
from pathlib import Path

import pytest

from .bean import EVIDENCE, SHEET, Outcome

FILE = Path(__file__).parents[2] / "migrations" / "quickfs_database" / "migrate_valuation_data.py"
pytest.importorskip("psycopg2")
pytest.importorskip("dotenv")


@pytest.fixture(scope="module")
def screener():
    spec = importlib.util.spec_from_file_location("migrate_valuation_data", FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_same_results(screener):
    """Reported figures only: the screener knows no corrections and no stakes outside operating income."""
    o = Outcome(EVIDENCE, SHEET)
    market_value, shares = 20 * 20, 20
    assert o["reoi.required.reported"] == pytest.approx(screener.required_residual_earnings(market_value, 700, 0.5))
    reoi = screener.actual_residual_earnings_operating(90, 760)
    assert o["reoi.reported"] == pytest.approx(reoi)
    per_share, total = screener.equity_value_from_residual_earnings(700, reoi, shares)
    assert o["value_per_share.reported"] == pytest.approx(per_share)
    assert o["equity_value.reported"] == pytest.approx(total)
