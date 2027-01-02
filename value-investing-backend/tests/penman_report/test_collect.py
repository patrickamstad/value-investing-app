"""T25: the command collect, with all sources together."""
import json
import re

import pytest

from penman_report import files
from penman_report.__main__ import run_command
from penman_report.collect import run as collection
from penman_report.collect.eodhd import Eodhd
from penman_report.collect.sec import Sec
from penman_report.files import fail

from . import saved_answers

TOKEN = "a-secret-token"


@pytest.fixture
def sources(monkeypatch):
    """Both sources answer from saved files. A test can break one of them."""
    def use(sec=saved_answers.fetch, eodhd=saved_answers.fetch):
        monkeypatch.setattr(collection, "Sec", lambda: Sec(sec))
        monkeypatch.setattr(collection, "Eodhd", lambda: Eodhd(eodhd, TOKEN))
    monkeypatch.setenv("EODHD_API_TOKEN", TOKEN)
    use()
    return use


def start(runs, ticker="GDEV"):
    name = run_command(["new", ticker, "--date", "2026-12-28"]).result["run"]
    return name, runs / name


def collect(name, *options):
    answer = run_command(["collect", "--run", name, *options])
    assert answer.status == "ok", answer.errors
    return answer.result


def broken(part, message="answered with status 503"):
    """Fails for every address with this part, as the real fetcher does after three tries."""
    def fetch(url):
        if part in url:
            raise fail(url.split("/")[2], message)
        return saved_answers.fetch(url)
    return fetch


def test_gdev(sources, runs):
    name, run = start(runs)
    result = collect(name)
    assert len(result["reports"]) == 8 and result["documents_saved"] == 9 and result["failed"] == []
    assert len(result["peers"]) == 5 and len(result["read_yourself"]) == 2

    company = next(e for e in files.read(run, "evidence.json").entries if e.kind == "company")
    assert (company.name, company.type, company.reporting_currency, company.price_currency, company.accounting_standard,
            company.language, company.fiscal_year_end, company.reporting_frequency) == (
        "GDEV Inc.", "operating", "USD", "USD", "IFRS", "English", "12-31", "quarterly")


def test_no_report_of_gdev_is_missing(sources, runs):
    """The third quarter exists only as text. The check says that it has to be read, not that it is missing."""
    name, _ = start(runs)
    collect(name)
    [problem] = run_command(["check", "evidence", "--run", name]).errors
    assert "missing" not in problem.message
    assert "the quarterly report to 2026-09-30 is there, but its figures aren't in the evidence yet" in problem.message


def test_after_reading_the_third_quarter_the_check_passes(sources, runs, tmp_path):
    name, run = start(runs)
    collect(name)
    document = files.read(run, "documents.json").entries[-1]
    entry = {"kind": "fact", "id": "operating_income_q3_2026", "label": "Profit from operations", "value": 19, "unit": "USD millions",
             "concept": "operating_income", "period": {"start": "2026-07-01", "end": "2026-09-30"}, "reliability": "high",
             "source": {"type": "filing", "title": document.title, "published": "2026-11-19", "document": document.file},
             "location": {"section": "Third quarter"}}
    before = {"id": "operating_income_q3_2025", "value": 24.9, "period": {"start": "2025-07-01", "end": "2025-09-30"}}
    for fact in (entry, entry | before):
        (tmp_path / "entry.json").write_text(json.dumps(fact))
        assert run_command(["add", "evidence", "--run", name, "--file", str(tmp_path / "entry.json")]).status == "ok"
    assert run_command(["check", "evidence", "--run", name]).status == "ok"


def test_us_company_passes_the_check_at_once(sources, runs):
    name, _ = start(runs, "TZOO")
    collect(name)
    assert run_command(["check", "evidence", "--run", name]).result == {
        "conflicts": [], "gaps": [], "only_from_data_provider": [], "older_balance_sheets_with_a_gap": [],
        "operating_income_to_calculate_from": []}


