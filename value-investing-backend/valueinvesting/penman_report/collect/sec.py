"""
Finds and downloads the reports of companies that file with the SEC.

US companies file 10-K (year) and 10-Q (quarter). Foreign companies file 20-F or 40-F (year) and 6-K for everything
else: half-year reports, quarterly results, but also news. Neither the form nor the names of the files say what a 6-K
is, so its text decides.
"""
import json
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from .. import files, state
from ..files import PenmanError, fail
from ..schemas import Document, SourceType
from ..settings import setting
from .base import read_document, save
from .web import Fetch, NotFound, fetcher

TICKERS = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS = "https://data.sec.gov/submissions/"
ARCHIVE = "https://www.sec.gov/Archives/edgar/data/"
ANNUAL = {"10-K", "10-KT", "20-F", "40-F"}
QUARTERLY = {"10-Q", "10-QT"}
YEARS = 5
SMALLEST_REPORT = 20_000  # bytes; results are never shorter
BEGINNING = 15_000  # characters that show what a document is about
FULL_REPORT = 0.3  # of the longest one for the same period; anything shorter only repeats parts of it

_ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4}
_PERIOD = re.compile(r"\b(first|second|third|fourth)[\s-]+(?:fiscal\s+)?quarter\b|\b(?:three|six|nine)\s+months\s+ended\b"
                     r"|\bhalf[\s-]+year\b|\bfirst\s+half\b", re.I)
_RESULTS = re.compile(r"\b(revenues?|net (?:income|loss|profit)|operating (?:income|profit|loss)|profit for the)\b", re.I)
_ENDED = re.compile(r"(?:months|quarter|half[\s-]year|period)\s+ended\s+([A-Z][a-z]+)\.?\s+(\d{1,2}),?\s+(20\d\d)")
_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
           "november", "december"]


@dataclass
class Company:
    cik: int
    ticker: str
    name: str
    exchange: str
    fiscal_year_end: str  # MM-DD
    foreign: bool


@dataclass
class Filing:
    kind: str  # annual or interim
    form: str
    number: str
    filed: date
    period_end: date
    has_data: bool
    main_file: str
    documents: list[str] = field(default_factory=list)

    def title(self, company: str) -> str:
        return f"{company}, Form {self.form} for the period to {self.period_end}"


