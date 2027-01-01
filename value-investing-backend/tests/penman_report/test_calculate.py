"""T15: the command calculate."""
import json

import pytest

from penman_report import state
from penman_report.__main__ import run_command

from .bean import CASE, EVIDENCE, Outcome, finding, judged, without
from .examples import LAWSUIT, changed


@pytest.fixture
def bean(run, add):
    for entry in EVIDENCE:
        assert add("evidence", entry).status == "ok"
    for entry in CASE + [LAWSUIT]:
        answer = add("decision", entry)
        assert answer.status == "ok", answer.errors
    state.mark_passed(run, "evidence")  # Bean & Co has no five years of reports
    return run


def calculate(run):
    return run_command(["calculate", "--run", f"BEAN/{run.name}"])


def results(run):
    return {r["id"]: r for r in json.loads((run / "results.json").read_text())["entries"]}


def test_complete_run(bean):
    answer = calculate(bean)
    assert answer.status == "ok" and answer.result["still_open"] == []
    assert answer.result["key_results"]["decision.final"] == "invest"
    assert answer.result["key_results"]["value_per_share.lasting"] == "48.50 USD per share"  # (990 - 20) / 20
    lawsuit = results(bean)["lawsuit_x"]
    assert (lawsuit["calculation"], lawsuit["value"], lawsuit["unit"]) == ("50 * 0.4", 20, "USD millions")
    assert lawsuit["inputs"]["probability"]["from"] == "judgement"


def test_twice_gives_the_same_file(bean):
    calculate(bean)
    first = (bean / "results.json").read_bytes()
    calculate(bean)
    assert (bean / "results.json").read_bytes() == first


def test_every_result_leads_back_to_evidence_or_a_judgement(bean):
    calculate(bean)
    found, facts = results(bean), {e["id"] for e in EVIDENCE}

    def follow(name, path=()):
        assert name not in path, "a result must not depend on itself"
        for entry in found[name]["inputs"].values():
            kind, _, source = entry["from"].partition(":")
            if kind == "result":
                follow(source, (*path, name))
            elif kind == "evidence":
                assert source in facts
            else:
                assert kind in ("parameter", "judgement")
    for name in found:
        follow(name)


def test_changing_a_judgement_updates_everything(bean, add):
    calculate(bean)
    before = results(bean)
    entry = changed(LAWSUIT, inputs=LAWSUIT["inputs"] | {"probability": judged(0.60)})
    assert add("decision", entry, "--replace").status == "ok"
    calculate(bean)
    after = results(bean)
    assert after["lawsuit_x"]["value"] == 30
    assert after["equity_value.lasting"]["value"] == pytest.approx(before["equity_value.lasting"]["value"] - 10)
    for name in ("book_value.safe", "reoi.required.safe", "normal.value_per_share", "value_per_share.weighted"):
        assert after[name]["value"] != before[name]["value"]
    assert after["noa.reported"] == before["noa.reported"]


@pytest.mark.parametrize("kinds, there, not_there", [
    ([], "market_value.today", "noa.reported"),
    (["line_type"], "value_per_share.reported", "probability_of_loss.all"),
    (["line_type", "profit_item"], "value_per_share.lasting", "probability_of_loss.all"),
    (["line_type", "profit_item", "scenario"], "probability_of_loss.all", "decision.main"),
])
def test_half_finished_case(kinds, there, not_there):
    o = Outcome(case=[e for e in CASE if e["kind"] in kinds])
    assert there in o and not_there not in o
    assert o.open and not o.wrong


def test_an_error_leaves_no_old_numbers(bean, add):
    calculate(bean)
    assert "decision.final" in results(bean)
    better = next(e for e in CASE if e.get("id") == "better")
    add("decision", better | {"probability_percent": 30}, "--replace")
    answer = calculate(bean)
    assert answer.status == "error" and "110%" in answer.errors[0].message
    assert "decision.final" not in results(bean)


def test_evidence_must_be_checked_first(run, add):
    add("evidence", EVIDENCE[0])
    answer = calculate(run)
    assert answer.status == "error" and "run 'check evidence' first" in answer.errors[0].message


def test_empty_run(run):
    state.mark_passed(run, "evidence")
    answer = calculate(run)
    assert answer.status == "ok" and answer.result["results"] == 0 and answer.result["still_open"]


def test_order_of_the_entries_does_not_change_the_values():
    case = CASE + [finding("lawsuit", 20, ("financial_liabilities", "increase"))]
    a, b = Outcome(case=case), Outcome(EVIDENCE[::-1], case[::-1])
    assert {k: v.value for k, v in a.entries.items()} == pytest.approx({k: v.value for k, v in b.entries.items()})


def test_no_evidence_for_the_price():
    o = Outcome(without(EVIDENCE, "price"))
    assert "share_price" in o.open[0] and o["noa.reported"] == 760
