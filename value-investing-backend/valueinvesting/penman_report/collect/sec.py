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

from .. import files
from ..files import PenmanError, fail
from ..schemas import Document, SourceType
from ..settings import setting
from .base import AlreadyThere, read_document, save
from .web import Fetch, NotFound, fetcher

TICKERS = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS = "https://data.sec.gov/submissions/"
ARCHIVE = "https://www.sec.gov/Archives/edgar/data/"
ANNUAL = {"10-K", "10-KT", "20-F", "40-F"}
QUARTERLY = {"10-Q", "10-QT"}
YEARS = 5
SAME_TIME = timedelta(days=45)  # between a 40-F and the 6-K with its figures
SMALLEST_REPORT = 20_000  # bytes; results are never shorter
BEGINNING = 15_000  # characters that show what a document is about
FULL_REPORT = 0.3  # of the longest one for the same period; anything shorter only repeats parts of it

_ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4}
_PERIOD = re.compile(r"\b(first|second|third|fourth)[\s-]+(?:fiscal\s+)?quarter\b|\b(?:three|six|nine)\s+months\b|\bQ[1-4]\b"
                     r"|\bhalf[\s-]+year\b|\bfirst\s+half\b", re.I)
_RESULTS = re.compile(r"\b(revenues?|net (?:income|loss|profit)|operating (?:income|profit|loss)|profit for the|adjusted earnings"
                      r"|income attributable|earnings per share|cash flows? from operating)\b", re.I)
_ENDED = re.compile(r"(?:months|quarter|half[\s-]year|period)\s+ended\s+([A-Z][a-z]+)\.?\s+(\d{1,2}),?\s+(20\d\d)")
_ENDED_EUROPEAN = re.compile(r"\b(?:ended|ending|to|until)\s+(\d{1,2})\s+([A-Z][a-z]+)\s+(20\d\d)")
_FIRST_MONTHS = re.compile(r"\b(?:first\s+(three|six|nine)\s+months|(first\s+half|half[\s-]year|H1))\b.{0,40}?\b(20\d\d)\b", re.I | re.S)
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
    industry_code: int | None = None
    predecessor: "Company | None" = None  # filed before a company got a new legal form, and so a new number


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
    cik: int | None = None  # of the predecessor, if it filed this report

    def title(self, company: str) -> str:
        return f"{company}, Form {self.form} for the period to {self.period_end}"


