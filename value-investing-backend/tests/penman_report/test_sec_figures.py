"""T23: figures from SEC filings as evidence, with saved real answers."""
import json
from datetime import date

import pytest

from penman_report.calculate.run import calculate
from penman_report.collect.sec import Filing, Sec
from penman_report.collect.sec_figures import Data, Figure, balance_sheet, evidence
from penman_report.schemas import CaseFile, EvidenceFile

from . import saved_answers
from .test_gdev_v3 import load

DATA_DATE = date(2026, 12, 28)


@pytest.fixture(scope="module")
def collected():
    sec, found = Sec(saved_answers.fetch), {}
    for ticker in ("GDEV", "TZOO"):
        company = sec.company(ticker)
        found[ticker] = evidence(sec, company, sec.filings(company, DATA_DATE))
    return found


def facts(collected, ticker, **wanted):
    return [f for f in collected[ticker][0] if all(getattr(f, k) == v for k, v in wanted.items())]


def value(collected, ticker, concept, end, months=None):
    suffix = f"{months}m_{end}" if months else end
    [fact] = facts(collected, ticker, id=f"{concept}_{suffix.replace('-', '_')}")
    return fact.value


@pytest.mark.parametrize("year", range(2021, 2026))
def test_gdev_years_match_the_report(collected, year):
    """Revenue and operating income in report v3 are in millions with one digit."""
    for concept in ("revenue", "operating_income"):
        ours = next(e for e in load("evidence") if e["id"] == f"{concept}_{year}")
        in_millions = ours["value"] / (1000 if ours["unit"] == "USD thousands" else 1)
        assert value(collected, "GDEV", concept, f"{year}-12-31", 12) / 1000 == pytest.approx(in_millions, abs=0.051)


def _year_end(collected, year):
    return [f for f in facts(collected, "GDEV") if f.line and f.line.side and f.period.end == date(year, 12, 31)]


@pytest.mark.parametrize("year, equity", [(2021, -161092), (2022, -148776), (2023, -99812), (2024, -101529), (2025, -90564)])
def test_gdev_equity_of_every_year(collected, year, equity):
    """
    Equity of GDEV's own shareholders. Report v3 shows no yearly equity, so the five figures come from EODHD, a source
    of its own. In 2021, another 44 belonged to other owners of a subsidiary.
    """
    lines = {f.concept: f.value for f in _year_end(collected, year) if f.line.side == "equity"}
    assert lines.pop("equity_attributable_to_owners_of_parent") == equity
    assert lines == ({"noncontrolling_interest": 44} if year == 2021 else {})


FINANCIAL = ("current_investments", "investments_other", "loan", "lease_liabilit", "warrant", "derivative_financial")


@pytest.mark.parametrize("year, operating_assets, operating_liabilities, noa", [
    (2021, 199, 450, -251), (2022, 181, 429, -249), (2023, 161, 388, -227), (2024, 143, 357, -214), (2025, 119, 303, -184)])
def test_five_years_of_noa_as_in_the_chart_of_the_report(collected, year, operating_assets, operating_liabilities, noa):
    """Figure 4 of report v3, in USD millions. Only the types of the lines and one fact from a note come from us."""
    sums = {"asset": 0.0, "liability": 0.0}
    for fact in _year_end(collected, year):
        if fact.line.side != "equity" and not any(word in fact.concept for word in FINANCIAL):
            sums[fact.line.side] += fact.value / 1000 * (0.2 if fact.concept.startswith("cash_and") else 1)
    if year == 2025:
        sums["liability"] -= 4.0  # unpaid dividend, hidden in the payables (note 17)
    assert [round(sums["asset"]), round(sums["liability"])] == pytest.approx(
        [operating_assets, operating_liabilities], abs=1)
    assert sums["asset"] - sums["liability"] == pytest.approx(noa, abs=0.6)


def test_the_half_year_that_is_missing_in_the_collected_data_of_the_sec(collected):
    [fact] = facts(collected, "GDEV", id="operating_income_6m_2026_06_30")
    assert fact.value == 39885 and fact.unit == "USD thousands"
    assert fact.source.title == "GDEV Inc., Form 6-K for the period to 2026-06-30"
    assert fact.source.url.endswith("/000110465926099366/gdev-20260630xex99d2.htm")
    assert fact.location.field == "ifrs-full:ProfitLossFromOperatingActivities"
    assert (fact.period.start, fact.period.end) == (date(2026, 1, 1), date(2026, 6, 30))


@pytest.mark.parametrize("ticker, day, assets, liabilities, equity", [
    ("GDEV", "2026-06-30", 240335, 292026, -51691), ("GDEV", "2025-12-31", 233114, 323678, -90564),
    ("TZOO", "2026-09-30", 46702, 56463, -9761), ("TZOO", "2025-12-31", 45192, 47614, -2422),
])
def test_lines_add_up_to_the_totals_of_the_filing(collected, ticker, day, assets, liabilities, equity):
    lines = [f for f in facts(collected, ticker) if f.line and f.line.side and f.period.end == date.fromisoformat(day)]
    sums = {side: sum(f.value for f in lines if f.line.side == side) for side in ("asset", "liability", "equity")}
    assert sums == {"asset": assets, "liability": liabilities, "equity": equity}


def test_five_balance_sheets_for_the_history(collected):
    for ticker in ("GDEV", "TZOO"):
        days = {f.period.end for f in facts(collected, ticker) if f.line and f.line.side}
        assert {date(year, 12, 31) for year in range(2021, 2026)} <= days


