"""T10: from profit to value, and from the price back to the profit."""
import pytest

from penman_report.calculate import valuation

from .bean import EVIDENCE, Outcome, book, fact, replaced, without


def test_bean_and_co():
    o = Outcome()
    assert o["reoi.lasting"] == pytest.approx(29)
    assert o["equity_value.lasting"] == pytest.approx(990)
    assert o["value_per_share.lasting"] == pytest.approx(49.5)
    assert o["margin_of_safety.lasting"] == pytest.approx(1 - 20 / 49.5)


def test_gdev_needs_twice_its_price():
    b = book([fact("price", 6.215, "USD per share", "share_price"),
              fact("shares", 18.119, "shares millions", "share_count")])
    valuation.market(b)
    assert b.value("value_per_share.required") == pytest.approx(12.43)
    assert b.results["market_value.today"].unit == "USD millions"


@pytest.mark.parametrize("sheet", ["reported", "safe"])
def test_required_reoi_gives_the_target_value(sheet):
    o = Outcome()
    assert o["target_value.reported"] == 800  # 20 x 20 / (1 - 50%)
    assert o[f"reoi.required.{sheet}"] == pytest.approx(10)  # 10% x (800 - 700)
    assert o[f"book_value.{sheet}"] + o[f"reoi.required.{sheet}"] / 0.10 == pytest.approx(o[f"target_value.{sheet}"])
    assert o[f"profit.required.{sheet}"] == pytest.approx(86)  # 10 + 10% x 760


def test_priced_reoi_gives_the_price():
    o = Outcome()
    assert o["reoi.priced.safe"] == pytest.approx(-30)  # 10% x (400 - 700)
    assert o["book_value.safe"] + o["reoi.priced.safe"] / 0.10 == pytest.approx(400)


def test_no_margin_of_safety_for_a_value_below_zero():
    o = Outcome(replaced(EVIDENCE, operating_income_2025={"value": -500}))
    assert o["value_per_share.lasting"] < 0 and "margin_of_safety.lasting" not in o


def test_the_newest_price_counts():
    evidence = EVIDENCE + [fact("old_price", 90, "USD per share", "share_price", end="2024-12-31")]
    assert Outcome(evidence)["price.today"] == 20


def test_a_filing_counts_more_than_a_data_provider():
    evidence = EVIDENCE + [fact("a_shares", 25, "shares millions", "share_count", source="data_provider")]
    assert Outcome(evidence)["share_count.reported"] == 20


def _income(*periods):
    return [fact(f"income_{i}", value, concept="operating_income", start=start, end=end)
            for i, (value, start, end) in enumerate(periods)]


@pytest.mark.parametrize("periods, expected", [
    ([(90, "2025-01-01", "2025-12-31"), (70, "2026-01-01", "2026-09-30"), (60, "2025-01-01", "2025-09-30")], 100),
    ([(90, "2025-01-01", "2025-12-31"), (50, "2026-01-01", "2026-06-30"), (30, "2025-01-01", "2025-06-30")], 110),
    ([(20, "2026-07-01", "2026-09-30"), (21, "2026-04-01", "2026-06-30"), (22, "2026-01-01", "2026-03-31"),
      (23, "2025-10-01", "2025-12-31")], 86),
    ([(90, "2025-01-01", "2025-12-31"), (50, "2026-01-01", "2026-06-30"), (25, "2026-07-01", "2026-09-30"),
      (30, "2025-01-01", "2025-06-30"), (28, "2025-07-01", "2025-09-30")], 107),
    ([(90, "2025-01-01", "2025-12-31"), (20, "2026-01-01", "2026-03-31"), (15, "2025-01-01", "2025-03-31")], 95),
    ([(90, "2024-07-01", "2025-06-30"), (50, "2025-07-01", "2025-12-31"), (40, "2024-07-01", "2024-12-31")], 100),
    ([(90, "2024-12-30", "2025-12-28"), (70, "2025-12-29", "2026-09-27"), (60, "2024-12-30", "2025-09-28")], 100),
])
def test_last_twelve_months(periods, expected):
    """Nine months; a half-year; four quarters; a half-year plus a quarter; one quarter; a year to June; 52 weeks."""
    o = Outcome(without(EVIDENCE, "operating_income_2025") + _income(*periods))
    assert o["operating_income.reported"] == expected


def test_missing_months_are_not_guessed():
    evidence = without(EVIDENCE, "operating_income_2025") + _income((70, "2026-01-01", "2026-09-30"))
    o = Outcome(evidence)
    assert "doesn't cover the last twelve months" in o.open[0] and "profit.reported" not in o