class Sec:
    def __init__(self, fetch: Fetch | None = None):
        self._fetch = fetch or fetcher({"User-Agent": f"value-investing-app {setting('SEC_CONTACT', 'to ask the SEC')}"})
        self._texts: dict[str, bytes] = {}

    def _json(self, url: str):
        return json.loads(self._fetch(url))

    def address(self, company: Company, filing: Filing, file: str) -> str:
        return f"{ARCHIVE}{filing.cik or company.cik}/{filing.number.replace('-', '')}/{file}"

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
        return self._company(cik, wanted)

    def _company(self, cik: int, ticker: str) -> Company:
        found = self._json(f"{SUBMISSIONS}CIK{cik:010}.json")
        end = found.get("fiscalYearEnd") or "1231"
        forms = set(found["filings"]["recent"]["form"])
        return Company(cik=cik, ticker=ticker, name=found["name"], exchange=(found.get("exchanges") or ["unknown"])[0],
                       fiscal_year_end=f"{end[:2]}-{end[2:]}", foreign=not forms & {"10-K", "10-Q"}, industry_code=int(found.get("sic") or 0) or None)

    # --- filings ---

    def filings(self, company: Company, data_date: date) -> list[Filing]:
        """The annual reports of the last five years and every interim report after them, oldest first."""
        annual: dict[date, Filing] = {}
        interim, others = [], []
        for filing in self._all_with_predecessor(company, data_date):  # newest first
            if len(annual) == YEARS and filing.filed < min(a.filed for a in annual.values()) - SAME_TIME:
                break
            if filing.form in ANNUAL and len(annual) < YEARS:
                annual.setdefault(filing.period_end, filing)
            elif filing.form in QUARTERLY:
                interim.append(filing)
            elif filing.form == "6-K":
                others.append(filing)
        if not annual:
            raise fail("SEC", f"no annual report of {company.name} found before {data_date}")
        newest = max(annual)
        company.fiscal_year_end = _real_year_end(company.fiscal_year_end, newest)
        # Canadian companies (40-F) publish the figures of the year in a 6-K, not in the annual form
        figures = _figures_of_40f(annual.values(), others)
        others = [f for f in others if f not in figures]
        first = newest if annual[newest].form == "40-F" and not figures else newest + timedelta(days=1)
        found = list(annual.values()) + figures + [f for f in interim if f.period_end > newest]
        for filing in found:
            filing.documents = [filing.main_file, *self._annual_exhibits(company, filing)]
        found += self._reports_in_6k(company, [f for f in others if f.filed > newest], first)
        for filing in found:
            filing.kind = "annual" if filing.period_end <= newest else "interim"
        return sorted(found, key=lambda f: (f.period_end, f.filed))

    def _all_with_predecessor(self, company: Company, data_date: date):
        """Newest first. The predecessor is only looked for if the company itself has too few annual reports."""
        reports, numbers = [], set()
        for filing in self._all(company, data_date):
            numbers.add(filing.number)
            if filing.form in ANNUAL | QUARTERLY:
                reports.append(filing)
            yield filing
        if sum(f.form in ANNUAL for f in reports) >= YEARS:
            return
        company.predecessor = self._predecessor(company, reports)
        for filing in self._all(company.predecessor, data_date) if company.predecessor else []:
            if filing.number not in numbers:
                filing.cik = company.predecessor.cik
                yield filing

    def _predecessor(self, company: Company, reports: list[Filing]) -> Company | None:
        """
        A company that gets a new holding company also gets a new number at the SEC and seems to have no history. During
        the change, both file one report together, and its header names them both.
        """
        for filing in reports[-3:]:
            header = self._fetch(f"{ARCHIVE}{company.cik}/{filing.number.replace('-', '')}/{filing.number}-index-headers.html")
            for number in {int(n) for n in re.findall(rb"CENTRAL INDEX KEY:\s*(\d+)", header)} - {company.cik}:
                other = self._company(number, company.ticker)
                if any(f.form in ANNUAL and f.filed < filing.filed for f in self._all(other, filing.filed)):
                    return other
        return None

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
            if filing.has_data and texts:
                periods.append(self._period_in_data(company, filing))
            period = max((p for p in periods if p and p >= first), default=None)
            if period:
                filing.period_end = period
                filing.documents = [n for n in texts if n != filing.main_file] or [filing.main_file]
                by_period.setdefault(period, []).append((sum(map(len, texts.values())), filing))
        return [filing for reports in by_period.values() for length, filing in reports
                if filing.has_data or length >= FULL_REPORT * max(other for other, _ in reports)]

    def _period_in_data(self, company: Company, filing: Filing) -> date | None:
        """A filing with data names its period itself. If it is the day of filing, it is no report."""
        name = next((n for n in self.file_names(company, filing) if n.endswith("_htm.xml")), None)
        match = name and re.search(rb"<dei:DocumentPeriodEndDate[^>]*>(\d{4}-\d\d-\d\d)<", self.get(company, filing, name))
        end = date.fromisoformat(match[1].decode()) if match else None
        return end if end and end < filing.filed - timedelta(days=10) else None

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
                try:
                    saved.append(save(run, self.get(company, filing, name), name, title, filing.filed, SourceType.FILING,
                                      url, added_by="code", period_end=filing.period_end))
                except AlreadyThere:  # the user added the same file before
                    continue
        return saved


def _real_year_end(registered: str, last_year: date) -> str:
    """The SEC sometimes has the wrong end of the fiscal year. The last annual report knows better."""
    month, day = map(int, registered.split("-"))
    near = [abs((date(year, month, min(day, 28)) - last_year).days) for year in (last_year.year - 1, last_year.year, last_year.year + 1)]
    return registered if min(near) <= 12 else f"{last_year:%m-%d}"


def _figures_of_40f(annual, others: list[Filing]) -> list[Filing]:
    """For each 40-F, the 6-K with data that was filed at the same time."""
    found = []
    for report in (a for a in annual if a.form == "40-F"):
        near = [f for f in others if f.has_data and abs(f.filed - report.filed) <= SAME_TIME]
        if near:
            best = min(near, key=lambda f: abs(f.filed - report.filed))
            best.period_end = report.period_end
            found.append(best)
    return found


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
    for day, month, year in _ENDED_EUROPEAN.findall(text):
        if month.lower() in _MONTHS and int(day) >= 28:
            ends.append(_last_day(int(year), _MONTHS.index(month.lower()) + 1))
    if ends := [e for e in ends if e <= filed]:
        return max(ends)
    last_month = int(fiscal_year_end[:2])
    if match := re.search(r"\b(?:(first|second|third|fourth)[\s-]+quarter|Q([1-4]))\b.{0,80}?\b(20\d\d)\b", text, re.I | re.S):
        months, year = 3 * (int(match[2] or 0) or _ORDINALS[(match[1] or "first").lower()]), int(match[3])
    elif match := _FIRST_MONTHS.search(text):
        months, year = {"three": 3, "nine": 9}.get((match[1] or "").lower(), 6), int(match[3])
    else:
        return None
    month = (last_month + months - 1) % 12 + 1
    for candidate in (year, year - 1):  # fiscal 2026 can begin in 2025
        end = _last_day(candidate, month)
        if timedelta(0) < filed - end < timedelta(days=200):
            return end
    return None


def _last_day(year: int, month: int) -> date:
    return date(year + month // 12, month % 12 + 1, 1) - timedelta(days=1)
