"""T18: the evidence check, with the real evidence of GDEV."""
import json
from datetime import date

import pytest

from penman_report.__main__ import run_command
from penman_report.checks.evidence import check, missing_reports
from penman_report.files import PenmanError
from penman_report.schemas import EvidenceFile

from .examples import COMPANY, GAP, changed
from .test_gdev_v3 import load

DATA_DATE = date(2026, 12, 28)
GDEV = load("evidence")


def run_check(entries, day=DATA_DATE):
    return check(EvidenceFile.model_validate_json(json.dumps({"entries": entries})), day)


def messages(entries, day=DATA_DATE):
    with pytest.raises(PenmanError) as error:
        run_check(entries, day)
    return [f"{p.where}: {p.message}" for p in error.value.problems]


def without_period(year):
    return [e for e in GDEV if not (e.get("period", {}).get("start") == f"{year}-01-01" and e["period"]["end"] == f"{year}-12-31")]


def test_gdev_passes():
    assert run_check(GDEV)["gaps"] == []


@pytest.mark.parametrize("year", [2021, 2022, 2023, 2024])
def test_a_missing_annual_report_is_named(year):
    found = messages(without_period(year))
    assert found == [f"report: the annual report for the year to {year}-12-31 is missing; "
                     "look in all sources, then ask the user"]


def test_a_data_provider_does_not_replace_the_report():
    """EODHD has a figure for 2022, but that isn't the annual report."""
    assert any(e["id"] == "operating_income_2022_eodhd" for e in without_period(2021))
    filings = [e for e in GDEV if e["id"] not in ("operating_income_2022", "revenue_2022")]
    assert "2022-12-31" in messages(filings)[0]


def test_a_known_gap_lets_the_run_continue():
    result = run_check(without_period(2021) + [GAP])
    assert result["gaps"] == ["Annual report 2021: Not on the company's website, and the user doesn't have it"]


def test_missing_third_quarter():
    found = messages([e for e in GDEV if e.get("period", {}).get("end") != "2026-09-30" or "start" not in e["period"]])
    assert any("the quarterly report to 2026-09-30 is missing" in m for m in found)


def reports(frequency, day, year_end="12-31"):
    """Names of all missing reports for a company without any evidence."""
    company = EvidenceFile.model_validate_json(json.dumps({"entries": [changed(
        COMPANY, reporting_frequency=frequency, fiscal_year_end=year_end)]})).entries[0]
    return [name for name, _ in missing_reports(EvidenceFile(), day, company)]


def test_half_year_reporters_are_not_asked_for_quarters():
    assert reports("half_yearly", DATA_DATE)[-1] == "the half-year report to 2026-06-30"
    assert not any("quarterly" in name for name in reports("half_yearly", DATA_DATE))
    assert len(reports("yearly", DATA_DATE)) == 5


@pytest.mark.parametrize("day, newest_year, interim", [
    (date(2026, 12, 28), "2025-12-31", "2026-09-30"),
    (date(2026, 11, 1), "2025-12-31", "2026-06-30"),  # the third quarter isn't due yet
    (date(2026, 3, 1), "2024-12-31", "2025-09-30"),  # the annual report isn't due yet
    (date(2026, 5, 10), "2025-12-31", None),
])
def test_only_reports_that_are_due(day, newest_year, interim):
    found = reports("quarterly", day)
    assert found[4] == f"the annual report for the year to {newest_year}"
    assert found[5:] == ([f"the quarterly report to {interim}"] if interim else [])


def test_fiscal_year_to_june():
    found = reports("quarterly", DATA_DATE, "06-30")
    assert found[4:] == ["the annual report for the year to 2026-06-30", "the quarterly report to 2026-09-30"]


def test_conflict_between_sources():
    """A real one: EODHD leaves out the write-downs of 2022."""
    [conflict] = run_check(GDEV)["conflicts"]
    assert conflict["concept"] == "operating_income" and conflict["period_end"] == "2022-12-31"
    assert conflict["used"].startswith("operating_income_2022: 18.8 USD millions")
    assert conflict["other"].startswith("operating_income_2022_eodhd: 117.2 USD millions")


def test_nothing_from_after_the_data_date():
    found = messages(GDEV, date(2026, 11, 1))
    assert any(m == "operating_income_q3_2026: is from after the data date 2026-11-01" for m in found)


def test_needed_figures():
    found = messages([e for e in GDEV if e["id"] not in ("share_price", "operating_income_h1_2025")])
    assert [m.split(":")[0] for m in found] == ["operating_income", "share_price"]


def test_company_first():
    assert "facts about the company" in messages([])[0]


def test_command(run, add):
    answer = run_command(["check", "evidence", "--run", f"BEAN/{run.name}"])
    assert answer.status == "error" and "checks_passed" not in answer.result
