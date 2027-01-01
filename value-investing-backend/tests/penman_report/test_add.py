"""T07: add entries through commands."""
import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from penman_report import files
from penman_report.__main__ import run_command

from .examples import CLAIM, COMPANY, DECISIONS, FACT, LAWSUIT, REVIEW, changed


def entries(run, file):
    return json.loads((run / file).read_text())["entries"]


def messages(answer):
    return " | ".join(f"{p.where}: {p.message}" for p in answer.errors)


def test_valid_entries_are_saved(run, add):
    for entry in (FACT, CLAIM, COMPANY):
        assert add("evidence", entry).status == "ok"
    assert add("decision", LAWSUIT).result == {"saved": "lawsuit_x", "replaced": False}
    assert add("review", REVIEW).status == "ok"
    assert [e["id"] for e in entries(run, "evidence.json")] == ["note_17_exposure", "short_seller_sales", "company"]
    assert entries(run, "case.json")[0]["inputs"] == LAWSUIT["inputs"] | {
        "probability": LAWSUIT["inputs"]["probability"] | {"unit": "ratio", "evidence": []}}
    assert len(entries(run, "review.json")) == 1


@pytest.mark.parametrize("entry", [
    "no json", "[]", changed(LAWSUIT, formula=None), changed(LAWSUIT, comment="x"), changed(LAWSUIT, id="Lawsuit X"),
    changed(LAWSUIT, kind="opinion"),
])
def test_an_invalid_entry_changes_nothing(run, add, entry):
    add("evidence", FACT)
    add("decision", DECISIONS["storyline"])
    before = (run / "case.json").read_bytes()
    answer = add("decision", entry)
    assert answer.status == "error" and answer.errors
    assert (run / "case.json").read_bytes() == before


def test_duplicate_id(run, add):
    add("evidence", FACT)
    before = (run / "evidence.json").read_bytes()
    assert "already exists" in messages(add("evidence", FACT))
    assert (run / "evidence.json").read_bytes() == before


def test_replace(run, add):
    assert "no entry" in messages(add("evidence", FACT, "--replace"))
    add("evidence", FACT)
    assert add("evidence", changed(FACT, value=60), "--replace").result["replaced"] is True
    assert [e["value"] for e in entries(run, "evidence.json")] == [60]


def test_evidence_comes_before_the_decision(run, add):
    answer = add("decision", LAWSUIT)
    assert messages(answer) == "evidence:note_17_exposure: not in evidence.json; save the evidence first"
    assert entries(run, "case.json") == []


@pytest.mark.parametrize("broken", ["{", '{"entries": [{"kind": "fact"}]}', '{"entries": [], "extra": 1}'])
def test_a_file_broken_by_hand_is_reported(run, add, broken):
    (run / "evidence.json").write_text(broken)
    for answer in (add("decision", DECISIONS["storyline"]), run_command(["status", "--run", f"BEAN/{run.name}"])):
        assert answer.status == "error"
        assert "evidence.json" in messages(answer) and "changed by hand" in messages(answer)
    assert (run / "evidence.json").read_text() == broken


def test_a_rejected_entry_is_in_the_log(run, add):
    add("evidence", FACT)
    entry = changed(LAWSUIT, inputs={"max_exposure": "evidence:note_17_exposure",
                                     "probability": {"judgement": 0.4, "label": "Share"}})
    add("decision", entry)
    last = json.loads((run / "log.jsonl").read_text().splitlines()[-1])
    assert (last["command"], last["entry"], last["status"]) == ("add decision", "lawsuit_x", "error")
    assert any("reason" in e["where"] for e in last["errors"])


def test_entries_added_at_the_same_time_are_all_kept(run):
    def one(number):
        files.add(run, "evidence", json.dumps(changed(FACT, id=f"fact_{number}")))
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(one, range(40)))
    assert len(entries(run, "evidence.json")) == 40


def test_entry_from_standard_input(run, monkeypatch):
    import io
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(FACT)))
    assert run_command(["add", "evidence", "--run", f"BEAN/{run.name}"]).status == "ok"