def test_twice(sources, runs):
    name, run = start(runs)
    collect(name)
    before = {file: (run / file).read_bytes() for file in ("evidence.json", "documents.json")}
    sources(eodhd=broken("screener"))  # peers aren't chosen again; on another day, the choice could differ
    again = collect(name)
    assert again["failed"] == []
    assert (again["documents_saved"], again["evidence_saved"]) == (0, 0)
    assert before == {file: (run / file).read_bytes() for file in before}


def test_corrections_by_the_agent_stay(sources, runs, tmp_path):
    name, run = start(runs)
    collect(name)
    company = next(e for e in files.read(run, "evidence.json").entries if e.kind == "company")
    (tmp_path / "entry.json").write_text(company.model_copy(update={"type": "lender"}).model_dump_json())
    assert run_command(["add", "evidence", "--run", name, "--file", str(tmp_path / "entry.json"), "--replace"]).status == "ok"
    collect(name)
    assert next(e for e in files.read(run, "evidence.json").entries if e.kind == "company").type == "lender"


def test_a_report_that_the_user_added_before(sources, runs, tmp_path):
    """The same file isn't saved twice, and the other reports are still collected."""
    name, run = start(runs)
    url = "https://www.sec.gov/Archives/edgar/data/1848739/000110465926129945/gdev-ex99d1.htm"
    (tmp_path / "q3.htm").write_bytes(saved_answers.fetch(url))
    assert run_command(["add", "document", "--run", name, "--file", str(tmp_path / "q3.htm"), "--title", "Third quarter",
                        "--published", "2026-11-19"]).status == "ok"
    result = collect(name)
    assert result["failed"] == [] and result["documents_saved"] == 8
    assert len(files.read(run, "documents.json").entries) == 9


@pytest.mark.parametrize("interims, expected", [
    (["2026-06-30"], "half_yearly"), (["2026-03-31", "2026-06-30"], "quarterly"), (["2026-09-30"], "quarterly")])
def test_reporting_frequency_of_a_foreign_company(interims, expected):
    from datetime import date
    from types import SimpleNamespace
    filings = [SimpleNamespace(kind="interim", period_end=date.fromisoformat(d)) for d in interims]
    assert collection._frequency(SimpleNamespace(foreign=True), filings, None, "X.US", "12-31") == expected


def test_sec_fails(sources, runs):
    sources(sec=broken("sec.gov"))
    name, run = start(runs)
    result = collect(name)
    assert result["failed"][0] == "SEC: www.sec.gov: answered with status 503"
    found = {getattr(e, "concept", None) for e in files.read(run, "evidence.json").entries}
    assert {"share_price", "revenue", "peer_ddi_us_revenue"} <= found

    sources()  # the SEC works again
    assert collect(name)["documents_saved"] == 9
    company = next(e for e in files.read(run, "evidence.json").entries if e.kind == "company")
    assert company.accounting_standard == "IFRS", "the entry was incomplete without the SEC and is completed now"


@pytest.mark.parametrize("part", ["sec.gov", "submissions", "_htm.xml"])
def test_nothing_half_finished_after_the_sec_was_down(sources, runs, part):
    """ASML: without its annual report, EODHD's word ADR would have been believed, and would have stayed."""
    sec, eodhd = with_cover(b"Ordinary shares", "ADR")
    sources(sec=broken(part), eodhd=eodhd)
    name, run = start(runs)
    assert "Repeat collect later" in collect(name)["attention"][0]
    assert not {"depositary_receipt", "receipt_count", "share_count"} & set(concepts(run))

    sources(sec=sec, eodhd=eodhd)
    assert collect(name)["failed"] == []
    assert "depositary_receipt" not in concepts(run) and concepts(run)["share_count"].value > 0


