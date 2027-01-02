"""T24: prices, shares, figures to compare and peers, with saved real answers of EODHD."""
import json
from datetime import date, timedelta

import pytest

from penman_report.checks.evidence import conflicts
from penman_report.collect.eodhd import Eodhd, _distance, _public_since, _year_before, symbol_of
from penman_report.collect.web import NotFound
from penman_report.files import PenmanError
from penman_report.schemas import EvidenceFile

from . import saved_answers

DATA_DATE = date(2026, 12, 28)
TOKEN = "a-secret-token"


@pytest.fixture(scope="module")
def eodhd():
    return Eodhd(saved_answers.fetch, TOKEN)


def changed(**answers):
    """EODHD with other answers for some addresses: part of the address -> function that changes the answer."""
    def fetch(url):
        found = json.loads(saved_answers.fetch(url))
        for part, change in answers.items():
            if part in url:
                found = change(found)
        return json.dumps(found).encode()
    return Eodhd(fetch, TOKEN)


# --- price ---

def test_price_of_gdev(eodhd):
    """6.215, as in report v3. The close of the data date itself was 6.7301."""
    price = eodhd.price("GDEV.US", DATA_DATE)
    assert (price.value, price.unit, price.period.end, price.concept) == (
        6.215, "USD per share", date(2026, 12, 24), "share_price")
    assert price.source.url == "https://eodhd.com/financial-summary/GDEV.US"


def test_the_close_of_the_data_date_is_never_used():
    """Even if EODHD sent it, or a later one."""
    asked = []

    def fetch(url):
        asked.append(url)
        return saved_answers.fetch(url)
    Eodhd(fetch, TOKEN).price("GDEV.US", DATA_DATE)
    assert any("to=2026-12-27" in url for url in asked)


def test_price_in_another_currency(eodhd):
    price = eodhd.price("11B.WAR", DATA_DATE)
    assert (price.value, price.unit) == (110.4, "PLN per share")


def test_pence_become_pounds():
    def in_pence(found):
        found["General"]["CurrencyCode"] = "GBX"
        return found
    london = changed(fundamentals=in_pence)
    price = london.price("GDEV.US", DATA_DATE)
    assert (price.value, price.unit, london.price_currency("GDEV.US")) == (0.06215, "GBP per share", "GBP")


def test_no_price():
    with pytest.raises(PenmanError, match="no price of GDEV.US in the 30 days before 2026-12-28"):
        changed(eod=lambda found: []).price("GDEV.US", DATA_DATE)


def test_price_against_the_home_exchange():
    """One receipt costs 6.215 dollars, the share at home 110.40 zloty; at 4 zloty per dollar, that is 0.225 shares."""
    def home(found):
        found["General"]["PrimaryTicker"] = "11B.WAR"
        return found

    def fetch(url):
        if "PLNUSD.FOREX" in url:
            return b'[{"date": "2026-12-24", "close": 0.25}]'
        found = json.loads(saved_answers.fetch(url))
        return json.dumps(home(found) if "fundamentals/GDEV" in url else found).encode()
    assert Eodhd(fetch, TOKEN).price_against_home("GDEV.US", DATA_DATE) == pytest.approx(6.215 / (110.4 * 0.25))
    assert Eodhd(saved_answers.fetch, TOKEN).price_against_home("GDEV.US", DATA_DATE) is None


# --- shares and figures ---

def test_shares(eodhd):
    shares = eodhd.shares("GDEV.US", DATA_DATE)
    assert (shares.value, shares.unit, shares.period.end) == (18_176_000, "shares", date(2026, 9, 30))


def test_nothing_from_after_the_data_date(eodhd):
    """In March 2026, the annual report 2025 wasn't out yet."""
    early = date(2026, 3, 30)
    assert max(f.period.end for f in eodhd.figures("GDEV.US", early)) == date(2024, 12, 31)
    assert max(f.period.end for f in eodhd.figures("GDEV.US", date(2026, 3, 31))) == date(2025, 12, 31)
    assert eodhd.shares("GDEV.US", early).period.end == date(2025, 9, 30)
    for fact in [*eodhd.figures("GDEV.US", early), eodhd.shares("GDEV.US", early)]:
        assert fact.source.published <= early


@pytest.mark.parametrize("filed, kind, expected", [
    ("2026-03-31", "yearly", date(2026, 3, 31)), (None, "yearly", date(2026, 4, 30)),
    ("2025-12-31", "yearly", date(2026, 4, 30)), ("2024-08-29", "quarterly", date(2026, 3, 16))])
def test_missing_or_impossible_filing_dates(filed, kind, expected):
    assert _public_since({"filing_date": filed}, date(2025, 12, 31), kind) == expected


