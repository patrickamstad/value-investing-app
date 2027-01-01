"""T12: how well each driver is known, and the grid."""
import pytest

from .bean import CASE, Outcome, driver, judged, without


@pytest.mark.parametrize("scores, rating", [
    ("good good good good", "known"),
    ("good good good partly", "partly_known"),
    ("good good good weak", "partly_known"),
    ("good good partly partly", "partly_known"),
    ("good good partly weak", "partly_known"),
    ("good good weak weak", "uncertain"),
    ("good partly partly partly", "uncertain"),
    ("weak weak weak weak", "uncertain"),
])
def test_rating(scores, rating):
    for order in (scores.split(), scores.split()[::-1]):
        o = Outcome(case=without(CASE, "driver_sales") + [driver("sales", order, {"today": judged(1)})])
        assert o["driver.sales"] == rating


def test_hardly_any_effect_means_known():
    entry = driver("net_operating_assets", ["weak"] * 4, {"today": judged(1)},
                   hardly_affects_value="NOA and book value rise by the same amount")
    o = Outcome(case=CASE + [entry])
    assert o["driver.net_operating_assets"] == "known"
    assert o.entries["driver.net_operating_assets"].inputs["effect"].reason.startswith("NOA and book value")


def test_grid():
    """Each cell equals the direct calculation: sales x margin + 30 from the roaster - 10% x 760."""
    o = Outcome()
    cells = {(s, m): o[f"grid.{s}.{m}"] for s in ("today", "lower") for m in ("today", "low")}
    sales, margin = {"today": 1000, "lower": 800}, {"today": 0.075, "low": 0.05}
    for (s, m), value in cells.items():
        assert value == pytest.approx(sales[s] * margin[m] + 30 - 76)
    assert cells["today", "today"] == pytest.approx(o["reoi.lasting"])
