"""
A second real company, with figures as they are in the filings: Travelzoo (TZOO), 10-Q for the third quarter of 2026,
10-K for 2025 and the quarters in between. It is the opposite of Bean & Co: a loss, negative book value, other owners
in a subsidiary, and quarterly reports. Nothing here comes from an earlier report of ours.
"""
import pytest

from .bean import Outcome, fact, line
from .test_screener_match import screener  # noqa: F401

K = "USD thousands"
END = "2026-09-30"
ASSETS = {"cash": 8090, "receivables": 11198, "other_current_assets": 4051, "goodwill": 10944, "intangibles": 1450,
          "property_and_leases": 4854, "other_long_term": 1151, "rest_long_term": 4964}
LIABILITIES = {"payables": 10468, "deferred_revenue": 13523, "other_current": 15449, "leases_short": 2197,
               "leases_long": 4151, "rest_long_term_liabilities": 10675}
SHEET = ([fact(n, v, K, side="asset", end=END) for n, v in ASSETS.items()]
         + [fact(n, v, K, side="liability", end=END) for n, v in LIABILITIES.items()]
         + [fact("other_owners", 5195, K, "noncontrolling_interest", "equity", end=END),
            fact("travelzoo_shareholders", -14956, K, side="equity", end=END)])
TYPES = ([line(n, "cash" if n == "cash" else "operating") for n in ASSETS]
         + [line(n, "financial" if n.startswith("leases") else "operating") for n in LIABILITIES]
         + [line("other_owners", "noncontrolling_interest")])
MARKET = [fact("price", 5.65, "USD per share", "share_price"), fact("shares", 10197, "shares thousands", "share_count")]


def income(name, value, start, end):
    return fact(name, value, K, "operating_income", start=start, end=end)


QUARTERS = [income("q1_2025", 3804, "2025-01-01", "2025-03-31"), income("q2_2025", 2060, "2025-04-01", "2025-06-30"),
            income("q3_2025", 488, "2025-07-01", "2025-09-30"), income("q1_2026", 3445, "2026-01-01", "2026-03-31"),
            income("q2_2026", -2762, "2026-04-01", "2026-06-30"), income("q3_2026", -2560, "2026-07-01", "2026-09-30")]
YEAR = income("year_2025", 6904, "2025-01-01", "2025-12-31")
NINE_MONTHS = [income("nine_2026", -1877, "2026-01-01", "2026-09-30"), income("nine_2025", 6352, "2025-01-01", "2025-09-30")]


@pytest.fixture(scope="module")
def travelzoo():
    o = Outcome(SHEET + MARKET + [YEAR] + QUARTERS, TYPES)
    assert not o.wrong
    return o


def test_balance_sheet_matches_the_filing(travelzoo):
    assert sum(ASSETS.values()) == 46702 and sum(LIABILITIES.values()) == 56463  # totals in the 10-Q
    assert travelzoo["book_value.reported"] == pytest.approx(-14956)
    assert travelzoo["noa.reported"] == pytest.approx(-9885)
    assert travelzoo["nfo.reported"] == pytest.approx(6348 - 0.8 * 8090)


def test_last_twelve_months_from_quarters_and_from_nine_months(travelzoo):
    """Both ways lead to the same loss: 6,904 - 1,877 - 6,352."""
    other = Outcome(SHEET + MARKET + [YEAR] + NINE_MONTHS, TYPES)
    assert travelzoo["operating_income.reported"] == other["operating_income.reported"] == -1325


def test_same_as_the_stock_screener(travelzoo, screener):  # noqa: F811
    market_value = 5.65 * 10197
    required = screener.required_residual_earnings(market_value, -14956, 0.5)
    assert travelzoo["reoi.required.reported"] == pytest.approx(required) == pytest.approx(13018, rel=1e-3)
    assert travelzoo["reoi.reported"] == pytest.approx(screener.actual_residual_earnings_operating(-1325, -9885))


def test_a_loss_gives_a_negative_value_and_no_margin_of_safety(travelzoo):
    assert travelzoo["value_per_share.reported"] < 0
    assert "margin_of_safety.reported" not in travelzoo and "margin_of_safety.lasting" not in travelzoo
