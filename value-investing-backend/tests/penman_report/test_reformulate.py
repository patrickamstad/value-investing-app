"""T09: the reformulated balance sheet."""
import pytest

from .bean import CASE, EVIDENCE, SHEET, Outcome, fact, line, replaced, without


def test_bean_and_co():
    o = Outcome()
    assert (o["noa.reported"], o["nfo.reported"]) == (760, 0)
    assert (o["noncontrolling_interest.reported"], o["book_value.reported"]) == (60, 700)
    assert not o.wrong


def test_stakes_by_size():
    """30% of the roaster belongs to the business, 10% of the cup maker is spare money, over 50% is the business."""
    o = Outcome()
    assert (o["operating_assets.reported"], o["financial_assets.reported"]) == (960, 200)
    for percent, financial in ((19.9, 200), (20, 0), (50, 0), (80, 0)):
        case = replaced(CASE, type_cup_maker={"ownership_percent": percent})
        assert Outcome(case=case)["financial_assets.reported"] == financial


def test_cash_is_split():
    evidence = replaced(EVIDENCE, shops={"value": 600}) + [fact("cash", 100, side="asset")]
    o = Outcome(evidence, CASE + [line("cash", "cash")])
    assert (o["cash.financial"], o["cash.operating"]) == (80, 20)
    assert (o["noa.reported"], o["nfo.reported"], o["book_value.reported"]) == (680, -80, 700)


def test_line_without_a_type():
    o = Outcome(case=without(CASE, "type_loan"))
    assert o.open == ["these lines of the balance sheet have no type: loan"]
    assert "noa.reported" not in o


def test_noncontrolling_interest_without_a_type():
    assert "bakery_owners" in Outcome(case=without(CASE, "type_bakery_owners")).open[0]


def test_line_used_twice():
    o = Outcome(case=CASE + [line("loan", "operating") | {"id": "type_loan_again"}])
    assert "the line 'loan' is used twice" in o.messages


@pytest.mark.parametrize("evidence", [without(EVIDENCE, "roaster"), replaced(EVIDENCE, shareholders={"value": 710})])
def test_total_must_match_the_filing(evidence):
    assert "NOA - NFO - NCI gives" in Outcome(evidence).messages


def test_rounding_in_the_filing_is_accepted():
    assert not Outcome(replaced(EVIDENCE, shareholders={"value": 700.4})).wrong


def test_newest_balance_sheet_and_types_by_concept():
    """Older balance sheets are ignored. A type decided for last year's line also counts for this year's."""
    old = [e | {"id": e["id"] + "_2024", "concept": e["id"], "period": {"end": "2024-12-31"}, "value": e["value"] / 2}
           for e in EVIDENCE if "line" in e and e["id"] in ("shops", "loan")]
    new = [e | ({"concept": e["id"]} if e["id"] in ("shops", "loan") else {}) for e in EVIDENCE]
    types = [d | {"line": d["line"] + "_2024"} if d["id"] in ("type_shops", "type_loan") else d for d in SHEET]
    o = Outcome(new + old, types)
    assert o["noa.reported"] == 760


def test_different_scales_are_added_correctly():
    evidence = replaced(EVIDENCE, loan={"value": 200_000, "unit": "USD thousands"}, roaster={"value": 0.26, "unit": "USD billions"})
    assert Outcome(evidence)["book_value.reported"] == pytest.approx(700)
