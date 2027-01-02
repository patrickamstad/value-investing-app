"""Companies that report no operating income, such as ExxonMobil: the agent chooses the lines, the code adds them up."""
import pytest

from penman_report.calculate.run import questions

from .bean import CASE, EVIDENCE, Outcome, fact, files, without, year

# Sales 1000, costs 920 including interest 10: operating income 90, the same as in the worked example
LINES = [year("sales_lines", 1000, "revenue"), year("all_costs", 920, "costs"), year("interest", 10, "interest_expense")]
OWN = [*without(EVIDENCE, "operating_income_2025"), *LINES]
DECISION = {"kind": "operating_income", "add": ["evidence:sales_lines", "evidence:interest"], "subtract": ["evidence:all_costs"],
            "reason": "Interest is a cost of financing, so it is taken out of the costs"}


def test_same_result_as_reported():
    outcome = Outcome(OWN, [*CASE, DECISION])
    assert outcome.wrong == [] and outcome["operating_income.reported"] == 90
    assert outcome.entries["operating_income.reported"].calculation == "1000 + 10 - 920"
    assert outcome["value_per_share.lasting"] == Outcome()["value_per_share.lasting"]
    assert outcome["operating_income.year_2025_12"] == 90


def test_without_the_decision_the_agent_is_asked():
    outcome = Outcome(OWN)
    assert "value_per_share.lasting" not in outcome
    [message] = [m for m in outcome.open if "operating income" in m]
    assert "add the decision 'operating_income'" in message and "sales_lines" in message


def test_a_data_provider_is_not_enough():
    """EODHD has a figure for ExxonMobil, but nobody can see what it contains."""
    provider = year("provider", 75, "operating_income", source="data_provider")
    assert "operating_income.reported" not in Outcome([*OWN, provider])
    assert Outcome([*OWN, provider], [*CASE, DECISION])["operating_income.reported"] == 90


@pytest.mark.parametrize("theirs, asks", [(75, True), (89, False), (90, False)])
def test_a_difference_to_eodhd_is_a_question_not_an_error(theirs, asks):
    """EODHD isn't the truth. A difference above 5% is shown, and our figure stays."""
    evidence, case = [*OWN, year("provider", theirs, "operating_income", source="data_provider")], [*CASE, DECISION]
    assert questions(*files(evidence, case)) == (["2025: our lines give 90 million, EODHD says 75 million"] if asks else [])
    assert Outcome(evidence, case)["operating_income.reported"] == 90 and Outcome(evidence, case).wrong == []


def test_an_old_figure_of_the_segments_is_not_enough():
    """Deere: a figure with this name exists only for earlier years."""
    old = fact("segments", 75, concept="operating_income", start="2023-01-01", end="2023-12-31")
    assert Outcome([*OWN, old], [*CASE, DECISION])["operating_income.reported"] == 90


def test_not_allowed_if_the_company_reports_it():
    outcome = Outcome([*EVIDENCE, *LINES], [*CASE, DECISION])
    assert "correct it with a profit_item instead" in outcome.messages


def test_last_twelve_months():
    """Each line: year 2025 + nine months 2026 - nine months 2025."""
    def nine_months(name, now, before, concept):
        return [fact(f"{name}_now", now, concept=concept, start="2026-01-01", end="2026-09-30"),
                fact(f"{name}_before", before, concept=concept, start="2025-01-01", end="2025-09-30")]
    more = nine_months("sales", 800, 700, "revenue") + nine_months("costs", 700, 690, "costs")
    interest = nine_months("interest", 8, 7, "interest_expense")
    assert Outcome([*OWN, *more, *interest], [*CASE, DECISION])["operating_income.reported"] == (1100 + 11 - 930)
    assert "the lines end at different times" in Outcome([*OWN, *more], [*CASE, DECISION]).messages


@pytest.mark.parametrize("change, message", [
    ({"subtract": ["evidence:sales_lines"]}, "evidence:sales_lines is used twice"), ({"reason": ""}, "reason")])
def test_wrong_decisions(add, change, message):
    answer = add("decision", DECISION | change)
    assert answer.status == "error" and message in f"{answer.errors[0].where} {answer.errors[0].message}"