@pytest.mark.parametrize("end, start", [
    (date(2025, 12, 31), date(2025, 1, 1)), (date(2026, 3, 31), date(2025, 4, 1)), (date(2024, 2, 29), date(2023, 3, 1)),
    (date(2025, 2, 28), date(2024, 3, 1)), (date(2024, 12, 31), date(2024, 1, 1))])
def test_start_of_a_year(end, start):
    assert _year_before(end) + timedelta(days=1) == start


def test_figures(eodhd):
    found = {(f.concept, f.period.end.year): (f.value, f.unit) for f in eodhd.figures("GDEV.US", DATA_DATE)}
    assert len(found) == 15
    assert found["operating_income", 2025] == (71_140, "USD thousands")
    assert found["revenue", 2021] == (434_094, "USD thousands")


def test_a_difference_to_the_filing_is_a_conflict_and_the_filing_counts(eodhd):
    """A real one: for 2022, EODHD leaves out a write-down. Report v3 found the same difference."""
    from penman_report.calculate.book import Book
    from penman_report.collect import sec_figures
    from penman_report.collect.sec import Sec

    sec = Sec(saved_answers.fetch)
    company = sec.company("GDEV")
    filed, _ = sec_figures.evidence(sec, company, sec.filings(company, DATA_DATE))

    both = EvidenceFile(entries=filed + eodhd.figures("GDEV.US", DATA_DATE))
    with_eodhd = [c for c in conflicts(both) if "EODHD" in c["other"] + c["used"]]
    assert all("EODHD" in c["other"] for c in with_eodhd)
    [found] = [c for c in with_eodhd if c["concept"] == "operating_income"]  # 9 thousand of difference in 2025 are none
    assert found["period_end"] == "2022-12-31"
    assert found["used"].startswith("operating_income_12m_2022_12_31: 18847 USD thousands (GDEV Inc.")
    assert found["other"].startswith("operating_income_eodhd_2022_12_31: 117178 USD thousands (EODHD")

    used = Book(both).last_twelve_months("operating_income")
    assert used == Book(EvidenceFile(entries=filed)).last_twelve_months("operating_income")


# --- peers ---

def test_peers(eodhd):
    chosen, others = eodhd.suggest_peers("GDEV.US", DATA_DATE)
    assert chosen == ["GRVY.US", "DDI.US", "SOHU.US", "GCL.US", "MYPS.US"]  # Gravity reports in Korean won
    assert "PLTK.US" in others and "GDEV.US" not in chosen + others
    assert eodhd.suggest_peers("11B.WAR", DATA_DATE)[0][0] == "BLO.WAR"


def test_other_shares_of_the_same_company_are_no_peers():
    """Berkshire's A share isn't a peer of its B share."""
    def fetch(url):
        if "fundamentals" in url and not saved_answers._file(url).exists():
            raise NotFound(url)
        found = json.loads(saved_answers.fetch(url))
        if "fundamentals" in url:
            found["General"]["CIK"] = "1"
        return json.dumps(found).encode()
    with pytest.raises(PenmanError, match="no peers"):
        Eodhd(fetch, TOKEN).suggest_peers("GDEV.US", DATA_DATE)


def test_figures_of_a_peer(eodhd):
    facts = eodhd.peer("DDI.US", DATA_DATE)
    assert len(facts) == 6 and {f.concept for f in facts} == {"peer_ddi_us_revenue", "peer_ddi_us_operating_income"}
    assert facts[0].label == "Doubledown Interactive Co Ltd (DDI.US): revenue"


def test_distance():
    assert _distance(50, 100) == pytest.approx(_distance(200, 100))


# --- names and the key ---

@pytest.mark.parametrize("ticker, symbol", [("GDEV", "GDEV.US"), ("brk.b", "BRK-B.US"), ("11B.WAR", "11B.WAR"), ("GDEV.US", "GDEV.US")])
def test_symbols(ticker, symbol):
    assert symbol_of(ticker) == symbol


@pytest.mark.parametrize("problem", ["missing", "nonsense"])
def test_the_token_is_in_no_message(problem):
    def fetch(url):
        assert TOKEN in url
        if problem == "missing":
            raise NotFound(url)
        return b"<html>"
    with pytest.raises(PenmanError) as error:
        Eodhd(fetch, TOKEN).price("GDEV.US", DATA_DATE)
    assert TOKEN not in str(error.value)


def test_the_token_is_in_no_fact(eodhd):
    facts = [eodhd.price("GDEV.US", DATA_DATE), eodhd.shares("GDEV.US", DATA_DATE), *eodhd.figures("GDEV.US", DATA_DATE),
             *eodhd.peer("DDI.US", DATA_DATE)]
    assert not any(TOKEN in f.model_dump_json() for f in facts)


@pytest.mark.live
def test_live():
    price = Eodhd().price("GDEV.US", DATA_DATE)
    assert price.value == 6.215
