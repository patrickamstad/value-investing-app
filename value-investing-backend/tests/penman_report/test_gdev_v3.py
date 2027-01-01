"""
T17: the real case. Figures from GDEV's filings, judgements from GDEV report v3, entered one by one through the
commands as the agent does it. The results must be those of the approved report, at the rounding shown there.
"""
import json
import re
from pathlib import Path

import pytest

import penman_report
from penman_report.__main__ import run_command

FIXTURE = Path(__file__).parent / "fixtures" / "gdev_v3"
MILLION = 1e6


def load(name):
    return json.loads((FIXTURE / f"{name}.json").read_text())["entries"]


@pytest.fixture(scope="module")
def gdev(tmp_path_factory):
    """The finished run: folder, answer of calculate, and results by id in base units."""
    folder = tmp_path_factory.mktemp("gdev")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("PENMAN_RUNS_DIR", str(folder))
        name = run_command(["new", "GDEV", "--date", "2026-12-28"]).result["run"]
        for what, entries in (("evidence", load("evidence")), ("decision", load("case"))):
            for entry in entries:
                file = folder / "entry.json"
                file.write_text(json.dumps(entry))
                answer = run_command(["add", what, "--run", name, "--file", str(file)])
                assert answer.status == "ok", (entry["id"], answer.errors)
        check = run_command(["check", "evidence", "--run", name])
        assert check.status == "ok", check.errors
        answer = run_command(["calculate", "--run", name])
        assert answer.status == "ok", answer.errors
        assert answer.next_step == "check case"
        check = run_command(["check", "case", "--run", name])
        assert check.status == "ok", check.errors
        assert check.next_step == "write the sections, then build"
    results = {r["id"]: r for r in json.loads((folder / name / "results.json").read_text())["entries"]}
    return folder / name, answer, results


@pytest.fixture(scope="module")
def value(gdev):
    """A value in USD millions, USD per share or as a plain number."""
    scale = {"USD thousands": 1e-3, "USD": 1e-6, "USD billions": 1e3}
    return lambda name: gdev[2][name]["value"] * scale.get(gdev[2][name]["unit"], 1)


def test_nothing_is_open(gdev):
    assert gdev[1].result["still_open"] == []


@pytest.mark.parametrize("name, shown", [
    ("value_per_share.required", "12.43"),
    ("value_per_share.reported", "35.81"),
    ("value_per_share.lasting", "10.88"),
    ("scenario_latest_pace.value_per_share", "0.55"),
    ("value_per_share.weighted", "8.30"),
])
def test_values_per_share_in_the_spec(value, name, shown):
    assert f"{value(name):.2f}" == shown


def test_percentages_and_decision_in_the_spec(value, gdev):
    assert f"{value('margin_of_safety.lasting'):.0%}" == "43%"
    assert f"{value('probability_of_loss.all'):.0%}" == "35%"
    assert gdev[2]["decision.final"]["value"] == "watch"


@pytest.mark.parametrize("name, in_report", [
    ("operating_assets.reported", 115.0), ("operating_liabilities.reported", 271.1),
    ("financial_assets.reported", 125.4), ("financial_liabilities.reported", 20.9),
    ("noa.reported", -156.1), ("book_value.reported", -51.7), ("noa.safe", -159.5), ("book_value.safe", -58.4),
    ("target_value.reported", 225.2), ("reoi.required.reported", 27.7), ("reoi.priced.reported", 16.4),
    ("profit.required.reported", 12.1), ("profit.priced.reported", 0.8),
    ("operating_income.reported", 72.6), ("profit.reported", 54.5), ("reoi.reported", 70.1),
    ("equity_value.reported", 648.9), ("reoi.required.safe", 28.4), ("reoi.priced.safe", 17.1),
    ("profit.required.safe", 12.4), ("profit.priced.safe", 1.1),
    ("old_prepayments_profit", 33.8), ("low_advertising", 3.4), ("studios_average", -1.9),
    ("profit.lasting", 9.6), ("reoi.lasting", 25.6),
])
def test_all_other_numbers_of_sections_3_and_4(value, name, in_report):
    """Within 0.1, because the report adds rounded figures in some places."""
    assert value(name) == pytest.approx(in_report, abs=0.1)
    assert value("equity_value.lasting") == pytest.approx(197.2, abs=0.2)  # profit x 10, so the rounding counts more


@pytest.mark.parametrize("name, in_report", [("severe", 0), ("latest_pace", 0.55), ("shrink", 8.70), ("today", 10.88), ("upside", 19.07)])
def test_scenarios(value, name, in_report):
    assert value(f"scenario_{name}.value_per_share") == pytest.approx(in_report, abs=0.03)


@pytest.mark.parametrize("sales, reoi", [
    ("as_in_2025", [5.2, 14.0, 21.0, 29.9, 35.1, 42.1]), ("last_twelve_months", [6.1, 14.0, 20.3, 28.4, 33.0, 39.4]),
    ("latest_quarter", [6.7, 14.0, 19.8, 27.2, 31.5, 37.4]), ("another_fall", [7.1, 14.0, 19.5, 26.5, 30.5, 36.0]),
])
def test_grid_of_section_5(value, sales, reoi):
    margins = ["third_quarter", "zero", "two", "four_and_a_half", "six", "eight"]
    found = [value(f"grid.{sales}.{margin}") for margin in margins]
    assert found == pytest.approx(reoi, abs=0.2)  # the margins in the report are rounded


def test_drivers(gdev):
    assert [gdev[2][f"driver.{d}"]["value"] for d in ("sales", "profit_margin", "net_operating_assets")] == [
        "uncertain", "uncertain", "known"]


def test_how_firm_is_the_decision(value, gdev):
    """Section 7.4: without the advertising correction USD 12.75 and a margin of 51%, but still 'watch'."""
    assert value("without.low_advertising.value_per_share.lasting") == pytest.approx(12.75, abs=0.01)
    assert f"{value('without.low_advertising.margin_of_safety.lasting'):.0%}" == "51%"
    assert gdev[2]["without.low_advertising.decision.main"]["value"] == "watch"


def test_without_both_corrections():
    """Section 7.4, last line: USD 31.40 and a margin of 80%."""
    from .bean import Outcome, without
    o = Outcome(load("evidence"), without(load("case"), "low_advertising", "old_prepayments_profit"))
    assert o["value_per_share.lasting"] == pytest.approx(31.40, abs=0.03)
    assert f"{o['margin_of_safety.lasting']:.0%}" == "80%"


def test_the_same_files_load_directly():
    """The fixture is also a complete run: later tasks build the report from it."""
    from penman_report.calculate.run import calculate
    from penman_report.schemas import CaseFile, EvidenceFile
    _, still_open, wrong = calculate(EvidenceFile.model_validate_json((FIXTURE / "evidence.json").read_bytes()),
                                     CaseFile.model_validate_json((FIXTURE / "case.json").read_bytes()))
    assert not still_open and not wrong


def test_no_number_of_gdev_in_the_package():
    code = "\n".join(f.read_text() for f in Path(penman_report.__file__).parent.rglob("*.py"))
    code = re.sub(r"GDEV/2026-12-28-a|GDEV --date 2026-12-28", "", code)
    assert not re.search(r"GDEV|Hero Wars|\b(6\.215|12\.43|10\.88|35\.81|72\.6|54\.5|18\.119|18119494)\b", code)
