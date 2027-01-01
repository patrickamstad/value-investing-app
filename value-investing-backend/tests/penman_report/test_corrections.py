"""T11: the safe balance sheet and the lasting profit."""
import pytest

from .bean import CASE, Outcome, finding, item, judged, replaced, without


def outcome(*findings):
    return Outcome(case=CASE + list(findings))


def test_lasting_profit_of_bean_and_co():
    o = Outcome()
    assert o["operating_income.lasting"] == 100  # 90 + 20 - 10
    assert o["profit.own_business.lasting"] == 75
    assert o["profit.lasting"] == 105  # + 30 from the roaster, already after tax
    assert o["profit.reported"] == 67.5  # 90 x 75%, without the roaster, which is not in operating income


@pytest.mark.parametrize("effects, book_value, noa, value", [
    ([("financial_liabilities", "increase")], 680, 760, 970),
    ([("financial_assets", "decrease")], 680, 760, 970),
    ([("noncontrolling_interest", "increase")], 680, 760, 970),
    ([("operating_assets", "decrease")], 680, 740, 990),
    ([("operating_liabilities", "increase")], 680, 740, 990),
    ([("financial_liabilities", "decrease")], 720, 760, 1010),
])
def test_a_correction_of_20(effects, book_value, noa, value):
    o = outcome(finding("correction", 20, *effects))
    assert (o["book_value.safe"], o["noa.safe"]) == (book_value, noa)
    assert o["equity_value.lasting"] == pytest.approx(value)
    assert (o["book_value.reported"], o["noa.reported"]) == (700, 760), "the version before stays"
    assert not o.wrong


def test_one_finding_with_two_effects():
    o = outcome(finding("lower_profit", 2), finding("old_stock", 20, ("operating_assets", "decrease"),
                                                    ("lasting_profit", "decrease", "result:lower_profit")))
    assert o["profit.lasting"] == 103
    assert o["equity_value.lasting"] == pytest.approx(970)


def test_more_shares():
    o = outcome(finding("forgotten_shares", 5, ("share_count", "increase"))
                | {"inputs": {"amount": judged(5, unit="shares millions")}})
    assert o["share_count.safe"] == 25
    assert o["value_per_share.lasting"] == pytest.approx(990 / 25)
    assert o["target_value.safe"] == 1000


def test_target_none_changes_nothing():
    entry = finding("tax_treaty", 20) | {"effects": [{"target": "none", "explanation": "Fits none of the targets"}]}
    assert outcome(entry)["equity_value.lasting"] == Outcome()["equity_value.lasting"]


def test_a_finding_in_shares_cannot_change_the_balance_sheet():
    o = outcome(finding("wrong_unit", 5, ("financial_liabilities", "increase"))
                | {"inputs": {"amount": judged(5, unit="shares millions")}})
    assert "the units don't fit" in o.messages and "book_value.safe" not in o


def test_order_of_the_findings_does_not_matter():
    a = finding("first", 10)
    b = finding("second", 1, ("financial_liabilities", "increase")) | {
        "formula": "first * factor", "inputs": {"first": "result:first", "factor": judged(2)}}
    assert outcome(a, b)["equity_value.lasting"] == outcome(b, a)["equity_value.lasting"] == pytest.approx(970)


def test_an_incomplete_correction_stops_the_valuation():
    """Otherwise the value would look finished although a correction is missing."""
    o = outcome(finding("waiting", 1, ("financial_liabilities", "increase"))
                | {"formula": "x", "inputs": {"x": "result:unknown"}})
    assert "waiting" in " ".join(o.open) and "value_per_share.lasting" not in o


def test_an_item_that_stays_changes_nothing():
    case = without(CASE, "item_warehouse_gain") + [item("warehouse_gain", "keep", "income")]
    assert Outcome(case=case)["operating_income.lasting"] == 110


def test_value_without_each_correction():
    o = outcome(finding("lawsuit", 20, ("financial_liabilities", "increase")))
    assert o["equity_value.lasting"] == pytest.approx(970)
    assert o["without.lawsuit.value_per_share.lasting"] == pytest.approx(990 / 20)
    # the gain stays in: 110 x 75% + 30 = 112.5
    assert o["without.item_warehouse_gain.profit.lasting"] == pytest.approx(112.5)


def test_alternative_input():
    entry = finding("lawsuit", 20, ("financial_liabilities", "increase"), alternative={
        "label": "Higher cost", "reason": "The second court may decide the same", "equally_valid": False,
        "inputs": {"amount": judged(40, unit="USD millions")}})
    o = outcome(entry)
    assert o["alternative.lawsuit.value_per_share.lasting"] == pytest.approx(950 / 20)


def test_replaced_judgement():
    entry = finding("lawsuit", 20, ("financial_liabilities", "increase"))
    changed = replaced([entry], lawsuit={"inputs": {"amount": judged(30, unit="USD millions")}})
    assert outcome(*changed)["equity_value.lasting"] == pytest.approx(960)
