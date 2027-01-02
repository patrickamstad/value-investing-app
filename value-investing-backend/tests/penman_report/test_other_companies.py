"""
GDEV and Travelzoo are only two companies. Each test here stands for a way of reporting that other companies use and that
an earlier version got wrong. The data is made up and small; the real companies are in test_live.
"""
from datetime import date

import pytest

from penman_report.__main__ import run_command
from penman_report.calculate.book import Book
from penman_report.checks.evidence import _differences, check
from penman_report.collect.sec import Company, Filing, Sec, _figures_of_40f, _period_end, _real_year_end, _reported_period
from penman_report.collect.sec_figures import Data, Figure, _concept, balance_sheet, read
from penman_report.files import PenmanError
from penman_report.schemas import EvidenceFile, SourceType

DAY = date(2025, 12, 31)
CLAIMS = "us-gaap_LiabilitiesAndStockholdersEquity"
OWNERS = "us-gaap_StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"


def data(figures: dict, *tables: dict) -> Data:
    return Data({(f"us-gaap_{n}" if "_" not in n else n, None, DAY): Figure(f"us-gaap_{n}" if "_" not in n else n, v, "USD", None, DAY)
                 for n, v in figures.items()},
                [{k if "_" in k else f"us-gaap_{k}": [(p if "_" in p else f"us-gaap_{p}", w) for p, w in parts] for k, parts in t.items()}
                 for t in tables], {})


def lines(found) -> dict:
    return {f.name: (f.value, side) for f, side in found}


SIMPLE_CLAIMS = {CLAIMS: [("Liabilities", 1), ("StockholdersEquity", 1)]}


def test_deductions_are_negative():
    """Banks and property companies show allowances and depreciation as lines of their own (JPMorgan, Realty Income)."""
    found = balance_sheet(data({"Assets": 90, "Loans": 100, "Allowance": 10, "Liabilities": 60, "StockholdersEquity": 30, CLAIMS: 90},
                               {"Assets": [("Loans", 1), ("Allowance", -1)]} | SIMPLE_CLAIMS), DAY)
    assert lines(found) == {"Loans": (100, "asset"), "Allowance": (-10, "asset"), "Liabilities": (60, "liability"),
                            "StockholdersEquity": (30, "equity")}


def test_assets_and_liabilities_in_two_tables():
    """Toyota, Honda, TSMC."""
    found = balance_sheet(data({"Assets": 90, "Cash": 50, "Plants": 40, "Liabilities": 60, "StockholdersEquity": 30, CLAIMS: 90},
                               {"Assets": [("Cash", 1), ("Plants", 1)]}, SIMPLE_CLAIMS), DAY)
    assert set(lines(found)) == {"Cash", "Plants", "Liabilities", "StockholdersEquity"}


def test_two_kinds_of_other_owners_are_two_lines():
    """Walmart, Krispy Kreme: both had the same name, and one got lost."""
    assert _concept("MinorityInterest") != _concept("RedeemableNoncontrollingInterestEquityCarryingAmount")
    redeemable = "RedeemableNoncontrollingInterestEquityCarryingAmount"
    found = balance_sheet(data(
        {"Assets": 100, "Cash": 60, "Plants": 40, "Liabilities": 60, redeemable: 3, OWNERS: 37, "StockholdersEquity": 30,
         "MinorityInterest": 7, CLAIMS: 100},
        {"Assets": [("Cash", 1), ("Plants", 1)], CLAIMS: [("Liabilities", 1), (redeemable, 1), (OWNERS, 1)],
         OWNERS: [("StockholdersEquity", 1), ("MinorityInterest", 1)]}), DAY)
    assert lines(found)[redeemable] == (3, "equity") and lines(found)["MinorityInterest"] == (7, "equity")


def test_two_legal_entities_in_one_filing():
    """Prologis: the sums describe the partnership, the figures the listed company."""
    partners = "us-gaap_PartnersCapitalIncludingPortionAttributableToNoncontrollingInterest"
    found = balance_sheet(data({"Assets": 90, "Cash": 50, "Plants": 40, "Liabilities": 60, OWNERS: 30},
                               {"Assets": [("Cash", 1), ("Plants", 1)], CLAIMS: [("Liabilities", 1), (partners, 1)]}), DAY)
    assert sum(v for v, side in lines(found).values() if side == "equity") == 30


