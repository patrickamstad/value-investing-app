"""
Collects everything the code can find on its own, from all sources.

A source that fails doesn't stop the others; its failure is named in the answer. What is already there stays as it is,
so the command can be repeated at any time.
"""
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from .. import files, state
from ..checks.evidence import YEARS, missing_reports
from ..files import PenmanError
from ..schemas import Company, Fact, Gap, Location, Period, Problem, Source, SourceType
from . import sec_figures
from .base import passages_of
from .eodhd import PAGE, Eodhd, symbol_of
from .receipts import is_receipt, ratio, settle
from .sec import Sec
from .web import NotFound

UNKNOWN = "unknown"
REPEAT = "The SEC gave no answer. Repeat collect later, before you look for missing reports or ask the user for them."
_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
           "December"]
_STANDARDS = {"ifrs-full": "IFRS", "us-gaap": "US GAAP"}


class _Collector:
    def __init__(self, run: Path):
        self.run, self.state = run, state.load(run)
        self.symbol = symbol_of(self.state.ticker)
        self.failed: list[Problem] = []
        self.saved = self.known = 0

    @property
    def sec_is_down(self) -> bool:
        """The SEC gave no answer. That is something else than a company that doesn't file there."""
        return any(p.where.startswith("SEC") and p.message.split(":")[0].endswith("sec.gov") for p in self.failed)

    def attempt(self, source: str, action):
        """The result, or nothing if the source failed."""
        try:
            return action()
        except PenmanError as error:
            self.failed += [Problem(where=source, message=f"{p.where}: {p.message}") for p in error.problems]
        except NotFound:
            self.failed.append(Problem(where=source, message="a file doesn't exist there"))
        except (ET.ParseError, ValueError, KeyError, TypeError, AttributeError) as error:
            self.failed.append(Problem(where=source, message=f"an unexpected answer ({type(error).__name__})"))
        return None

    def keep(self, entries: list) -> None:
        added = files.add_new_evidence(self.run, entries)
        self.saved += added
        self.known += len(entries) - added


def collect(run: Path, peers: list[str] | None = None) -> dict:
    c = _Collector(run)
    day = c.state.data_date
    company, filings, documents, only_text = None, [], [], []

    if sec := c.attempt("SEC", Sec):
        company = c.attempt("SEC", lambda: sec.company(c.state.ticker))
    if company:
        filings = c.attempt("SEC, list of filings", lambda: sec.filings(company, day)) or []
    if filings:
        documents = c.attempt("SEC, reports", lambda: sec.download(run, company, filings)) or []
        facts, only_text = c.attempt("SEC, figures", lambda: sec_figures.evidence(sec, company, filings)) or ([], [])
        c.keep(facts)

    names, others = [], []
    eodhd = c.attempt("EODHD", Eodhd)
    if eodhd and not c.attempt("EODHD", lambda: eodhd.company(c.symbol)):
        eodhd = None
    if eodhd:
        receipt = c.attempt("receipts", lambda: _find_receipt(c, sec, company, filings, eodhd))
        for source, find in (("EODHD, share price", lambda: [eodhd.price(c.symbol, day)]),
                             ("EODHD, number of shares", lambda: [] if receipt is None else [_count(eodhd.shares(c.symbol, day), receipt)]),
                             ("EODHD, figures to compare", lambda: eodhd.figures(c.symbol, day)),
                             ("receipts", lambda: receipt or [])):
            c.keep(c.attempt(source, find) or [])
        if peers or not _has_peers(run):  # another day, the suggestion could differ; the first one stays
            names = [symbol_of(p) for p in peers or []]
            if not names:
                names, others = c.attempt("EODHD, peers", lambda: eodhd.suggest_peers(c.symbol, day)) or ([], [])
            for name in names:
                c.keep(c.attempt(f"EODHD, peer {name}", lambda name=name: eodhd.peer(name, day)) or [])

    c.attempt("company", lambda: _keep_company(c, company, filings, eodhd))
    if eodhd:
        c.keep(c.attempt("EODHD, exchange rate", lambda: _exchange_rate(run, eodhd, day)) or [])
    if company and filings:
        c.attempt("company", lambda: c.keep(_before_the_first_report(run, company, filings, day)))
    if not files.read(run, "evidence.json").entries:
        raise PenmanError(*c.failed)
    return {
        "reports": [f"{f.kind}, {f.form}, period to {f.period_end}, filed {f.filed}" for f in filings],
        "documents_saved": len(documents), "evidence_saved": c.saved, "evidence_already_there": c.known,
        "peers": names, "other_possible_peers": others,
        "read_yourself": only_text,
        "attention": ([REPEAT] if c.sec_is_down else []) + _attention(run, company),
        "failed": [f"{p.where}: {p.message}" for p in c.failed],
    }