def test_other_owners(collected):
    """Travelzoo doesn't own all of its subsidiary; the calculations need to know this line."""
    [fact] = facts(collected, "TZOO", concept="noncontrolling_interest", id="noncontrolling_interest_2026_09_30")
    assert fact.value == 5195 and fact.line.side == "equity"


def test_reports_without_data_are_listed_for_the_agent(collected):
    assert collected["TZOO"][1] == []
    assert collected["GDEV"][1] == [
        "GDEV Inc., Form 6-K for the period to 2026-03-31: read the figures in the text",
        "GDEV Inc., Form 6-K for the period to 2026-09-30: read the figures in the text"]
    assert not [f for f in facts(collected, "GDEV") if f.period.end == date(2026, 9, 30)], "nothing is guessed"


def test_ids_are_unique_and_every_fact_is_valid(collected):
    for found, _ in collected.values():
        text = json.dumps({"entries": [f.model_dump(mode="json", exclude_none=True) for f in found]})
        assert len(EvidenceFile.model_validate_json(text).entries) == len(found) > 300


def test_collected_evidence_gives_the_numbers_of_the_report(collected):
    """From the SEC to the reformulated balance sheet: only the types of the lines come from us."""
    lines = [f for f in facts(collected, "GDEV") if f.line and f.line.side in ("asset", "liability")
             and f.period.end == date(2026, 6, 30)]
    case = [{"kind": "line_type", "id": f"type_{i}", "line": f"evidence:{f.id}",
             "type": "cash" if f.concept == "cash_and_cash_equivalents" else
             "financial" if any(word in f.concept for word in FINANCIAL) else "operating"} for i, f in enumerate(lines)]
    found, _, wrong = calculate(EvidenceFile(entries=collected["GDEV"][0]),
                                CaseFile.model_validate_json(json.dumps({"entries": case})))
    results = {r.id: r.value for r in found.entries}
    assert not wrong
    assert results["book_value.reported"] == -51691
    # The unpaid dividend of 4,020 is hidden in the payables; the report takes it out after reading the note.
    assert results["noa.reported"] + 4020 == pytest.approx(-156_100, abs=100)


# --- rules, with invented data ---

def _data(sums, **values):
    day = date(2026, 12, 31)
    return Data({(f"x_{n}", None, day): Figure(f"x_{n}", v, "USD", None, day) for n, v in values.items()},
                [{f"x_{total}": [(f"x_{p}", w) for p, w in parts] for total, parts in sums.items()}], {})


SUMS = {"Assets": [("AssetsCurrent", 1), ("Goodwill", 1)], "AssetsCurrent": [("Cash", 1), ("Receivables", 1)],
        "LiabilitiesAndStockholdersEquity": [("Liabilities", 1), ("StockholdersEquity", 1)],
        "StockholdersEquity": [("RetainedEarnings", 1), ("TreasuryStock", -1)]}


def _lines(data):
    return {figure.name: (figure.value, side) for figure, side in balance_sheet(data, date(2026, 12, 31))}


def test_a_missing_part_keeps_the_sum():
    """Receivables are missing in the data, so the line is 'current assets', not cash alone."""
    found = _lines(_data(SUMS, Assets=100, AssetsCurrent=60, Cash=20, Goodwill=40, LiabilitiesAndStockholdersEquity=100,
                         Liabilities=30, StockholdersEquity=70))
    assert found == {"AssetsCurrent": (60, "asset"), "Goodwill": (40, "asset"), "Liabilities": (30, "liability"),
                     "StockholdersEquity": (70, "equity")}


def test_equity_stays_one_line():
    found = _lines(_data(SUMS, Assets=100, AssetsCurrent=60, Cash=20, Receivables=40, Goodwill=40, Liabilities=30,
                         LiabilitiesAndStockholdersEquity=100, StockholdersEquity=70, RetainedEarnings=80, TreasuryStock=10))
    assert found["StockholdersEquity"] == (70, "equity") and "TreasuryStock" not in found
    assert found["Cash"] == (20, "asset")


def _filing(number, filed, value):
    return Filing("annual", "10-K", number, filed, date(2025, 12, 31), True, "a.htm", ["a.htm"]), value


def test_corrected_figures_are_both_kept(monkeypatch):
    """GDEV changed its profit for the first half of 2024 a year later. The newer figure counts."""
    from penman_report.collect import sec_figures
    from penman_report.collect.sec import Company
    company = Company(1, "X", "X Inc.", "NYSE", "12-31", False)
    values = {"1": 13_113_000.0, "2": 15_188_000.0}
    period = (date(2024, 1, 1), date(2024, 6, 30))
    monkeypatch.setattr(sec_figures, "read", lambda sec, c, f: Data(
        {("us-gaap_OperatingIncomeLoss", *period): Figure("us-gaap_OperatingIncomeLoss", values[f.number], "USD", *period)},
        [], {}))
    filings = [_filing("1", date(2024, 9, 4), 0)[0], _filing("2", date(2025, 9, 2), 0)[0]]
    found, _ = evidence(Sec(lambda url: b""), company, filings)
    assert {f.id: f.value for f in found} == {
        "operating_income_6m_2024_06_30": 15188, "operating_income_6m_2024_06_30_filed_2024_09_04": 13113}
    from penman_report.calculate.book import Book
    assert Book(EvidenceFile(entries=found)).latest("operating_income") == "evidence:operating_income_6m_2024_06_30"