def test_eodhd_fails(sources, runs):
    sources(eodhd=broken("eodhd.com"))
    name, run = start(runs)
    result = collect(name)
    assert result["failed"] == ["EODHD: eodhd.com: answered with status 503"]
    assert result["documents_saved"] == 9 and result["evidence_saved"] > 600
    assert [p.where for p in run_command(["check", "evidence", "--run", name]).errors] == ["report", "share_price"]


def test_one_part_of_eodhd_fails(sources, runs):
    sources(eodhd=broken("screener"))
    name, run = start(runs)
    assert collect(name)["failed"] == ["EODHD, peers: eodhd.com: answered with status 503"]
    assert "share_price" in {getattr(e, "concept", None) for e in files.read(run, "evidence.json").entries}


def test_everything_fails(sources, runs):
    sources(sec=broken("sec.gov"), eodhd=broken("eodhd.com"))
    name, _ = start(runs)
    answer = run_command(["collect", "--run", name])
    assert answer.status == "error" and [p.where for p in answer.errors] == ["SEC", "EODHD"]


def test_company_outside_the_us(sources, runs):
    """No filings at the SEC: the check names every report that the user has to provide."""
    name, _ = start(runs, "11B.WAR")
    assert "use add document for its reports" in collect(name)["failed"][0]
    problems = run_command(["check", "evidence", "--run", name]).errors
    assert sum("is missing" in p.message for p in problems) == 6
    assert {"company.accounting_standard", "company.language"} <= {p.where for p in problems}


def test_own_choice_of_peers(sources, runs):
    name, run = start(runs)
    assert collect(name, "--peers", "DDI.US,MYPS")["peers"] == ["DDI.US", "MYPS.US"]
    found = {e.concept for e in files.read(run, "evidence.json").entries if (getattr(e, "concept", "") or "").startswith("peer_")}
    assert {c.split("_")[1] for c in found} == {"ddi", "myps"}


def test_price_in_another_currency(sources, runs):
    """The exchange rate is fetched for the day of the price. Everything else follows in the calculation."""
    def in_euro(url):
        if "EURUSD.FOREX" in url:
            assert "to=2026-12-24" in url
            return json.dumps([{"date": "2026-12-23", "close": 1.06}, {"date": "2026-12-24", "close": 1.07}]).encode()
        content = saved_answers.fetch(url)
        if "fundamentals/GDEV.US" in url:
            found = json.loads(content)
            found["General"]["CurrencyCode"] = "EUR"
            return json.dumps(found).encode()
        return content
    sources(eodhd=in_euro)
    name, run = start(runs)
    assert collect(name)["attention"] == [
        "The reports are in USD, the price is in EUR. Everything is calculated in USD and shown in both."]
    [rate] = [e for e in files.read(run, "evidence.json").entries if getattr(e, "concept", None) == "exchange_rate"]
    assert (rate.value, rate.unit, str(rate.period.end)) == (1.07, "USD per EUR", "2026-12-24")


def with_cover(words: bytes, flag: str | None):
    """GDEV with another cover of its annual report, and with or without the word ADR at EODHD."""
    def sec(url):
        content = saved_answers.fetch(url)
        if url.endswith("_htm.xml"):
            return re.sub(rb"(<dei:Security12bTitle[^>]*>)[^<]*", lambda m: m[1] + words, content)
        return content

    def eodhd(url):
        content = saved_answers.fetch(url)
        if "fundamentals/GDEV.US" in url:
            found = json.loads(content)
            found["General"]["HomeCategory"] = flag
            return json.dumps(found).encode()
        return content
    return sec, eodhd


def concepts(run):
    return {getattr(e, "concept", None): e for e in files.read(run, "evidence.json").entries}


def test_receipt_confirmed_by_the_numbers(sources, runs):
    sources(*with_cover(b"American Depositary Shares, each representing one ordinary share", None))
    name, run = start(runs)
    collect(name)
    ratio = concepts(run)["shares_per_receipt"]
    assert ratio.value == 1 and "the report says 1; the numbers of shares give 0.999" in ratio.text
    assert concepts(run)["receipt_count"].value == 18_176_000


