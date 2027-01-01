"""T05: the formats of results, review and command answers."""
import json

import pytest
from pydantic import ValidationError

from penman_report.__main__ import run_command
from penman_report.schemas import CommandAnswer, Result, ReviewFinding

from .examples import RESULT, REVIEW, changed


def test_valid_result_and_review():
    assert Result.model_validate_json(json.dumps(RESULT)).value == 20
    assert ReviewFinding.model_validate_json(json.dumps(REVIEW)).outcome == "overturned"


@pytest.mark.parametrize("field", ["formula", "calculation", "inputs", "unit", "label"])
def test_result_must_be_complete(field):
    with pytest.raises(ValidationError, match=field):
        Result.model_validate_json(json.dumps(changed(RESULT, **{field: None})))


def test_result_needs_at_least_one_input():
    with pytest.raises(ValidationError, match="inputs"):
        Result.model_validate_json(json.dumps(changed(RESULT, inputs={})))


def test_judgement_in_a_result_keeps_its_reason():
    value = {"value": 0.4, "label": "Share we expect to be paid", "from": "judgement"}
    with pytest.raises(ValidationError, match="needs its reason"):
        Result.model_validate_json(json.dumps(changed(RESULT, inputs={"probability": value})))


def test_review_has_at_most_two_rounds():
    with pytest.raises(ValidationError, match="round"):
        ReviewFinding.model_validate_json(json.dumps(changed(REVIEW, round=3)))


@pytest.mark.parametrize("arguments, status", [
    (["new", "BEAN"], "ok"),
    (["new", "../BEAN"], "error"),
    (["new", "BEAN", "--date", "tomorrow"], "error"),
    (["status", "--run", "BEAN/unknown"], "error"),
    (["unknown"], "error"),
    ([], "error"),
])
def test_every_command_gives_the_same_kind_of_answer(arguments, status):
    answer = run_command(arguments)
    assert isinstance(answer, CommandAnswer)
    assert set(answer.model_dump()) == {"status", "result", "errors", "next_step"}
    assert answer.status == status and bool(answer.errors) == (status == "error")


def test_an_error_needs_a_message():
    with pytest.raises(ValidationError, match="at least one problem"):
        CommandAnswer(status="error", result={}, errors=[], next_step="x")
