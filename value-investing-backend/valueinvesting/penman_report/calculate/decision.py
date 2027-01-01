"""Section 7: invest, watch or pass. We invest only if price, risk and information all fit."""
from ..schemas import CaseFile, ResultInput
from .book import PARAMETERS, Book, Missing

MAX_PROBABILITY_OF_LOSS = 0.30
CAUTIOUS_FIRST = ["pass", "watch", "invest"]
CAUTIOUS_CASES = {"run_rate", "stress"}  # with medium information risk, the margin must hold here as well
RULE = ("invest if the margin of safety is at least 50%, the probability of loss at most 30% without a threat to "
        "survival, and the information risk low (or medium, if the margin also holds in the cautious scenarios); "
        "pass if the information risk is high or the conditions can't be met in a foreseeable time; otherwise watch")


def decide(margin: float | None, loss: float, survival: bool, information: str, margin_in_cautious_cases: bool,
           can_still_be_met: bool = True) -> str:
    tiny = 1e-9
    price_fits = margin is not None and margin >= PARAMETERS["margin_of_safety"][0] - tiny
    risk_fits = loss <= MAX_PROBABILITY_OF_LOSS + tiny and survival
    information_fits = information == "low" or (information == "medium" and margin_in_cautious_cases)
    if information == "high":
        return "pass"
    if price_fits and risk_fits and information_fits:
        return "invest"
    return "watch" if can_still_be_met else "pass"


def most_cautious(decisions: list[str]) -> str:
    return min(decisions, key=CAUTIOUS_FIRST.index)


def decision(book: Book, case: CaseFile) -> None:
    found = [e for e in case.entries if e.kind == "scenario"]
    risk = next((e for e in case.entries if e.kind == "information_risk"), None)
    verdict = next((e for e in case.entries if e.kind == "verdict"), None)
    if not found:
        raise Missing("there are no scenarios")
    if risk is None:
        raise Missing("the information risk isn't rated")
    loss = book.value("probability_of_loss.all")
    value = book.value("value_per_share.lasting")
    margin = book.value("margin_of_safety.lasting") if value > 0 else None
    target = book.value("value_per_share.required")
    cautious = [s for s in found if s.case in CAUTIOUS_CASES]
    holds = bool(cautious) and all(book.value(f"{s.id}.value_per_share") >= target * (1 - 1e-9) for s in cautious)
    threatened = [s.name for s in found if s.survival == "at_risk"]
    possible = verdict.can_still_be_met if verdict else True

    def given(value, label, source="judgement", reason=None):
        return ResultInput(value=value, label=label, reason=reason, **{"from": source})

    inputs = {
        "margin_of_safety": given("none, the value is not above zero", "Margin of safety on lasting profit",
                                  "result:value_per_share.lasting") if margin is None
        else given(margin, "Margin of safety on lasting profit", "result:margin_of_safety.lasting"),
        "probability_of_loss": given(loss, "Probability of loss", "result:probability_of_loss.all"),
        "survival": given("threatened" if threatened else "no threat", "Survival in the scenarios",
                          reason=f"At risk in: {', '.join(threatened)}" if threatened else "No scenario is rated at risk"),
        "information_risk": given(risk.rating, "Information risk", reason=risk.reason),
        "cautious_scenarios": given("hold" if holds else "don't hold", "Margin of safety in the cautious scenarios",
                                    reason="Scenarios of the kind run rate and stress"),
        "can_still_be_met": given("yes" if possible else "no", "Conditions could be met in a foreseeable time",
                                  reason="; ".join(verdict.would_change_decision) if verdict else "No verdict yet"),
    }
    book.text("decision.main", "Decision with our main treatment", RULE,
              decide(margin, loss, not threatened, risk.rating, holds, possible), "decision", inputs)