def test_receipt_that_the_numbers_contradict(sources, runs, tmp_path):
    """Mizuho: the report and EODHD say different things. Nobody guesses; the agent has to find out."""
    sources(*with_cover(b"American Depositary Shares, each representing two ordinary shares", "ADR"))
    name, run = start(runs)
    assert "the sources don't agree" in collect(name)["attention"][0]
    assert "shares_per_receipt" not in concepts(run)
    [problem] = [p for p in run_command(["check", "evidence", "--run", name]).errors if p.where == "shares_per_receipt"]
    assert "the report says 2; the numbers of shares give 0.999" in problem.message

    answer = {"kind": "fact", "id": "shares_per_receipt", "label": "Ordinary shares per ADS", "value": 2, "unit": "ratio",
              "concept": "shares_per_receipt", "answers": "How many shares does one ADS stand for?", "reliability": "high",
              "source": {"type": "company", "title": "Page of the depositary bank", "published": "2026-06-01", "url": "https://x.y"},
              "location": {"section": "Terms"}, "period": {"end": "2026-06-01"}}
    (tmp_path / "entry.json").write_text(json.dumps(answer))
    assert run_command(["add", "evidence", "--run", name, "--file", str(tmp_path / "entry.json")]).status == "ok"
    assert "shares_per_receipt" not in {p.where for p in run_command(["check", "evidence", "--run", name]).errors}


def test_ratio_that_nobody_finds(sources, runs, tmp_path):
    """The agent looked everywhere. The run goes on with the receipts counted by EODHD, and the check names it."""
    sources(*with_cover(b"American Depositary Shares, each representing two ordinary shares", "ADR"))
    name, run = start(runs)
    collect(name)
    answer = {"kind": "fact", "id": "shares_per_receipt", "label": "Ordinary shares per ADS", "text": "Not in Item 12 and not at the bank",
              "concept": "shares_per_receipt", "answers": "How many shares does one ADS stand for?", "reliability": "low",
              "source": {"type": "company", "title": "Annual report", "published": "2026-03-31", "url": "https://x.y"},
              "location": {"section": "Item 12"}, "period": {"end": "2025-12-31"}}
    (tmp_path / "entry.json").write_text(json.dumps(answer))
    assert run_command(["add", "evidence", "--run", name, "--file", str(tmp_path / "entry.json")]).status == "ok"
    [problem] = run_command(["check", "evidence", "--run", name]).errors
    assert problem.where == "report", "only the third quarter is left to read"

    from penman_report.calculate.run import calculate
    from penman_report.schemas import CaseFile
    results, _, _ = calculate(files.read(run, "evidence.json"), CaseFile())
    assert {r.id: r.value for r in results.entries}["share_count.reported"] == 18_176_000


@pytest.mark.parametrize("flag", ["ADR", None])
def test_ordinary_shares(sources, runs, flag):
    """ASML: EODHD says receipt, but the report says ordinary shares, and the numbers fit one to one."""
    sources(*with_cover(b"Ordinary shares", flag))
    name, run = start(runs)
    collect(name)
    assert "depositary_receipt" not in concepts(run) and "receipt_count" not in concepts(run)


def test_the_token_is_nowhere(sources, runs, capsys):
    from penman_report.__main__ import main
    name, run = start(runs)
    main(["collect", "--run", name])
    sources(eodhd=broken("eod/GDEV", f"refused api_token={TOKEN}"))
    other, second = start(runs)
    main(["collect", "--run", other])
    assert TOKEN not in capsys.readouterr().out
    for file in [*run.rglob("*"), *second.rglob("*")]:
        assert not file.is_file() or TOKEN.encode() not in file.read_bytes(), file


@pytest.mark.live
def test_live(runs):
    """A complete real run for GDEV. Takes about a minute."""
    name, _ = start(runs)
    assert collect(name)["failed"] == []
    assert not any("is missing" in p.message for p in run_command(["check", "evidence", "--run", name]).errors)
