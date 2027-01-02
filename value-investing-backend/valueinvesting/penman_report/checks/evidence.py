"""Is all evidence there that every report needs? Do the sources agree?"""
from datetime import date, timedelta
from itertools import combinations

from ..calculate.book import Book, Missing
from ..calculate.corrections import income_lines, reports_operating_income
from ..files import PenmanError
from ..schemas import Document, EvidenceFile, Problem, SourceType

YEARS = 5
# After this many days, a report is normally published. Before that, it isn't missing.
DUE = {"yearly": 120, "quarterly": 75, "half_yearly": 120}
MONTHS = {"quarterly": 3, "half_yearly": 6}
DIFFERENCE = 0.005  # sources that differ by more than 0.5% disagree
NOT_BALANCED = 0.005  # of total assets; rounding is allowed
NEAR = timedelta(days=10)
SHARES_DIFFER = 0.15


def check(evidence: EvidenceFile, data_date: date, documents: list[Document] = ()) -> dict:
    """What the agent should know. Raises with everything that is missing or wrong."""
    company = next((e for e in evidence.entries if e.kind == "company"), None)
    if company is None:
        raise PenmanError(Problem(where="company", message="the facts about the company are missing (kind 'company')"))
    gaps = [e for e in evidence.entries if e.kind == "gap"]
    found = [Problem(where="report", message=_what_to_do(name, end, documents))
             for name, end in missing_reports(evidence, data_date, company)
             if not any(abs(g.period_end - end) <= NEAR for g in gaps)]
    found += [Problem(where=f"company.{name}", message="is still unknown; take it from the annual report (add evidence --replace)")
              for name in ("accounting_standard", "language") if getattr(company, name) == "unknown"]
    found += _needed_figures(evidence)
    found += _dates(evidence, data_date)
    if found:
        raise PenmanError(*found)
    return {"conflicts": conflicts(evidence), "gaps": [f"{g.report}: {g.reason}" for g in gaps],
            "only_from_data_provider": _only_from_data_provider(evidence),
            "operating_income_to_calculate_from": [] if reports_operating_income(Book(evidence)) else income_lines(Book(evidence)),
            "older_balance_sheets_with_a_gap": [f"{day}: {d:,.0f}" for day, d in sorted(_differences(Book(evidence)).items()) if d]}


def _only_from_data_provider(evidence: EvidenceFile) -> list[str]:
    """Profit and shares that count for the value but weren't found in a report. Allowed, but nobody should overlook it."""
    book = Book(evidence)
    used = book.last_twelve_months("operating_income")[1] if reports_operating_income(book) else {}
    counts = [f for f in book.facts.values() if f.concept in ("share_count", "receipt_count") and f.value is not None]
    facts = [book.facts[ref.removeprefix("evidence:")] for ref in used.values()]
    unknown_ratio = any(f.concept == "shares_per_receipt" and f.value is None for f in book.facts.values())
    if unknown_ratio:  # then the receipts counted by EODHD are used
        counts = [f for f in counts if f.concept == "receipt_count"]
    if counts and all(f.source.type == SourceType.DATA_PROVIDER for f in counts):
        facts.append(max(counts, key=lambda f: f.period.end))
    return [f"{f.id}: {f.label}; better take it from the report" for f in facts
            if f.source.type == SourceType.DATA_PROVIDER]


def _what_to_do(name: str, end: date, documents: list[Document]) -> str:
    """A report that we have but haven't read is something else than one that is missing."""
    there = [d.id for d in documents if d.period_end and abs(d.period_end - end) <= NEAR]
    if there:
        return f"{name} is there, but its figures aren't in the evidence yet; read {', '.join(there)} and add them"
    return f"{name} is missing; look in all sources, then ask the user"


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
    newer = interim and any(p.end > interim + NEAR for p in periods)  # a newer report says everything an older one did
    if interim and not newer and not there(interim, None):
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
    needed = [("share_price", book.latest)]
    if not any(f.concept == "receipt_count" for f in book.facts.values()):
        needed.append(("share_count", book.latest))
    if reports_operating_income(book):
        needed.insert(0, ("operating_income", book.last_twelve_months))
    elif not income_lines(book):
        found.append(Problem(where="operating_income", message="there is neither an operating income nor any other line of an "
                                                               "income statement from a report"))
    for what, find in needed:
        try:
            find(what)
        except Missing as missing:
            found.append(Problem(where=what, message=str(missing)))
    return found + _currencies_and_receipts(book) + _balance_sheet(book) + _old_profit(book, [e for e in evidence.entries if e.kind == "gap"])


FIND_RATIO = ("Find it: in the description of the shares in the annual report (Item 12 of a 20-F), on the investor pages of the company, or at "
              "the depositary bank (BNY Mellon, JPMorgan, Citi, Deutsche Bank). Add it with unit 'ratio', its source and 'answers'. If it "
              "can't be found, add the entry with a text that says where you looked, and no value: then the receipts counted by EODHD are used")
EXAMINE = ("Each of them can be wrong, also EODHD. Find out which one, then save the right figure with its source and the field "
           "'answers' (add evidence --replace)")


