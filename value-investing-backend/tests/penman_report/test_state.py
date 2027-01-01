"""T06: runs, their progress and the log."""
import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from penman_report import state
from penman_report.__main__ import main, run_command

from .examples import DECISIONS, FACT, changed


def log(run):
    return [json.loads(line) for line in (run / "log.jsonl").read_text().splitlines()]


def status(run):
    return run_command(["status", "--run", f"BEAN/{run.name}"])


def test_two_runs_get_separate_folders(runs):
    names = [run_command(["new", "BEAN", "--date", "2026-12-28"]).result["run"] for _ in range(2)]
    assert names == ["BEAN/2026-12-28-a", "BEAN/2026-12-28-b"]
    assert all((runs / name / "evidence.json").exists() for name in names)


def test_runs_started_at_the_same_moment(runs):
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda _: run_command(["new", "BEAN", "--date", "2026-12-28"]), range(30)))
    assert len({a.result["run"] for a in answers}) == 30


@pytest.mark.parametrize("ticker", ["", "..", "A/B", "-A", "GDEV US"])
def test_strange_tickers(ticker):
    assert run_command(["new", "--", ticker]).status == "error"


@pytest.mark.parametrize("ticker", ["GDEV", "gdev", "BRK-B", "11B.WAR"])
def test_normal_tickers(ticker):
    assert run_command(["new", ticker]).result["run"].startswith(ticker.upper() + "/")


def test_a_run_outside_the_folder_is_not_found():
    assert run_command(["status", "--run", "../secret"]).status == "error"


def test_data_date_in_the_future():
    assert "future" in run_command(["new", "BEAN", "--date", "2999-01-01"]).errors[0].message


def test_status_names_the_next_step(run, add):
    assert status(run).next_step.startswith("collect")
    add("evidence", FACT)
    assert status(run).next_step == "check evidence"
    state.mark_passed(run, "evidence")
    assert status(run).next_step.startswith("Section 2")
    for number in range(2, 8):
        add("decision", changed(DECISIONS["section"], id=f"section_{number}", section=number))
    assert status(run).next_step == "check case"
    state.mark_passed(run, "case")
    assert "build" in status(run).next_step
    state.mark_passed(run, "build")
    assert status(run).next_step == "check report"
    state.mark_passed(run, "report")
    assert status(run).next_step == "finished"


def _pass_everything(run):
    for check in state.COVERS:
        state.mark_passed(run, check)
    assert status(run).result["checks_passed"] == ["evidence", "case", "build", "report"]


def test_a_new_decision_makes_later_checks_invalid(run, add):
    _pass_everything(run)
    add("decision", DECISIONS["storyline"])
    assert status(run).result["checks_passed"] == ["evidence"]


def test_new_evidence_makes_all_checks_invalid(run, add):
    _pass_everything(run)
    add("evidence", FACT)
    assert status(run).result["checks_passed"] == []


def test_a_changed_text_keeps_the_analysis_valid(run):
    _pass_everything(run)
    (run / "sections" / "2.md").write_text("New text")
    assert status(run).result["checks_passed"] == ["evidence", "case"]


def test_every_command_adds_one_line_to_the_log(run, add):
    assert [line["command"] for line in log(run)] == ["new"]
    status(run)
    assert add("decision", "no json").status == "error"
    assert [(line["command"], line["status"]) for line in log(run)] == [
        ("new", "ok"), ("status", "ok"), ("add decision", "error")]


def test_no_api_key_in_the_log_or_the_answer(run, add, monkeypatch, capsys):
    monkeypatch.setenv("EODHD_API_TOKEN", "abc123secret")
    add("decision", changed(DECISIONS["storyline"], id="abc123secret"))
    main(["add", "decision", "--run", f"BEAN/{run.name}", "--file", "https://eodhd.com/x?api_token=other987"])
    text = (run / "log.jsonl").read_text() + capsys.readouterr().out
    assert "abc123secret" not in text and "other987" not in text and "api_token=***" in text
