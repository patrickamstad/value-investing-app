"""T13: scenarios, with the five real ones of GDEV report v3 (Appendix A7)."""
import pytest

from .bean import CASE, PROFIT, SHEET, Outcome, fact, finding, judged, line, scenario, without, year

# NOA -159.5 and net cash 101.1 give the safe book value of -58.4.
GDEV_EVIDENCE = [
    fact("assets", 40.5, side="asset"), fact("prepayments", 200, side="liability"), fact("funds", 101.1, side="asset"),
    fact("shareholders", -58.4, side="equity"), year("income", 15.3, "operating_income"),
    fact("price", 6.215, "USD per share", "share_price"), fact("shares", 18.119, "shares millions", "share_count"),
    fact("studios", -1.9), fact("dispute", 50),
]
GDEV_SHEET = [line("assets", "operating"), line("prepayments", "operating"), line("funds", "financial")]


def gdev(name, case, sales, commissions, advertising, fixed, probability, **other):
    def percent(value, label):
        return judged(value, label, "percent")
    return scenario(name, case, 0, probability, **other) | {
        "formula": "(sales * (1 - commissions - advertising) - fixed) * (1 - tax_rate) + studios",
        "inputs": {"sales": judged(sales, "Players' payments", "USD millions"),
                   "commissions": percent(commissions, "Commissions"), "advertising": percent(advertising, "Advertising"),
                   "fixed": judged(fixed, "Fixed costs", "USD millions"), "tax_rate": "parameter:tax_rate",
                   "studios": "evidence:studios"}}


GDEV_SCENARIOS = [
    gdev("severe", "severe", 206, 19.7, 45.0, 77.9, 10, effects=[
        {"target": "financial_liabilities", "direction": "increase", "amount": "result:dispute_cost"}]),
    gdev("latest_pace", "run_rate", 292, 18.9, 53.4, 90.4, 25),
    gdev("shrink", "stress", 275, 19.7, 45.0, 87.1, 25),
    gdev("today", "base", 317, 19.7, 46.6, 91.7, 20),
    gdev("upside", "upside", 317, 18.0, 42.0, 91.7, 20),
]
DISPUTE = finding("dispute_cost", 50)


def test_gdev_v3():
    o = Outcome(GDEV_EVIDENCE, GDEV_SHEET + GDEV_SCENARIOS + [DISPUTE])
    assert not o.wrong
    values = [o[f"{s['id']}.value_per_share"] for s in GDEV_SCENARIOS]
    # The table in the report shows rounded inputs. Two shares of sales, each off by up to 0.05 points, move the value
    # by up to 2 x 0.05% x 317 x 75% / 10% / 18.119 = USD 0.13 per share.
    assert values == pytest.approx([0, 0.55, 8.70, 10.88, 19.07], abs=0.13)
    assert o["severe.equity_value"] == pytest.approx(-6.4, abs=0.8)  # also rounded inputs
    assert o["probability_of_loss.all"] == pytest.approx(0.35)
    assert o["probability_of_target.all"] == pytest.approx(0.20)
    assert o["value_per_share.weighted"] == pytest.approx(8.30, abs=0.03)


def test_gdev_v3_with_the_exact_values():
    """The profit is chosen so that each scenario has exactly the value in the report."""
    def profit(value_per_share):
        return 0.10 * (value_per_share * 18.119 + 58.4) + 0.10 * -159.5
    table = [("severe", 0, 10), ("latest_pace", 0.55, 25), ("shrink", 8.70, 25), ("today", 10.88, 20), ("upside", 19.07, 20)]
    o = Outcome(GDEV_EVIDENCE, GDEV_SHEET + [scenario(n, "other", profit(v), p) for n, v, p in table])
    assert o["value_per_share.weighted"] == pytest.approx(8.30, abs=0.005)
    assert o["probability_of_loss.all"] == pytest.approx(0.35)


def test_value_is_never_below_zero():
    o = Outcome(case=CASE)
    crisis = Outcome(case=without(CASE, "crisis") + [scenario("crisis", "severe", -500, 10)])
    assert crisis["crisis.value_per_share"] == 0 and crisis["crisis.equity_value"] < 0
    assert all(o[f"{name}.value_per_share"] >= 0 for name in ("crisis", "weak", "normal", "better"))


def test_probabilities_must_add_up():
    o = Outcome(case=without(CASE, "better"))
    assert "the probabilities add up to 80%, not 100%" in o.messages
    assert "value_per_share.weighted" not in o and "decision.main" not in o


def test_a_value_equal_to_the_price_is_no_loss():
    """Value 400 = price 20: book value 700 + (46 - 76) / 10%."""
    o = Outcome(case=SHEET + PROFIT + [scenario("same", "base", 46, 100)])
    assert o["same.value_per_share"] == pytest.approx(20)
    assert o["probability_of_loss.all"] == 0


def test_scenario_starts_from_the_safe_balance_sheet():
    o = Outcome(case=CASE + [finding("lawsuit", 20, ("financial_liabilities", "increase"))])
    assert o["normal.equity_value"] == pytest.approx(o["equity_value.lasting"]) == pytest.approx(970)


@pytest.mark.parametrize("target, direction, book_value, noa, value", [
    ("operating_assets", "decrease", 680, 740, 990),
    ("operating_liabilities", "increase", 680, 740, 990),
    ("financial_assets", "decrease", 680, 760, 970),
    ("financial_liabilities", "increase", 680, 760, 970),
    ("noncontrolling_interest", "increase", 680, 760, 970),
    ("lasting_profit", "decrease", 700, 760, 790),
])
def test_effects_in_a_scenario_work_like_corrections(target, direction, book_value, noa, value):
    """An amount of 20 in the scenario 'normal' only; the other scenarios and today's value don't change."""
    effect = {"target": target, "direction": direction, "amount": "result:extra"}
    normal = next(e for e in CASE if e.get("id") == "normal") | {"effects": [effect]}
    o = Outcome(case=without(CASE, "normal") + [normal, finding("extra", 20)])
    assert (o["normal.book_value"], o["normal.noa"]) == (book_value, noa)
    assert o["normal.equity_value"] == pytest.approx(value)
    assert o["equity_value.lasting"] == pytest.approx(990)