class Sec:
    def __init__(self, fetch: Fetch | None = None):
        self._fetch = fetch or fetcher({"User-Agent": f"value-investing-app {setting('SEC_CONTACT', 'to ask the SEC')}"})
        self._texts: dict[str, bytes] = {}

    def _json(self, url: str):
        return json.loads(self._fetch(url))

    def address(self, company: Company, filing: Filing, file: str) -> str:
        return f"{ARCHIVE}{company.cik}/{filing.number.replace('-', '')}/{file}"

    def get(self, company: Company, filing: Filing, file: str) -> bytes:
        url = self.address(company, filing, file)
        if url not in self._texts:
            self._texts[url] = self._fetch(url)
        return self._texts[url]

    # --- company ---

    def company(self, ticker: str) -> Company:
        wanted = ticker.upper().removesuffix(".US").replace(".", "-")
        cik = next((c["cik_str"] for c in self._json(TICKERS).values() if c["ticker"].upper() == wanted), None)
        if cik is None:
            raise fail("ticker", f"'{ticker}' doesn't file with the SEC; use add document for its reports")
        found = self._json(f"{SUBMISSIONS}CIK{cik:010}.json")
        end = found.get("fiscalYearEnd") or "1231"
        forms = set(found["filings"]["recent"]["form"])
        return Company(cik=cik, ticker=wanted, name=found["name"], exchange=(found.get("exchanges") or ["unknown"])[0],
                       fiscal_year_end=f"{end[:2]}-{end[2:]}", foreign=not forms & {"10-K", "10-Q"})

    # --- filings ---

    def filings(self, company: Company, data_date: date) -> list[Filing]:
        """The annual reports of the last five years and every interim report after them, oldest first."""
        annual: dict[date, Filing] = {}
        interim, others = [], []
        for filing in self._all(company, data_date):  # newest first
            if filing.form in ANNUAL and len(annual) < YEARS:
                annual.setdefault(filing.period_end, filing)
            elif filing.form in QUARTERLY:
                interim.append(filing)
            elif filing.form == "6-K":
                others.append(filing)
            if len(annual) == YEARS:
                break
        if not annual:
            raise fail("SEC", f"no annual report of {company.name} found before {data_date}")
        newest = max(annual)
        # Canadian companies (40-F) publish the figures of the year in a 6-K, not in the annual form
        first = newest if annual[newest].form == "40-F" else newest + timedelta(days=1)
        found = list(annual.values()) + [f for f in interim if f.period_end > newest]
        for filing in found:
            filing.documents = [filing.main_file, *self._annual_exhibits(company, filing)]
        found += self._reports_in_6k(company, [f for f in others if f.filed > newest], first)
        for filing in found:
            filing.kind = "annual" if filing.period_end <= newest else "interim"
        return sorted(found, key=lambda f: (f.period_end, f.filed))

    def _all(self, company: Company, data_date: date):
        """Every filing of the forms we need, newest first."""
        found = self._json(f"{SUBMISSIONS}CIK{company.cik:010}.json")["filings"]
        pages = [lambda: found["recent"]] + [
            lambda name=page["name"]: self._json(SUBMISSIONS + name) for page in found["files"]]
        for page in pages:  # older pages are only loaded if they are needed
            columns = page()
            for i, form in enumerate(columns["form"]):
                filed = date.fromisoformat(columns["filingDate"][i])
                if filed > data_date or form not in ANNUAL | QUARTERLY | {"6-K"}:
                    continue
                period = columns["reportDate"][i]
                yield Filing(
                    kind="annual" if form in ANNUAL else "interim", form=form, number=columns["accessionNumber"][i],
                    filed=filed, period_end=date.fromisoformat(period) if period else filed,
                    has_data=bool(columns["isXBRL"][i]), main_file=columns["primaryDocument"][i])

    def file_names(self, company: Company, filing: Filing) -> dict[str, int]:
        """All files of a filing with their size in bytes."""
        items = json.loads(self.get(company, filing, "index.json"))["directory"]["item"]
        return {i["name"]: int(i["size"] or 0) for i in items}

    def _readable_files(self, company: Company, filing: Filing) -> list[str]:
        """Names of all files that are long enough to be a report. R1.htm and so on only repeat the data."""
        return [name for name, size in self.file_names(company, filing).items() if size >= SMALLEST_REPORT
                and re.search(r"\.(html?|pdf)$", name, re.I) and not re.fullmatch(r"R\d+\.htm", name)]

    def _annual_exhibits(self, company: Company, filing: Filing) -> list[str]:
        """Some annual reports have their figures in exhibit 13 (10-K) or 99 (40-F)."""
        if filing.form not in ANNUAL:
            return []
        number = "99" if filing.form == "40-F" else "13"
        return [name for name in self._readable_files(company, filing)
                if name != filing.main_file and re.search(rf"ex[-_x]*{number}(\D|\d?\.|$)", name, re.I)]

    def _reports_in_6k(self, company: Company, filings: list[Filing], first: date) -> list[Filing]:
        """Those of the 6-K that are reports about a period that ends on the first day or later."""
        by_period: dict[date, list[tuple[int, Filing]]] = {}
        for filing in filings:
            texts = {name: self._text(company, filing, name) for name in self._readable_files(company, filing)}
            periods = [_reported_period(text, company.fiscal_year_end, filing.filed) for text in texts.values()]
            period = max((p for p in periods if p and p >= first), default=None)
            if period:
                filing.period_end = period
                filing.documents = [n for n in texts if n != filing.main_file] or [filing.main_file]
                by_period.setdefault(period, []).append((sum(map(len, texts.values())), filing))
        return [filing for reports in by_period.values() for length, filing in reports
                if filing.has_data or length >= FULL_REPORT * max(other for other, _ in reports)]

    def _text(self, company: Company, filing: Filing, name: str) -> str:
        try:
            passages = read_document(self.get(company, filing, name), Path(name).suffix)
        except (PenmanError, NotFound):
            return ""
        return "\n".join(p.text for p in passages)

    # --- documents ---

    def download(self, run: Path, company: Company, filings: list[Filing]) -> list[Document]:
        """Save the reports in the run. Files that are already there are left as they are."""
        known = {d.url for d in files.read(run, "documents.json").entries}
        saved = []
        for filing in filings:
            for number, name in enumerate(filing.documents, 1):
                url = self.address(company, filing, name)
                if url in known:
                    continue
                title = filing.title(company.name) + (f", part {number}" if len(filing.documents) > 1 else "")
                saved.append(save(run, self.get(company, filing, name), name, title, filing.filed, SourceType.FILING,
                                  url, added_by="code"))
        return saved


def _reported_period(text: str, fiscal_year_end: str, filed: date) -> date | None:
    """The period a text reports on, or nothing if it isn't a report."""
    start = text[:BEGINNING]
    if not _PERIOD.search(start) or len(_RESULTS.findall(start)) < 3:
        return None
    return _period_end(start, fiscal_year_end, filed)


def _period_end(text: str, fiscal_year_end: str, filed: date) -> date | None:
    """The end of the newest period named in the text: 'ended September 30, 2026' or 'third quarter of 2026'."""
    ends = []
    for month, day, year in _ENDED.findall(text):
        if month.lower() in _MONTHS:
            ends.append(date(int(year), _MONTHS.index(month.lower()) + 1, int(day)))
    if ends := [e for e in ends if e <= filed]:
        return max(ends)
    match = re.search(r"\b(first|second|third|fourth)[\s-]+quarter\b.{0,80}?\b(20\d\d)\b", text, re.I | re.S)
    if not match:
        return None
    last_month = int(fiscal_year_end[:2])
    month = (last_month + 3 * _ORDINALS[match[1].lower()] - 1) % 12 + 1
    year = int(match[2])
    for candidate in (year, year - 1):  # fiscal 2026 can begin in 2025
        end = _last_day(candidate, month)
        if timedelta(0) < filed - end < timedelta(days=200):
            return end
    return None


def _last_day(year: int, month: int) -> date:
    return date(year + month // 12, month % 12 + 1, 1) - timedelta(days=1)


def collect_documents(run: Path, sec: Sec) -> tuple[Company, list[Filing], list[Document]]:
    current = state.load(run)
    company = sec.company(current.ticker)
    filings = sec.filings(company, current.data_date)
    return company, filings, sec.download(run, company, filings)
