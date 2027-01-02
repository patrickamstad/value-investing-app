"""Is all evidence there that every report needs? Do the sources agree?"""
from datetime import date, timedelta
from itertools import combinations

from ..calculate.book import Book, Missing
from ..files import PenmanError
from ..schemas import EvidenceFile, Problem, SourceType

YEARS = 5
# After this many days, a report is normally published. Before that, it isn't missing.
DUE = {"yearly": 120, "quarterly": 75, "half_yearly": 120}
MONTHS = {"quarterly": 3, "half_yearly": 6}
DIFFERENCE = 0.005  # sources that differ by more than 0.5% disagree
NEAR = timedelta(days=10)


def check(evidence: EvidenceFile, data_date: date) -> dict:
    """What the agent should know. Raises with everything that is missing or wrong."""
    company = next((e for e in evidence.entries if e.kind == "company"), None)
    if company is None:
        raise PenmanError(Problem(where="company", message="the facts about the company are missing (kind 'company')"))
    gaps = [e for e in evidence.entries if e.kind == "gap"]
    found = [Problem(where="report", message=f"{name} is missing; look in all sources, then ask the user")
             for name, end in missing_reports(evidence, data_date, company)
             if not any(abs(g.period_end - end) <= NEAR for g in gaps)]
    found += _needed_figures(evidence)
    found += _dates(evidence, data_date)
    if found:
        raise PenmanError(*found)
    return {"conflicts": conflicts(evidence), "gaps": [f"{g.report}: {g.reason}" for g in gaps]}


def missing_reports(evidence: EvidenceFile, data_date: date, company) -> list[tuple[str, date]]:
    """Annual reports of the last five years, and the latest interim report. A report is there if a figure is from it."""
    periods = [f.period for f in evidence.entries
               if f.kind == "fact" and f.source.type in (SourceType.FILING, SourceType.COMPANY) and f.period.start]

    def there(end: date, months: int | None) -> bool:
        return any(abs(p.end - end) <= NEAR and (months is None or abs((p.end - p.start).days - months * 30.4) < 20)
                   for p in periods)

    month, day = map(int, company.fiscal_year_end.split("-"))
    newest = _month_end(data_date.year, month, day)
    while newest > data_date - timedelta(days=DUE["yearly"]):
        newest = _month_end(newest.year - 1, month, day)
    years = [_month_end(newest.year - i, month, day) for i in range(YEARS)]
    missing = [(f"the annual report for the year to {end}", end) for end in reversed(years) if not there(end, 12)]

    step = MONTHS.get(company.reporting_frequency)
    interim = None
    for number in range(1, 12 // step) if step else []:
        end = _plus_months(newest, number * step)
        if end <= data_date - timedelta(days=DUE[company.reporting_frequency]):
            interim = end
    if interim and not there(interim, None):
        kind = "quarterly" if step == 3 else "half-year"
        missing.append((f"the {kind} report to {interim}", interim))
    return missing


def _month_end(year: int, month: int, day: int) -> date:
    """28 to 31 mean the end of the month, so that every month works."""
    if day < 28:
        return date(year, month, day)
    return date(year + month // 12, month % 12 + 1, 1) - timedelta(days=1)


def _plus_months(day: date, months: int) -> date:
    total = day.year * 12 + day.month - 1 + months
    return _month_end(total // 12, total % 12 + 1, day.day)


def _needed_figures(evidence: EvidenceFile) -> list[Problem]:
    book, found = Book(evidence), []
    for what, find in (("operating_income", book.last_twelve_months), ("share_price", book.latest),
                       ("share_count", book.latest)):
        try:
            find(what)
        except Missing as missing:
            found.append(Problem(where=what, message=str(missing)))
    if not any(f.line and f.line.statement == "balance_sheet" for f in book.facts.values()):
        found.append(Problem(where="balance sheet", message="no line of a balance sheet"))
    return found


def _dates(evidence: EvidenceFile, data_date: date) -> list[Problem]:
    return [Problem(where=e.id, message=f"is from after the data date {data_date}")
            for e in evidence.entries if e.kind in ("fact", "claim")
            and (e.source.published > data_date or (e.kind == "fact" and e.period.end > data_date))]


def conflicts(evidence: EvidenceFile) -> list[dict]:
    """Figures for the same thing and the same period that differ between sources. The better source counts."""
    order = list(SourceType)
    found, book = [], Book(evidence)
    facts = [f for f in book.facts.values() if f.concept and f.value is not None]
    for a, b in combinations(facts, 2):
        same_period = abs(a.period.end - b.period.end) <= NEAR and (a.period.start is None) == (b.period.start is None) \
            and (a.period.start is None or abs(a.period.start - b.period.start) <= NEAR)
        if a.concept != b.concept or not same_period or a.source.title == b.source.title:
            continue
        x, y = (book._resolve(f"evidence:{f.id}")[0].base for f in (a, b))
        if abs(x - y) > DIFFERENCE * max(abs(x), abs(y)):
            first, second = sorted((a, b), key=lambda f: (order.index(f.source.type), -f.source.published.toordinal(), f.id))
            found.append({"concept": a.concept, "period_end": str(a.period.end),
                          "used": f"{first.id}: {first.value:g} {first.unit} ({first.source.title})",
                          "other": f"{second.id}: {second.value:g} {second.unit} ({second.source.title})"})
    return found