def _has_peers(run: Path) -> bool:
    return any(e.kind == "fact" and (e.concept or "").startswith("peer_") for e in files.read(run, "evidence.json").entries)


def _exchange_rate(run: Path, eodhd: Eodhd, day: date) -> list[Fact]:
    company = next((e for e in files.read(run, "evidence.json").entries if e.kind == "company"), None)
    if company is None or company.price_currency == company.reporting_currency:
        return []
    prices = [e for e in files.read(run, "evidence.json").entries if e.kind == "fact" and e.concept == "share_price"]
    if prices:  # the rate of the same day as the price
        day = max(p.period.end for p in prices) + timedelta(days=1)
    return [eodhd.exchange_rate(company.reporting_currency, company.price_currency, day)]


# --- receipts ---

def _newest_annual(filings: list):
    return max((f for f in filings if f.kind == "annual" and f.form != "6-K"), key=lambda f: f.period_end, default=None)


def _find_receipt(c: _Collector, sec, company, filings: list, eodhd: Eodhd) -> list[Fact]:
    """
    The facts about the receipt, or nothing if ordinary shares are traded. The cover of the annual report says what is
    traded. If it isn't clear and only EODHD says receipt, the numbers must show a ratio other than 1: TSMC's cover says
    only "Common Shares", and EODHD also calls ASML's ordinary shares a receipt.
    """
    annual, flagged = _newest_annual(filings), eodhd.is_depositary_receipt(c.symbol)
    if annual is None and c.sec_is_down:
        raise files.fail("receipts", "can't be decided without the annual report")
    titles = sec_figures.titles_of_shares(sec, company, annual) if annual else []
    clear = is_receipt(titles)
    if not clear and not flagged:
        return []
    words, place = ratio(titles), "Cover page"
    if annual and not words:
        place = "Text of the report"
        for document in files.read(c.run, "documents.json").entries:
            if document.period_end == annual.period_end and document.published == annual.filed:
                words = words or ratio([p.text for p in passages_of(c.run, document)])
    counted = _shares_against_receipts(c, sec, company, annual, eodhd)
    price = c.attempt("EODHD, price at home", lambda: eodhd.price_against_home(c.symbol, c.state.data_date))
    settled, explanation = settle(words[0] if words else None, counted, price)
    if titles and not clear and settled in (None, 1.0):
        return []
    return _receipt_facts(c, sec, company, annual, settled, explanation, words, place)


def _shares_against_receipts(c: _Collector, sec, company, annual, eodhd: Eodhd) -> float | None:
    ordinary = sec_figures.all_shares(sec, company, annual) if annual else None
    return ordinary / eodhd.shares(c.symbol, c.state.data_date).value if ordinary else None


def _count(shares: Fact, receipt: list | None) -> Fact:
    """EODHD counts what is traded: receipts, if receipts are traded."""
    if not receipt:
        return shares
    return shares.model_copy(update={"id": shares.id.replace("share_count", "receipt_count"), "concept": "receipt_count",
                                     "label": shares.label.replace("shares", "receipts (ADS)")})


def _receipt_facts(c: _Collector, sec, company, annual, settled, explanation: str, words, place: str) -> list[Fact]:
    day, page = c.state.data_date, f"{PAGE}{c.symbol}"
    market = Source(type=SourceType.DATA_PROVIDER, title=f"EODHD, {c.symbol}", published=day, url=page)
    receipt = Fact(
        kind="fact", id="depositary_receipt", label="Receipts (ADS) are traded, not the ordinary shares", concept="depositary_receipt",
        text=f"Ordinary shares per receipt: {explanation}.", source=market, location=Location(field="General.HomeCategory"),
        period=Period(end=day), reliability="medium")
    if settled is None:
        return [receipt]
    found = dict(kind="fact", id="shares_per_receipt", label="Ordinary shares per receipt (ADS)", value=settled, unit="ratio",
                 concept="shares_per_receipt", text=f"At least two ways agree: {explanation}.", reliability="high")
    if words and words[0] == settled:
        report = Source(type=SourceType.FILING, title=annual.title(company.name), published=annual.filed,
                        url=sec.address(company, annual, annual.main_file))
        return [receipt, Fact(**found, quote=words[1], location=Location(section=place), period=Period(end=annual.period_end), source=report)]
    return [receipt, Fact(**found, location=Location(field="prices and numbers of shares"), period=Period(end=day), source=market)]


# --- the facts about the company ---

