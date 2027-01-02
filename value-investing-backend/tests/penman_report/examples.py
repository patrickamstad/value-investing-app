"""One valid example per format. Tests copy an example and break one thing."""
from copy import deepcopy

SOURCE = {"type": "filing", "title": "Annual report 2025", "published": "2026-03-20", "document": "20f-2025.pdf"}

FACT = {
    "kind": "fact", "id": "note_17_exposure", "label": "Maximum cost of the lawsuit", "value": 50,
    "unit": "USD millions", "source": SOURCE, "location": {"page": 84, "note": "Note 17"},
    "period": {"end": "2025-12-31"}, "reliability": "high",
}
CLAIM = {
    "kind": "claim", "id": "short_seller_sales", "label": "Sales may be overstated",
    "text": "A short seller says that a third of the sales can't be confirmed",
    "source": {"type": "short_seller", "title": "Report on Bean & Co", "published": "2026-06-01",
               "url": "https://example.com/report"},
    "location": {"section": "Summary"}, "period": {"end": "2026-06-01"}, "reliability": "low",
}
COMPANY = {
    "kind": "company", "name": "Bean & Co", "type": "operating", "exchange": "NYSE", "reporting_currency": "USD",
    "price_currency": "USD", "accounting_standard": "US GAAP", "language": "English", "fiscal_year_end": "12-31",
    "reporting_frequency": "quarterly",
}

GAP = {"kind": "gap", "id": "report_2021", "report": "Annual report 2021", "period_end": "2021-12-31",
       "reason": "Not on the company's website, and the user doesn't have it"}

# The example in plan.md, word for word, plus its kind.
LAWSUIT = {
    "kind": "finding", "id": "lawsuit_x", "label": "Expected cost of the lawsuit",
    "question": "Is a liability missing from the balance sheet?", "formula": "max_exposure * probability",
    "inputs": {
        "max_exposure": "evidence:note_17_exposure",
        "probability": {"judgement": 0.40, "label": "Share we expect to be paid",
                        "reason": "First court decided against the company"},
    },
    "effects": [{"target": "financial_liabilities", "direction": "increase"}],
}
ANSWER = {"score": "good", "reason": "Moved by less than 5% in ten years"}
DECISIONS = {
    "line_type": {"kind": "line_type", "id": "type_prepayments", "line": "evidence:prepayments", "type": "operating"},
    "operating_income": {"kind": "operating_income", "add": ["evidence:sales_2025"], "subtract": ["evidence:costs_2025"],
                         "left_out": {"evidence:interest_2025": "Interest is a cost of financing"},
                         "reason": "The company reports only sales, costs and interest"},
    "profit_item": {"kind": "profit_item", "id": "warehouse_gain", "line": "evidence:warehouse_gain",
                    "treatment": "remove", "nature": "income", "reason": "A warehouse can be sold only once"},
    "finding": LAWSUIT,
    "driver": {"kind": "driver", "id": "driver_sales", "driver": "sales", "historical_stability": ANSWER,
               "validity_of_history": ANSWER, "visibility": ANSWER, "control": ANSWER,
               "values": {"latest_year": "evidence:revenue_2025"}},
    "scenario": {"kind": "scenario", "id": "scenario_severe", "name": "Severe", "case": "severe",
                 "story": "Two large customers leave and prices fall", "formula": "sales * margin",
                 "inputs": {"sales": "evidence:revenue_2025",
                            "margin": {"judgement": 0.02, "label": "Margin after tax",
                                       "reason": "As in the worst year, 2020"}},
                 "probability_percent": 10, "survival": "no_concern",
                 "probability_reasons": ["Happened once in the last ten years", "Peers lost 15% in 2020"]},
    "information_risk": {"kind": "information_risk", "rating": "low", "reason": "Clean audit, no short-seller report",
                         "points": [{"group": "numbers_may_mislead", "finding": "Same auditor for ten years",
                                     "concern": "none"}]},
    "storyline": {"kind": "storyline", "central_question": "Can the margin last?", "current_answer": "Probably"},
    "section": {"kind": "section", "id": "section_4", "section": 4, "uses": ["result:noa.reported", "lawsuit_x"],
                "finding": "The book value is 20 too high", "changes_answer": "The margin of safety gets smaller",
                "passes_on": ["Safe book value"]},
    "deviation": {"kind": "deviation", "id": "average_profit", "standard": "Last twelve months",
                  "replacement": "Average of three years", "reason": "The profit changes a lot from year to year",
                  "value_standard": "result:profit.ttm", "value_replacement": "result:profit.average"},
    "verdict": {"kind": "verdict", "answer_to_central_question": "The margin should last, but not grow",
                "would_change_decision": ["Price below USD 5"], "can_still_be_met": True},
}
RESULT = {
    "id": "lawsuit_x", "label": "Expected cost of the lawsuit", "formula": "max_exposure * probability",
    "calculation": "50 * 0.40", "value": 20, "unit": "USD millions",
    "inputs": {
        "max_exposure": {"value": 50, "label": "Maximum cost of the lawsuit", "from": "evidence:note_17_exposure"},
        "probability": {"value": 0.40, "label": "Share we expect to be paid", "from": "judgement",
                        "reason": "First court decided against the company"},
    },
}
REVIEW = {"id": "review_lawsuit", "about": "lawsuit_x", "round": 1, "question": "Is 40% too low?",
          "objection": "The second court has confirmed the first decision", "outcome": "overturned"}


def changed(example, **fields):
    """A copy with other fields. None removes a field."""
    copy = deepcopy(example) | fields
    return {key: value for key, value in copy.items() if value is not None}
