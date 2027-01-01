"""
Section 3: the reformulated balance sheet. The agent says what each line is; the code applies the fixed rules:
cash is 80% financial, stakes under 20% are financial, all other stakes belong to the business.
"""
from ..files import fail
from ..schemas import CaseFile, Fact, LineType
from .book import Book, Missing

SHEET = {
    "operating_assets": "Operating assets",
    "operating_liabilities": "Operating liabilities",
    "financial_assets": "Financial assets",
    "financial_liabilities": "Financial liabilities",
    "noncontrolling_interest": "Noncontrolling interest",
}
TOLERANCE = 0.001  # of total assets, for rounding in the filing


def types_of_lines(facts: list[Fact], decisions: list[LineType], all_facts: dict[str, Fact]) -> dict[str, LineType]:
    """Each line with its type. A type also counts for the same concept in other periods."""
    by_line, by_concept = {}, {}
    for decision in decisions:
        name = decision.line.removeprefix("evidence:")
        if name in by_line:
            raise fail(decision.id, f"the line '{name}' is used twice, also in '{by_line[name].id}'")
        by_line[name] = decision
        if name in all_facts and all_facts[name].concept:
            by_concept[all_facts[name].concept] = decision
    return {f.id: t for f in facts if (t := by_line.get(f.id) or by_concept.get(f.concept))}


def reformulate(book: Book, case: CaseFile) -> None:
    lines = [f for f in book.facts.values()
             if f.line and f.line.statement == "balance_sheet" and f.line.role == "line" and f.value is not None]
    if not lines:
        raise Missing("the evidence has no balance sheet")
    day = max(f.period.end for f in lines)
    lines = [f for f in lines if f.period.end == day]
    types = types_of_lines(lines, [e for e in case.entries if e.kind == "line_type"], book.facts)

    untyped = [f.id for f in lines if f.id not in types and f.line.side != "equity"]
    untyped += [f.id for f in lines if f.id not in types and f.concept == "noncontrolling_interest"]
    if untyped:
        raise Missing(f"these lines of the balance sheet have no type: {', '.join(untyped)}")

    sums = {name: {} for name in SHEET}
    cash, equity = {}, {}
    for fact in lines:
        source, kind = f"evidence:{fact.id}", types.get(fact.id)
        if kind is None:
            equity[fact.id] = source
        elif kind.type == "noncontrolling_interest":
            sums["noncontrolling_interest"][fact.id] = source
        elif fact.line.side == "equity":
            raise fail(kind.id, f"'{fact.id}' is equity; only noncontrolling interest needs a type there")
        elif kind.type == "cash":
            cash[fact.id] = source
        else:
            financial = kind.type == "financial" or (kind.type == "stake" and kind.ownership_percent < 20)
            side = "assets" if fact.line.side == "asset" else "liabilities"
            sums[f"{'financial' if financial else 'operating'}_{side}"][fact.id] = source

    if cash:
        book.total("cash.reported", "Cash and cash equivalents", cash)
        share = {"cash": "result:cash.reported", "financial_share": "parameter:financial_cash_share"}
        book.calc("cash.financial", "Spare cash", "cash * financial_share", share)
        book.calc("cash.operating", "Working cash", "cash * (1 - financial_share)", share)
        sums["financial_assets"]["spare_cash"] = "result:cash.financial"
        sums["operating_assets"]["working_cash"] = "result:cash.operating"
    for name, label in SHEET.items():
        book.total(f"{name}.reported", label, sums[name])
    net_positions(book, "reported", "as reported")

    if not equity:
        raise Missing("the evidence has no line for shareholders' equity")
    book.total("equity.reported", "Shareholders' equity in the filing", equity)
    difference = book.value("book_value.reported") - book.value("equity.reported")
    assets = book.value("operating_assets.reported") + book.value("financial_assets.reported")
    if abs(difference) > TOLERANCE * abs(assets):
        raise fail("balance sheet", f"NOA - NFO - NCI gives {book.results['book_value.reported'].value:g}, but the "
                                    f"filing says {book.results['equity.reported'].value:g}; is a line missing or on "
                                    f"the wrong side?")


def net_positions(book: Book, version: str, words: str) -> None:
    """NOA, NFO and book value from the five sums."""
    def ref(name):
        return f"result:{name}.{version}"
    book.calc(f"noa.{version}", f"Net operating assets, {words}", "operating_assets - operating_liabilities",
              {n: ref(n) for n in ("operating_assets", "operating_liabilities")})
    book.calc(f"nfo.{version}", f"Net financial obligations, {words}", "financial_liabilities - financial_assets",
              {n: ref(n) for n in ("financial_liabilities", "financial_assets")})
    book.calc(f"book_value.{version}", f"Book value, {words}", "noa - nfo - noncontrolling_interest",
              {n: ref(n) for n in ("noa", "nfo", "noncontrolling_interest")})
