"""T14: invest, watch or pass."""
import pytest

from penman_report.calculate.decision import decide, most_cautious

from .bean import CASE, EVIDENCE, RISK, Outcome, finding, judged, replaced, without

GOOD = dict(margin=0.50, loss=0.30, survival=True, information="low", margin_in_cautious_cases=False)


@pytest.mark.parametrize("changes, expected", [
    ({}, "invest"),
    ({"margin": 0.499}, "watch"),
    ({"margin": None}, "watch"),
    ({"loss": 0.31}, "watch"),
    ({"survival": False}, "watch"),
    ({"information": "medium"}, "watch"),
    ({"information": "medium", "margin_in_cautious_cases": True}, "invest"),
    ({"information": "high", "margin_in_cautious_cases": True}, "pass"),
    ({"margin": 0.2, "can_still_be_met": False}, "pass"),
    ({"can_still_be_met": False}, "invest"),
])
def test_rules(changes, expected):
    assert decide(**GOOD | changes) == expected


def test_most_cautious():
    assert most_cautious(["invest", "watch"]) == "watch"
    assert most_cautious(["watch", "pass", "invest"]) == "pass"


def test_bean_and_co():
    o = Outcome()
    assert (o["decision.main"], o["decision.final"]) == ("invest", "invest")
    assert o["probability_of_loss.all"] == pytest.approx(0.10)


def _with_risk(rating):
    return [e for e in CASE if e is not RISK] + [RISK | {"rating": rating}]


@pytest.mark.parametrize("case, expected", [
    (replaced(CASE, crisis={"survival": "at_risk"}), "watch"),
    (_with_risk("high"), "pass"),
    (_with_risk("medium"), "invest"),  # the stress scenario still has the margin: value 840 against 800 needed
    (replaced(_with_risk("medium"), weak={"inputs": {"profit": judged(80, unit="USD millions")}}), "watch"),
])
def test_survival_and_information_risk(case, expected):
    assert Outcome(case=case)["decision.final"] == expected


def _two_treatments(equally_valid):
    """Without the lawsuit the margin is fine; a cost of 300 brings the value to 690 and the margin to 42%."""
    return Outcome(case=CASE + [finding("lawsuit", 20, ("financial_liabilities", "increase"), alternative={
        "label": "Full cost", "reason": "The law allows both readings", "equally_valid": equally_valid,
        "inputs": {"amount": judged(300, unit="USD millions")}})])


def test_the_more_cautious_treatment_counts():
    o = _two_treatments(equally_valid=True)
    assert (o["decision.main"], o["alternative.lawsuit.decision.main"]) == ("invest", "watch")
    assert o["decision.final"] == "watch"


def test_an_alternative_we_reject_is_only_shown():
    o = _two_treatments(equally_valid=False)
    assert o["alternative.lawsuit.decision.main"] == "watch" and o["decision.final"] == "invest"


@pytest.mark.parametrize("removed, message", [
    ("information_risk", "information risk isn't rated"), ("scenarios", "there are no scenarios")])
def test_no_decision_before_everything_is_there(removed, message):
    kind = {"information_risk": "information_risk", "scenarios": "scenario"}[removed]
    o = Outcome(EVIDENCE, [e for e in CASE if e["kind"] != kind])
    assert message in o.open[0] and "decision.main" not in o
