"""T04: the case format."""
import json
from copy import deepcopy
from typing import get_args

import pytest
from pydantic import TypeAdapter, ValidationError

from penman_report.schemas import Decision, problems

from .examples import DECISIONS, LAWSUIT, changed

DECISION = TypeAdapter(Decision)


def accept(entry):
    return DECISION.validate_json(json.dumps(entry))


def reject(entry):
    with pytest.raises(ValidationError) as error:
        accept(entry)
    return " | ".join(f"{p.where}: {p.message}" for p in problems(error.value))


@pytest.mark.parametrize("kind", DECISIONS)
def test_valid_example(kind):
    assert accept(DECISIONS[kind]).kind == kind


def test_every_kind_has_an_example():
    kinds = {get_args(model.model_fields["kind"].annotation)[0] for model in get_args(get_args(Decision)[0])}
    assert kinds == set(DECISIONS)


def _effect(target):
    return changed(LAWSUIT, effects=[{"target": target, "direction": "increase"}])


@pytest.mark.parametrize("target", [
    "operating_assets", "operating_liabilities", "financial_assets", "financial_liabilities",
    "noncontrolling_interest", "lasting_profit", "share_count",
])
def test_the_seven_targets(target):
    assert accept(_effect(target)).effects[0].target == target


@pytest.mark.parametrize("target", ["debt", "tax_rate", "required_return", "growth", "margin_of_safety", "book_value"])
def test_other_targets_are_rejected(target):
    message = reject(_effect(target))
    assert message.startswith("finding.effects.0.effect.target:") and "financial_liabilities" in message
    assert " | " not in message, "one mistake gives one message"


def test_several_effects():
    effects = [{"target": "operating_assets", "direction": "decrease"},
               {"target": "lasting_profit", "direction": "decrease", "amount": "result:lower_margin"}]
    assert len(accept(changed(LAWSUIT, effects=effects)).effects) == 2


def test_target_none_needs_an_explanation():
    nothing = {"target": "none", "explanation": "Concerns the tax treaty, not the valuation"}
    assert accept(changed(LAWSUIT, effects=[nothing]))
    assert "explanation" in reject(changed(LAWSUIT, effects=[{"target": "none"}]))
    assert "can't be combined" in reject(changed(LAWSUIT, effects=[nothing, LAWSUIT["effects"][0]]))


def test_judgement_needs_a_reason():
    entry = deepcopy(LAWSUIT)
    del entry["inputs"]["probability"]["reason"]
    assert reject(entry) == "finding.inputs.probability.judgement.reason: this field is missing"


@pytest.mark.parametrize("field", ["value_standard", "value_replacement"])
def test_deviation_needs_both_values(field):
    assert f"deviation.{field}: this field is missing" in reject(changed(DECISIONS["deviation"], **{field: None}))


@pytest.mark.parametrize("kind, fields, message", [
    ("line_type", {"type": "stake"}, "ownership_percent is required"),
    ("finding", {"inputs": None}, "formula and inputs belong together"),
    ("finding", {"formula": None, "inputs": None, "effects": []}, "needs a reason"),
    ("finding", {"formula": None, "inputs": None, "reason": "Seen in the notes"}, "an effect needs an amount"),
    ("scenario", {"probability_percent": 12}, "probability_percent"),
    ("scenario", {"probability_reasons": ["Happened once in ten years"]}, "probability_reasons"),
    ("section", {"id": "section_5"}, "must be 'section_4'"),
])
def test_incomplete_decisions(kind, fields, message):
    assert message in reject(changed(DECISIONS[kind], **fields))


def test_finding_in_words_only():
    assert accept(changed(LAWSUIT, formula=None, inputs=None, effects=None, reason="Management may leave in 2027"))
