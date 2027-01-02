"""T22: find and download reports at the SEC, with saved real answers."""
from datetime import date

import pytest

from penman_report import files
from penman_report.__main__ import run_command
from penman_report.collect.base import search
from penman_report.collect.sec import Sec, _period_end, _reported_period, collect_documents
from penman_report.files import PenmanError

from . import saved_answers

DATA_DATE = date(2026, 12, 28)


@pytest.fixture(scope="module")
def sec():
    return Sec(saved_answers.fetch)


def reports(sec, ticker, day=DATA_DATE):
    return [(f.kind, f.form, str(f.period_end), str(f.filed), f.has_data) for f in sec.filings(sec.company(ticker), day)]


def test_gdev(sec):
    """Nine reports out of 240 filings. The first and third quarter say only in their text what they are."""
    assert reports(sec, "GDEV") == [
        ("annual", "20-F", "2021-12-31", "2022-04-29", True), ("annual", "20-F", "2022-12-31", "2023-06-26", True),
        ("annual", "20-F", "2023-12-31", "2024-04-29", True), ("annual", "20-F", "2024-12-31", "2025-03-31", True),
        ("annual", "20-F", "2025-12-31", "2026-03-31", True), ("interim", "6-K", "2026-03-31", "2026-05-19", False),
        ("interim", "6-K", "2026-06-30", "2026-08-21", True), ("interim", "6-K", "2026-09-30", "2026-11-19", False)]


def test_us_company(sec):
    found = reports(sec, "TZOO")
    assert [f[1] for f in found] == ["10-K"] * 5 + ["10-Q"] * 3
    assert [f[2] for f in found[4:]] == ["2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"]


def test_lexin_reports_its_third_quarter_in_december(sec):
    """An earlier version overlooked this one: the word 'revenue' comes late in the text."""
    assert [f[2] for f in reports(sec, "LX") if f[0] == "interim"] == ["2026-03-31", "2026-06-30", "2026-09-30"]


@pytest.mark.parametrize("day, newest, interims", [
    (date(2026, 11, 18), "2025-12-31", ["2026-03-31", "2026-06-30"]),  # one day before the third quarter
    (date(2026, 11, 19), "2025-12-31", ["2026-03-31", "2026-06-30", "2026-09-30"]),
])
def test_filings_after_the_data_date_are_ignored(sec, day, newest, interims):
    found = reports(sec, "GDEV", day)
    assert [f[2] for f in found if f[0] == "annual"][-1] == newest
    assert [f[2] for f in found if f[0] == "interim"] == interims


def test_company(sec):
    gdev = sec.company("gdev.us")
    assert (gdev.cik, gdev.name, gdev.exchange, gdev.fiscal_year_end, gdev.foreign) == (
        1848739, "GDEV Inc.", "Nasdaq", "12-31", True)
    assert not sec.company("TZOO").foreign


def test_unknown_ticker(sec):
    with pytest.raises(PenmanError, match="doesn't file with the SEC; use add document"):
        sec.company("11B.WAR")


def test_download_and_search(sec, runs):
    run = runs / run_command(["new", "GDEV", "--date", "2026-12-28"]).result["run"]
    company = sec.company("GDEV")
    interims = [f for f in sec.filings(company, DATA_DATE) if f.kind == "interim"]
    saved = sec.download(run, company, interims)
    assert [d.published for d in saved] == [date(2026, 5, 19), date(2026, 8, 21), date(2026, 8, 21), date(2026, 11, 19)]
    assert all(d.url.startswith("https://www.sec.gov/Archives/edgar/data/1848739/") for d in saved)
    assert sec.download(run, company, interims) == [], "a second time, nothing is saved again"

    [claim] = search(run, "claimed a substantial amount of damages")
    assert claim["section"] == "27.Commitments and contingencies"
    [revenue] = [f for f in search(run, "Deferred revenue 22 171,939")]
    assert "Total current liabilities 221,356" in revenue["text"]  # one line per row of the table
    [marketing] = search(run, "Selling and marketing expenses (39) (30)")
    assert marketing["section"].startswith("Third quarter and first nine months of 2026")


@pytest.mark.parametrize("text, year_end, filed, expected", [
    ("for the three months ended September 30, 2026", "12-31", date(2026, 11, 19), date(2026, 9, 30)),
    ("results for the third quarter of 2026", "12-31", date(2026, 11, 19), date(2026, 9, 30)),
    ("results for the first quarter of fiscal 2026", "06-30", date(2025, 11, 5), date(2025, 9, 30)),
    ("results for the second quarter 2026", "03-31", date(2026, 11, 5), date(2026, 9, 30)),
    ("no period at all", "12-31", date(2026, 11, 19), None),
])
def test_period_of_a_text(text, year_end, filed, expected):
    assert _period_end(text, year_end, filed) == expected


def test_news_is_no_report():
    news = "In the third quarter of 2026 the company appointed a new director. The notice of the meeting follows."
    assert _reported_period(news, "12-31", date(2026, 11, 19)) is None


@pytest.mark.live
def test_live(runs):
    """Asks the real SEC. Run it with: pytest tests/penman_report -p no:django -m live"""
    run = runs / run_command(["new", "TZOO"]).result["run"]
    real = Sec()
    company = real.company("TZOO")
    newest = real.filings(company, date.today())[-1:]
    [document] = real.download(run, company, newest)
    assert document.passages > 10 and files.read(run, "documents.json").entries == [document]
    assert callable(collect_documents)
