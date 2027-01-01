"""T19: the case check, with the real case of GDEV."""
import json
from copy import deepcopy

import pytest

from penman_report import state
from penman_report.__main__ import run_command
from penman_report.calculate.run import calculate
from penman_report.checks.case import check
from penman_report.files import PenmanError
from penman_report.schemas import CaseFile, EvidenceFile

from .test_gdev_v3 import load

GDEV = load("case")
EVIDENCE = EvidenceFile.model_validate_json(json.dumps({"entries": load("evidence")}))


def messages(entries):
    case = CaseFile.model_validate_json(json.dumps({"entries": entries}))
    try:
        check(EVIDENCE, case, calculate(EVIDENCE, case)[0])
    except PenmanError as error:
        return [f"{p.where}: {p.message}" for p in error.problems]
    return []


def broken(entry_id, change):
    """A copy of the case in which one entry is changed; change returns None to remove it."""
    entries = []
    for entry in deepcopy(GDEV):
        entry = change(entry) if entry["id"] == entry_id else entry
        entries += [entry] if entry else []
    return entries


def remove(entry):
    return None


def test_gdev_passes():
    assert messages(GDEV) == []


def _not_connected(entry):
    return entry | {"uses": [], "passes_on": []}


def _no_evidence(entry):
    del entry["inputs"]["average_share"]["evidence"]
    return entry


@pytest.mark.parametrize("entry_id, change, message", [
    ("section_5", _not_connected, "section_5: isn't connected: it uses nothing and passes nothing on"),
    ("verdict", remove, "verdict: the central question isn't answered: the verdict is missing"),
    ("low_advertising", _no_evidence, "low_advertising: average_share: this judgement has no evidence"),
    ("type_receivables", remove, "calculation: these lines of the balance sheet have no type: receivables"),
    ("scenario_upside", remove, "scenarios: a scenario is missing: an upside case (case 'upside')"),
    ("storyline", remove, "storyline: the central question is missing"),
    ("section_6", remove, "section_6: this section isn't finished: its entry is missing"),
    ("section_6", lambda e: e | {"uses": ["result:unknown"]}, "section_6: uses 'result:unknown', which doesn't exist"),
    ("driver_profit_margin", remove, "drivers: not tested: profit_margin"),
    ("information_risk", remove, "calculation: the information risk isn't rated"),
])
def test_broken_copies_fail_with_the_right_message(entry_id, change, message):
    assert message in messages(broken(entry_id, change))


def test_one_mistake_gives_one_message():
    assert len(messages(broken("section_5", _not_connected))) == 1
    assert len(messages(broken("low_advertising", _no_evidence))) == 1


def test_old_results_are_noticed(run, add):
    """A decision was changed, but not calculated again."""
    for name, what in (("evidence", "evidence"), ("case", "decision")):
        (run / f"{name}.json").write_text(json.dumps({"entries": load(name)}))
    state.mark_passed(run, "evidence")
    name = f"BEAN/{run.name}"
    assert "run calculate again" in run_command(["check", "case", "--run", name]).errors[0].message
    run_command(["calculate", "--run", name])
    assert run_command(["check", "case", "--run", name]).status == "ok"
    advertising = next(e for e in deepcopy(GDEV) if e["id"] == "low_advertising")
    advertising["inputs"]["average_share"]["judgement"] = 48
    assert add("decision", advertising, "--replace").status == "ok"
    assert "run calculate again" in run_command(["check", "case", "--run", name]).errors[0].message
