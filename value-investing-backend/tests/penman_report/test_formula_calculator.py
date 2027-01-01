"""T08: formulas written by the agent."""
import json

import pytest

from penman_report.calculate.formula_calculator import FormulaError, compute, quantity, readable, show, unit_name

from .bean import judged
from .examples import FACT, LAWSUIT, changed


def q(**inputs):
    return {name: quantity(*value) for name, value in inputs.items()}


LAWSUIT_INPUTS = q(max_exposure=(50, "USD millions"), probability=(0.40, "ratio"))


def test_lawsuit():
    result = compute("max_exposure * probability", LAWSUIT_INPUTS)
    assert (result.value, unit_name(result)) == (20, "USD millions")
    assert show("max_exposure * probability", LAWSUIT_INPUTS, result) == "50 * 0.4"


def test_mixed_scales_are_shown_in_one_scale():
    inputs = q(year=(71130, "USD thousands"), quarter=(19, "USD millions"), before=(24886, "USD thousands"))
    result = compute("year + quarter - before", inputs)
    assert show("year + quarter - before", inputs, result) == "71130 + 19000 - 24886"
    assert (result.value, unit_name(result)) == (65244, "USD thousands")


@pytest.mark.parametrize("value, unit, text", [
    (28_360_000, "USD", "28.4 USD millions"), (25_540, "USD thousands", "25.5 USD millions"),
    (10.878, "USD per share", "10.88 USD per share"), (6.215, "USD per share", "6.22 USD per share"),
    (1_234_560, "USD thousands", "1,234.6 USD millions"), (0.4286, "ratio", "42.9%"), (35, "percent", "35.0%"),
])
def test_readable(value, unit, text):
    assert readable(value, unit) == text


@pytest.mark.parametrize("formula, inputs, message", [
    ("max_exposure * (probability", LAWSUIT_INPUTS, "can't be read"),
    ("average(max_exposure, probability)", LAWSUIT_INPUTS, "only + - * /"),
    ("max_exposure ** probability", LAWSUIT_INPUTS, "only + - * /"),
    ("max_exposure.value * probability", LAWSUIT_INPUTS, "only + - * /"),
    ("max_exposure * probability * tax", LAWSUIT_INPUTS, "'tax' is not in the inputs; available: max_exposure, prob"),
    ("max_exposure", LAWSUIT_INPUTS, "the input 'probability' is not used"),
    ("max_exposure * probability * 0.75", LAWSUIT_INPUTS, "the number 0.75 is typed into the formula"),
    ("max_exposure + probability", LAWSUIT_INPUTS, "the units don't fit: USD and a plain number"),
    ("max_exposure * max_exposure * probability", LAWSUIT_INPUTS, "the units don't fit: the result would be in USD^2"),
    ("a + b", q(a=(1, "USD"), b=(1, "EUR")), "the units don't fit: USD and EUR"),
    ("max_exposure * probability", q(max_exposure=(50, "USD"), probability=(1.4, "ratio")), "between 0 and 1"),
    ("max_exposure / probability", LAWSUIT_INPUTS, "the result is higher than 'max_exposure'"),
    ("a / b", q(a=(1, "USD"), b=(0, "ratio")), "divides by zero"),
])
def test_rejected_with_its_own_message(formula, inputs, message):
    with pytest.raises(FormulaError) as error:
        compute(formula, inputs)
    assert message in str(error.value)


@pytest.mark.parametrize("formula, inputs, value, unit", [
    ("sales * (1 - cost_share)", q(sales=(100, "USD millions"), cost_share=(20, "percent")), 80, "USD millions"),
    ("a + b", q(a=(1, "USD billions"), b=(500, "USD millions")), 1.5, "USD billions"),
    ("value / shares", q(value=(990, "USD millions"), shares=(20000, "shares thousands")), 49.5, "USD per share"),
    ("price * shares", q(price=(6, "USD per share"), shares=(18, "shares millions")), 108, "USD millions"),
    ("a / b", q(a=(50, "USD millions"), b=(200, "USD millions")), 0.25, "ratio"),
    ("-a", q(a=(5, "USD")), -5, "USD"),
])
def test_units_are_calculated(formula, inputs, value, unit):
    result = compute(formula, inputs)
    assert result.value == pytest.approx(value) and unit_name(result) == unit


def test_a_wrong_formula_is_never_saved(run, add):
    add("evidence", FACT)
    answer = add("decision", changed(LAWSUIT, formula="max_exposure / probability"))
    assert answer.status == "error" and "higher than" in answer.errors[0].message
    assert json.loads((run / "case.json").read_text())["entries"] == []


def test_a_wrong_alternative_is_never_saved(add):
    add("evidence", FACT)
    alternative = {"label": "Settlement", "reason": "Both sides are talking", "equally_valid": True,
                   "inputs": {"probability": judged(1.5)}}
    answer = add("decision", changed(LAWSUIT, alternative=alternative))
    assert answer.errors[0].where == "lawsuit_x: alternative"