def _currencies_and_receipts(book: Book) -> list[Problem]:
    """What is needed to compare the price of one traded share with the value from the reports."""
    found, company, newest = [], book.entries["company"], {}
    for concept in ("exchange_rate", "depositary_receipt", "shares_per_receipt", "share_count", "receipt_count"):
        facts = [f for f in book.facts.values() if f.concept == concept]
        newest[concept] = max(facts, key=lambda f: f.period.end, default=None)
    if company.price_currency != company.reporting_currency and not newest["exchange_rate"]:
        found.append(Problem(where="exchange_rate", message=f"is missing: {company.reporting_currency} per {company.price_currency}"))
    if newest["depositary_receipt"] and not newest["shares_per_receipt"]:
        found.append(Problem(where="shares_per_receipt", message="a receipt (ADS) is traded, but the sources don't agree how many "
                             f"ordinary shares it stands for. {newest['depositary_receipt'].text or ''} " + FIND_RATIO))
    elif not newest["depositary_receipt"]:
        found += _two_counts(book)
    elif newest["share_count"] and newest["receipt_count"] and not _examined(newest["shares_per_receipt"], newest["share_count"]):
        receipts = newest["share_count"].value / (newest["shares_per_receipt"].value or 1)
        if _far_apart(receipts, newest["receipt_count"].value):
            found.append(Problem(where="shares_per_receipt", message=f"doesn't fit: {newest['share_count'].id} divided by it gives "
                                 f"{receipts:,.0f} receipts, but {newest['receipt_count'].id} says {newest['receipt_count'].value:,.0f}. "
                                 + EXAMINE))
    return found


def _two_counts(book: Book) -> list[Problem]:
    """If the report and EODHD count very differently, receipts are traded, or the share was split in between."""
    counts = [f for f in book.facts.values() if f.concept == "share_count" and f.value is not None]
    reported = max((f for f in counts if f.source.type != SourceType.DATA_PROVIDER), key=lambda f: f.period.end, default=None)
    provider = max((f for f in counts if f.source.type == SourceType.DATA_PROVIDER), key=lambda f: f.period.end, default=None)
    if not reported or not provider or _examined(reported):
        return []
    a, b = (book._resolve(f"evidence:{f.id}")[0].base for f in (reported, provider))
    if not _far_apart(a, b):
        return []
    return [Problem(where="share_count", message=f"{reported.id} says {a:,.0f}, {provider.id} says {b:,.0f}. Was the share split, are "
                    "receipts (ADS) traded, or does the report leave out a class of shares or a second listed company? " + EXAMINE)]


def _far_apart(a: float, b: float) -> bool:
    """New shares and buybacks explain smaller differences."""
    return abs(a / b - 1) > SHARES_DIFFER


def _examined(*facts) -> bool:
    """The agent looked into it and wrote down which question the fact answers."""
    return any(f.answers for f in facts)


def _balance_sheet(book: Book) -> list[Problem]:
    """The newest balance sheet has to add up. If not, a line is missing or has the wrong sign."""
    differences = _differences(book)
    if not differences:
        return [Problem(where="balance sheet", message="no line of a balance sheet")]
    newest = max(differences)
    if not differences[newest]:
        totals = [f.concept for f in book.facts.values() if f.line and f.line.side and f.period.end == newest
                  and f.line.role == "line" and f.concept in ("assets", "liabilities")]
        return [Problem(where="balance sheet", message=f"{name} at {newest} are only there as a total; replace it by the single "
                        "lines of the report") for name in totals]
    return [Problem(where="balance sheet", message=f"the lines at {newest} don't add up: assets less liabilities and equity are "
                    f"{differences[newest]:,.0f} instead of 0; a line is missing or has the wrong sign, see the report")]


def _differences(book: Book) -> dict[date, float]:
    """For each balance sheet: assets less liabilities and equity. Rounding counts as zero."""
    sums: dict[date, dict[str, float]] = {}
    for fact in book.facts.values():
        if fact.line and fact.line.side and fact.line.role == "line" and fact.value is not None:
            sides = sums.setdefault(fact.period.end, {"asset": 0.0, "liability": 0.0, "equity": 0.0})
            sides[fact.line.side] += book._resolve(f"evidence:{fact.id}")[0].base
    found = {day: s["asset"] - s["liability"] - s["equity"] for day, s in sums.items()}
    return {day: 0.0 if abs(d) <= NOT_BALANCED * max(abs(sums[day]["asset"]), abs(sums[day]["liability"])) else d
            for day, d in found.items()}


def _old_profit(book: Book, gaps: list) -> list[Problem]:
    """A report is there for a newer period than profit. Otherwise an old profit would be used without notice."""
    def newest(facts) -> date | None:
        return max((f.period.end for f in facts if f.period.start and f.value is not None), default=None)
    profit = newest(f for f in book.facts.values() if f.concept == "operating_income")
    reports = newest(f for f in book.facts.values() if f.source.type in (SourceType.FILING, SourceType.COMPANY))
    if not reports_operating_income(book) or not profit or not reports or profit >= reports - NEAR or any(abs(g.period_end - reports) <= NEAR for g in gaps):
        return []
    return [Problem(where="operating_income", message=f"is only known until {profit}, but the newest report is for the time "
                    f"until {reports}; add it from the report, or a gap if the company doesn't publish it")]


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