def test_british_layout():
    """Rio Tinto: assets less liabilities = equity, without a total of liabilities and equity."""
    found = balance_sheet(data(
        {"Assets": 90, "Cash": 50, "Plants": 40, "Liabilities": 60, "Loans": 45, "Payables": 15, OWNERS: 30,
         "StockholdersEquity": 28, "MinorityInterest": 2},
        {"Assets": [("Cash", 1), ("Plants", 1)], "NetAssets": [("Assets", 1), ("Liabilities", -1)],
         "Liabilities": [("Loans", 1), ("Payables", 1)], OWNERS: [("StockholdersEquity", 1), ("MinorityInterest", 1)]}), DAY)
    assert lines(found) == {"Cash": (50, "asset"), "Plants": (40, "asset"), "Loans": (45, "liability"), "Payables": (15, "liability"),
                            "StockholdersEquity": (28, "equity"), "MinorityInterest": (2, "equity")}


def test_a_line_that_is_missing_in_the_data():
    """Deere: the loans to customers are missing. The other lines stay, and the check says what is missing."""
    found = balance_sheet(data({"Assets": 90, "Cash": 50, "Liabilities": 60, "StockholdersEquity": 30, CLAIMS: 90},
                               {"Assets": [("Cash", 1), ("Loans", 1)]} | SIMPLE_CLAIMS), DAY)
    assert sum(f.value if side == "asset" else -f.value for f, side in found) == -40


@pytest.mark.parametrize("insurance, expected", [(25, {"Cash": 50, "Loans": 40}), (26, {"Cash": 50})])
def test_a_line_that_is_only_given_in_pieces(insurance, expected):
    """Berkshire Hathaway, Deere, Caterpillar. The pieces count only if everything adds up with them."""
    made = data({"Assets": 90, "Cash": 50, "Liabilities": 60, "StockholdersEquity": 30, CLAIMS: 90},
                {"Assets": [("Cash", 1), ("Loans", 1)]} | SIMPLE_CLAIMS)
    made.pieces[("us-gaap_Loans", DAY)] = {"area": {"insurance": insurance, "railroad and energy": 15, "only energy": 9},
                                           "another group": {"x": 7}}
    assert {n: v for n, (v, side) in lines(balance_sheet(made, DAY)).items() if side == "asset"} == expected


def test_long_names_stay_different():
    start = "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulated"
    assert _concept(start + "Depreciation") != _concept(start + "Amortization")
    assert len(_concept(start + "Depreciation")) <= 60


XSD = b"""<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"><xs:annotation><xs:appinfo>
<l:linkbase xmlns:l="http://www.xbrl.org/2003/linkbase" xmlns:x="http://www.w3.org/1999/xlink">
<l:calculationLink><l:loc x:label="a" x:href="u.xsd#us-gaap_Assets"/><l:loc x:label="b" x:href="u.xsd#us-gaap_Cash"/>
<l:calculationArc x:from="a" x:to="b" weight="1.0"/></l:calculationLink>
<l:labelLink><l:loc x:label="a" x:href="u.xsd#us-gaap_Assets"/><l:label x:label="t" x:role="http://www.xbrl.org/2003/role/label">Total assets</l:label>
<l:labelArc x:from="a" x:to="t"/></l:labelLink></l:linkbase></xs:appinfo></xs:annotation></xs:schema>"""


def test_sums_and_names_inside_the_schema():
    """Microsoft, Alibaba and many others don't have separate files for them any more."""
    class Archive:
        def file_names(self, company, filing):
            return {"x_htm.xml": 1, "x.xsd": 1}

        def get(self, company, filing, name):
            return XSD if name == "x.xsd" else b'<x xmlns="http://www.xbrl.org/2003/instance"/>'
    found = read(Archive(), None, Filing("annual", "10-K", "1", DAY, DAY, True, "x.htm"))
    assert found.sums == [{"us-gaap_Assets": [("us-gaap_Cash", 1.0)]}] and found.labels == {"us-gaap_Assets": "Total assets"}


# --- periods and filings ---

@pytest.mark.parametrize("registered, last_year, expected", [
    ("12-31", date(2026, 3, 31), "03-31"),  # Alibaba: wrong at the SEC
    ("09-25", date(2026, 9, 26), "09-25"), ("12-31", date(2023, 1, 1), "12-31"), ("01-31", date(2026, 1, 25), "01-31")])
