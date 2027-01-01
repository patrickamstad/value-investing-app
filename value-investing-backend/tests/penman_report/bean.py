"""
Bean & Co, the worked example of the procedure (Step 4.2.1), in USD millions: coffee shops and a bakery, 30% of a
roaster and 10% of a listed cup maker. NOA 760, book value 700, lasting profit 105, ReOI 29, value 990.
Price and number of shares are added here: USD 20 and 20 million shares.
"""
import json
from copy import deepcopy

from penman_report.calculate.book import Book
from penman_report.calculate.run import calculate
from penman_report.schemas import CaseFile, EvidenceFile

from .examples import ANSWER, FACT, changed


def fact(name, value, unit="USD millions", concept=None, side=None, start=None, end="2025-12-31", source="filing"):
    entry = changed(FACT, id=name, label=name.replace("_", " ").capitalize(), value=value, unit=unit, concept=concept,
                    period={"end": end} | ({"start": start} if start else {}))
    entry["source"] = entry["source"] | {"type": source}
    if side:
        entry["line"] = {"statement": "balance_sheet", "side": side}
    return entry


def year(name, value, concept=None, **other):
    return fact(name, value, concept=concept, start="2025-01-01", **other)


EVIDENCE = [
    fact("shops", 700, side="asset"), fact("roaster", 260, side="asset"), fact("cup_maker", 200, side="asset"),
    fact("suppliers", 200, side="liability"), fact("loan", 200, side="liability"),
    fact("bakery_owners", 60, side="equity", concept="noncontrolling_interest"),
    fact("shareholders", 700, side="equity"),
    year("operating_income_2025", 90, "operating_income"), year("lawsuit_cost", 20), year("warehouse_gain", 10),
    year("roaster_income", 30), year("sales_2025", 1000, "sales"),
    fact("price", 20, "USD per share", "share_price"), fact("shares", 20, "shares millions", "share_count"),
    fact("note_17_exposure", 50),
]


def line(name, kind, **other):
    return {"kind": "line_type", "id": f"type_{name}", "line": f"evidence:{name}", "type": kind, **other}


def item(name, treatment, nature, **other):
    return {"kind": "profit_item", "id": f"item_{name}", "line": f"evidence:{name}", "treatment": treatment,
            "nature": nature, "reason": "As in the worked example of the procedure", **other}


SHEET = [
    line("shops", "operating"), line("roaster", "stake", ownership_percent=30),
    line("cup_maker", "stake", ownership_percent=10), line("suppliers", "operating"), line("loan", "financial"),
    line("bakery_owners", "noncontrolling_interest"),
]
PROFIT = [
    item("lawsuit_cost", "remove", "expense"), item("warehouse_gain", "remove", "income"),
    item("roaster_income", "add", "income", after_tax=True),
]


def judged(value, label="Our assumption", unit="ratio"):
    return {"judgement": value, "label": label, "reason": "Assumed for this test", "unit": unit}


def finding(name, amount, *effects, **other):
    """A finding with a fixed amount. effects: pairs such as ('financial_liabilities', 'increase')."""
    return {"kind": "finding", "id": name, "label": name, "question": "Is something missing?", "formula": "amount",
            "inputs": {"amount": judged(amount, unit="USD millions")},
            "effects": [{"target": t, "direction": d, **({"amount": a[0]} if a else {})} for t, d, *a in effects],
            **other}


def driver(name, scores, values, **other):
    answers = [ANSWER | {"score": score} for score in scores]
    return {"kind": "driver", "id": f"driver_{name}", "driver": name,
            **dict(zip(["historical_stability", "validity_of_history", "visibility", "control"], answers)),
            "values": values, **other}


def scenario(name, case, profit, probability, survival="no_concern", **other):
    return {"kind": "scenario", "id": name, "name": name.capitalize(), "case": case, "story": "A story for this test",
            "formula": "profit", "inputs": {"profit": judged(profit, unit="USD millions")},
            "probability_percent": probability, "probability_reasons": ["First reason here", "Second reason here"],
            "survival": survival, **other}


SCENARIOS = [
    scenario("crisis", "severe", 20, 10), scenario("weak", "stress", 90, 20), scenario("normal", "base", 105, 50),
    scenario("better", "upside", 120, 20),
]
RISK = {"kind": "information_risk", "rating": "low", "reason": "Clean audit for ten years",
        "points": [{"group": "numbers_may_mislead", "finding": "Same auditor for ten years", "concern": "none"}]}
DRIVERS = [
    driver("sales", ["good"] * 4, {"today": "evidence:sales_2025", "lower": judged(800, unit="USD millions")}),
    driver("profit_margin", ["good", "good", "partly", "weak"], {"today": judged(0.075), "low": judged(0.05)}),
]
CASE = SHEET + PROFIT + DRIVERS + SCENARIOS + [RISK]


def files(evidence, case):
    return (EvidenceFile.model_validate_json(json.dumps({"entries": evidence})),
            CaseFile.model_validate_json(json.dumps({"entries": case})))


def book(evidence=EVIDENCE):
    return Book(files(evidence, [])[0])


class Outcome:
    """Results by id, plus what is open and wrong."""

    def __init__(self, evidence=EVIDENCE, case=CASE):
        found, self.open, self.wrong = calculate(*files(evidence, case))
        self.entries = {r.id: r for r in found.entries}

    def __getitem__(self, name):
        return self.entries[name].value

    def __contains__(self, name):
        return name in self.entries

    @property
    def messages(self):
        return " | ".join(f"{p.where}: {p.message}" for p in self.wrong)


def without(entries, *ids):
    return [e for e in entries if e.get("id") not in ids]


def replaced(entries, **by_id):
    """Entries with some fields changed: replaced(EVIDENCE, loan={'value': 300})"""
    return [deepcopy(e) | by_id.get(e.get("id"), {}) for e in entries]