def _keep_company(c: _Collector, company, filings: list, eodhd: Eodhd | None) -> None:
    """Save the entry, or complete it if a source failed the last time. Corrections by the agent stay."""
    old = next((e for e in files.read(c.run, "evidence.json").entries if e.kind == "company"), None)
    if old and UNKNOWN not in (old.accounting_standard, old.language):
        c.known += 1
        return
    if not company and not eodhd:
        return
    general = eodhd.company(c.symbol)["General"] if eodhd else {}
    facts = [e for e in files.read(c.run, "evidence.json").entries if e.kind == "fact"]
    currency = _most_common(f.unit[:3] for f in facts if f.source.type == SourceType.FILING and f.unit and f.line) \
        or (eodhd and eodhd.reporting_currency(c.symbol))
    price_currency = eodhd.price_currency(c.symbol) if eodhd else currency
    if not currency:
        raise files.fail("currency", "no source names it; add the entry 'company' yourself")
    month = general.get("FiscalYearEnd")
    year_end = company.fiscal_year_end if company else f"{_MONTHS.index(month) + 1:02}-{_last_day(_MONTHS.index(month) + 1)}"
    standard = _most_common(_STANDARDS.get((f.location.field or "").split(":")[0]) for f in facts if f.line)
    entry = Company(
        kind="company", name=company.name if company else " ".join(general["Name"].split()),
        type="lender" if _lends(company, general) else "operating",
        exchange=company.exchange if company else general["Exchange"], reporting_currency=currency,
        price_currency=price_currency, accounting_standard=standard or UNKNOWN,
        language="English" if company else UNKNOWN, fiscal_year_end=year_end,
        reporting_frequency=_frequency(company, filings, eodhd, c.symbol, year_end))
    if old == entry:
        c.known += 1
    else:
        files.add(c.run, "evidence", entry.model_dump_json(exclude_none=True), replace=old is not None)
        c.saved += 1


def _most_common(values) -> str | None:
    counted = Counter(v for v in values if v)
    return counted.most_common(1)[0][0] if counted else None


def _last_day(month: int) -> int:
    return (date(2023 + month // 12, month % 12 + 1, 1) - timedelta(days=1)).day


def _lends(company, general: dict) -> bool:
    """Banks and lenders: SEC industry codes 6000 to 6199, or the name of the industry."""
    if company and company.industry_code:
        return 6000 <= company.industry_code < 6200
    return any(word in (general.get("Industry") or "") for word in ("Banks", "Credit Services", "Mortgage Finance"))


def _frequency(company, filings: list, eodhd: Eodhd | None, symbol: str, year_end: str) -> str:
    """US companies report every quarter. For others, we look at the periods they reported on."""
    if company and not company.foreign:
        return "quarterly"
    ends = [f.period_end for f in filings if f.kind == "interim"]
    if not ends and eodhd:
        ends = eodhd.quarters(symbol)[:4]
    months = {(e.month - int(year_end[:2])) % 12 for e in ends}
    return "quarterly" if months & {3, 9} else "half_yearly"


def _before_the_first_report(run: Path, company, filings: list, day: date) -> list[Gap]:
    """A young company can't have five annual reports. Those before its first one are no open question."""
    first = min((f.period_end for f in filings if f.kind == "annual"), default=None)
    entry = next((e for e in files.read(run, "evidence.json").entries if e.kind == "company"), None)
    if first is None or entry is None or sum(f.form != "6-K" for f in filings if f.kind == "annual") >= YEARS:
        return []
    missing = missing_reports(files.read(run, "evidence.json"), day, entry)
    return [Gap(kind="gap", id=f"before_first_report_{end:%Y_%m_%d}", report=name, period_end=end,
                reason=f"{company.name} filed its first annual report with the SEC for the year to {first}")
            for name, end in missing if end < first - timedelta(days=10)]


def _attention(run: Path, filer=None) -> list[str]:
    """What the agent has to settle before the numbers can be trusted."""
    entries = files.read(run, "evidence.json").entries
    found = []
    company = next((e for e in entries if e.kind == "company"), None)
    if company and company.reporting_currency != company.price_currency:
        found.append(f"The reports are in {company.reporting_currency}, the price is in {company.price_currency}. Everything is "
                     f"calculated in {company.reporting_currency} and shown in both.")
    ratio_known = next((e for e in entries if e.kind == "fact" and e.concept == "shares_per_receipt"), None)
    if any(e.kind == "fact" and e.concept == "depositary_receipt" for e in entries):
        found.append(f"Receipts (ADS) are traded. One stands for {ratio_known.value:g} ordinary share(s)." if ratio_known else
                     "Receipts (ADS) are traded, and the sources don't agree for how many ordinary shares one stands. Find it out.")
    if filer and filer.industry_code and 6000 <= filer.industry_code < 6400:
        found.append("Banks and insurers need their own calculation, which doesn't exist yet. Don't trust the value.")
    if filer and filer.predecessor:
        found.append(f"{filer.name} is a new legal entity. Older reports are from {filer.predecessor.name}.")
    return found