def test_end_of_the_fiscal_year(registered, last_year, expected):
    assert _real_year_end(registered, last_year) == expected


@pytest.mark.parametrize("text", [
    "Financial report for the period 1 January 2026 to 30 September 2026", "results for the first nine months of 2026", "Q3 2026 results"])
def test_other_ways_to_name_a_period(text):
    assert _period_end(text, "12-31", date(2026, 11, 4)) == date(2026, 9, 30)


def test_half_year():
    assert _period_end("2026 First Half Results, H1 2026", "12-31", date(2026, 7, 28)) == date(2026, 6, 30)


def test_profit_can_have_other_names():
    text = "Third quarter 2026 results. Adjusted earnings rose. Income attributable to shareholders. Cash flow from operating activities."
    assert _reported_period(text, "12-31", date(2026, 10, 29)) == date(2026, 9, 30)


def test_canadian_figures_are_in_another_form():
    """Canadian National: every 40-F belongs to a 6-K with the figures."""
    def filing(form, filed, has_data):
        return Filing("annual", form, str(filed), filed, DAY if form == "40-F" else filed, has_data, "x.htm")
    yearly, figures = filing("40-F", date(2026, 2, 4), True), filing("6-K", date(2026, 2, 3), True)
    news, later = filing("6-K", date(2026, 2, 4), False), filing("6-K", date(2026, 7, 20), True)
    assert _figures_of_40f([yearly], [later, news, figures]) == [figures] and figures.period_end == DAY


def test_a_new_holding_company_has_a_predecessor(monkeypatch):
    """ExxonMobil: since 2026 under a new number. Both companies are named in the header of a report."""
    sec = Sec(lambda url: b"CENTRAL INDEX KEY:\t\t\t0000000001\nCENTRAL INDEX KEY:\t\t\t0000000002")
    new, old = (Company(number, "X", name, "NYSE", "12-31", False) for number, name in ((2, "New Corp"), (1, "Old Corp")))
    both = Filing("interim", "10-Q", "q2", date(2026, 8, 3), date(2026, 6, 30), True, "x.htm")
    years = [Filing("annual", "10-K", f"k{y}", date(y + 1, 2, 20), date(y, 12, 31), True, "x.htm") for y in range(2025, 2019, -1)]
    monkeypatch.setattr(sec, "_company", lambda number, ticker: old)
    monkeypatch.setattr(sec, "_all", lambda company, day: iter([both] if company is new else [both, *years]))
    monkeypatch.setattr(sec, "_readable_files", lambda company, filing: [])
    found = sec.filings(new, date(2026, 12, 28))
    assert [f.period_end.year for f in found] == [2021, 2022, 2023, 2024, 2025, 2026]
    assert new.predecessor is old and "/data/1/" in sec.address(new, found[0], "x") and "/data/2/" in sec.address(new, found[-1], "x")


# --- the check of the evidence ---

def entries(*facts, year_end="12-31", frequency="quarterly"):
    """A company with these facts: (concept, value, start, end, side)."""
    source = {"type": "filing", "title": "Report", "published": "2026-02-01", "url": "https://x.y"}
    company = {"kind": "company", "name": "X", "type": "operating", "exchange": "X", "reporting_currency": "USD", "price_currency": "USD",
               "accounting_standard": "IFRS", "language": "English", "fiscal_year_end": year_end, "reporting_frequency": frequency}
    found = [company]
    for number, (concept, value, start, end, side) in enumerate(facts):
        found.append({"kind": "fact", "id": f"f{number}", "label": concept, "value": value, "concept": concept, "source": source,
                      "unit": {"share_price": "USD per share", "share_count": "shares"}.get(concept, "USD"), "location": {"page": 1},
                      "period": {"end": end} | ({"start": start} if start else {}), "reliability": "high"}
                     | ({"line": {"statement": "balance_sheet", "side": side}} if side else {}))
    import json
    return EvidenceFile.model_validate_json(json.dumps({"entries": found}))


def years(concept, first, last, start="01-01", end="12-31", shift=0):
    return [(concept, 10.0, f"{y - shift}-{start}", f"{y}-{end}", None) for y in range(first, last + 1)]


BASICS = [("share_price", 1.0, None, "2026-12-24", None), ("share_count", 5.0, None, "2026-11-01", None)]
BALANCED = [("cash", 10.0, None, "2026-09-26", "asset"), ("debt", 4.0, None, "2026-09-26", "liability"), ("equity", 6.0, None, "2026-09-26", "equity")]


