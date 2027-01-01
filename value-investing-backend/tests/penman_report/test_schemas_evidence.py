"""T03: the evidence format."""
import json

import pytest
from pydantic import TypeAdapter, ValidationError

from penman_report.schemas import Evidence, EvidenceFile, problems

from .examples import CLAIM, COMPANY, FACT, GAP, SOURCE, changed

EVIDENCE = TypeAdapter(Evidence)


def accept(entry):
    return EVIDENCE.validate_json(json.dumps(entry))


def reject(entry):
    """The messages of a rejected entry, as 'field: message'."""
    with pytest.raises(ValidationError) as error:
        accept(entry)
    return [f"{p.where}: {p.message}" for p in problems(error.value)]


@pytest.mark.parametrize("entry", [FACT, CLAIM, COMPANY, GAP])
def test_valid_entries(entry):
    assert accept(entry).kind == entry["kind"]


def test_missing_source():
    assert reject(changed(FACT, source=None)) == ["fact.source: this field is missing"]


def test_unknown_field():
    assert reject(changed(FACT, comment="x")) == ["fact.comment: unknown field"]


def test_wrong_type():
    messages = reject(changed(FACT, value="50"))
    assert len(messages) == 1 and messages[0].startswith("fact.value:")


@pytest.mark.parametrize("fields, message", [
    ({"unit": None}, "value and unit belong together"),
    ({"unit": "dollars"}, "unknown unit 'dollars'"),
    ({"value": None, "unit": None}, "give a value or a text"),
    ({"location": {}}, "at least one of page, section, note or field"),
    ({"source": changed(SOURCE, document=None)}, "give a url or a document"),
    ({"source": changed(SOURCE, type="short_seller")}, "are claims, not facts"),
    ({"period": {"start": "2026-01-01", "end": "2025-12-31"}}, "start must be before end"),
    ({"line": {"statement": "balance_sheet"}}, "side is required for the balance sheet"),
])
def test_incomplete_facts(fields, message):
    assert any(message in m for m in reject(changed(FACT, **fields)))


def test_infinite_numbers_are_rejected():
    with pytest.raises(ValidationError):
        EVIDENCE.validate_json(json.dumps(FACT).replace('"value": 50', '"value": Infinity'))


def test_same_id_twice_in_a_file():
    with pytest.raises(ValidationError, match="used twice"):
        EvidenceFile.model_validate_json(json.dumps({"entries": [FACT, FACT]}))