def messages(evidence):
    try:
        check(evidence, date(2026, 12, 28))
    except PenmanError as error:
        return [p.message for p in error.problems]
    return []


def test_a_new_annual_report_replaces_the_last_quarter():
    """Apple and Costco: the annual report came early, and the check still asked for the quarter before it."""
    apple = years("operating_income", 2021, 2026, "09-27", "09-26", shift=1)
    assert messages(entries(*apple, *BASICS, *BALANCED, year_end="09-26")) == []


def test_a_balance_sheet_that_does_not_add_up():
    facts = years("operating_income", 2021, 2026, "09-27", "09-26", shift=1)
    [message] = messages(entries(*facts, *BASICS, *BALANCED[1:], ("cash", 7.0, None, "2026-09-26", "asset"), year_end="09-26"))
    assert "assets less liabilities and equity are -3 instead of 0" in message


@pytest.mark.parametrize("provider, asks", [(5.5, False), (6.5, True)])
def test_two_numbers_of_shares(provider, asks):
    """Rio Tinto: the report counts only one of its two listed companies. Each source can be wrong."""
    facts = years("operating_income", 2021, 2026, "09-27", "09-26", shift=1)
    evidence = entries(*facts, *BASICS, *BALANCED, ("share_count", provider, None, "2026-09-30", None), year_end="09-26")
    evidence.entries[-1].source.type = SourceType.DATA_PROVIDER
    assert any("Each of them can be wrong, also EODHD" in m for m in messages(evidence)) == asks


def test_liabilities_only_as_a_total():
    """Then nobody could separate debt from operating liabilities."""
    facts = years("operating_income", 2021, 2026, "09-27", "09-26", shift=1)
    total = ("liabilities", 4.0, None, "2026-09-26", "liability")
    [message] = messages(entries(*facts, *BASICS, BALANCED[0], total, BALANCED[2], year_end="09-26"))
    assert "liabilities at 2026-09-26 are only there as a total" in message


def test_old_profit_is_not_used_without_notice():
    """Someone read only the sales of the newest quarter."""
    facts = [*years("operating_income", 2021, 2025), *years("revenue", 2021, 2025), ("revenue", 8.0, "2026-01-01", "2026-09-30", None)]
    [message] = messages(entries(*facts, *BASICS, *BALANCED))
    assert message.startswith("is only known until 2025-12-31, but the newest report is for the time until 2026-09-30")


def test_companies_without_operating_income_pass():
    """ExxonMobil, Realty Income: the lines are there, so the agent can choose in the next step."""
    facts = [*years("revenue", 2021, 2025), ("revenue", 8.0, "2026-01-01", "2026-09-30", None)]
    found = check(entries(*facts, *BASICS, *BALANCED), date(2026, 12, 28))
    assert found["operating_income_to_calculate_from"] == ["f5"]


def test_differences_of_older_years_are_shown():
    found = _differences(Book(entries(*BALANCED, ("cash", 9.0, None, "2024-09-26", "asset"))))
    assert found == {date(2026, 9, 26): 0.0, date(2024, 9, 26): 9.0}


# --- real companies ---

@pytest.mark.live
@pytest.mark.parametrize("ticker", ["MSFT", "AAPL", "WMT", "XOM", "JPM", "BRK.B", "DE", "O", "TM", "TSM", "CNI", "BABA", "SHOP", "UL"])
def test_live(runs, ticker):
    """Real companies that report in very different ways. Takes up to two minutes each."""
    from penman_report import files
    name = run_command(["new", ticker, "--date", "2026-12-28"]).result["run"]
    result = run_command(["collect", "--run", name]).result
    assert result["failed"] == []
    evidence = files.read(runs / name, "evidence.json")
    differences = _differences(Book(evidence))
    assert differences[max(differences)] == 0, "the newest balance sheet adds up"
    newest = [e for e in evidence.entries if e.kind == "fact" and e.line and e.line.side]
    newest = [e for e in newest if e.period.end == max(f.period.end for f in newest)]
    assert len({e.concept for e in newest if e.line.side == "asset"}) >= 5, "single lines, not only the total"
    assert not any("is missing" in p.message for p in run_command(["check", "evidence", "--run", name]).errors)
