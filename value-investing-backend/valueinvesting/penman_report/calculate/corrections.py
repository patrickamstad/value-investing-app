"""Section 4: the safe balance sheet and the lasting profit."""
from ..schemas import CaseFile, Effect, Finding
from .book import Book, Missing
from .reformulate import SHEET, net_positions

# How one more unit of each target moves (book value, NOA). Everything else follows from the formulas.
MOVES = {
    "operating_assets": (1, 1), "operating_liabilities": (-1, -1), "financial_assets": (1, 0),
    "financial_liabilities": (-1, 0), "noncontrolling_interest": (-1, 0),
}


def findings(book: Book, case: CaseFile, last_try: bool = False) -> None:
    """The agent's own formulas. They may use each other's results, in any order."""
    waiting = [e for e in case.entries if e.kind == "finding" and e.formula and not book.has(e.id)]
    while waiting:
        later, reason = [], None
        for finding in waiting:
            try:
                book.calc(finding.id, finding.label, finding.formula, finding.inputs, trusted=False)
            except Missing as missing:
                later.append(finding)
                reason = missing
        if len(later) == len(waiting):
            if last_try:
                raise Missing(f"{later[0].id}: {reason}")
            return
        waiting = later


def amounts(book: Book, effects: list[tuple[Effect, str]], target: str) -> tuple[dict, dict]:
    """The increases and decreases of one target as inputs for a sum."""
    plus, minus = {}, {}
    for effect, own_id in effects:
        if effect.target == target:
            source = effect.amount or f"result:{own_id}"
            if not book.has(source.removeprefix("result:")):
                raise Missing(f"'{own_id}' can't be calculated yet, so the corrections are incomplete")
            side = plus if effect.direction == "increase" else minus
            name = source.removeprefix("result:").replace(".", "_")
            while name in plus or name in minus:
                name += "_2"
            side[name] = source
    return plus, minus


def _effects(case: CaseFile) -> list[tuple[Effect, str]]:
    return [(effect, e.id) for e in case.entries if isinstance(e, Finding) for effect in e.effects
            if isinstance(effect, Effect)]


def safe_balance_sheet(book: Book, case: CaseFile) -> None:
    effects = _effects(case)
    for name, label in SHEET.items():
        plus, minus = amounts(book, effects, name)
        book.total(f"{name}.safe", f"{label} after corrections", {"reported": f"result:{name}.reported"} | plus, minus)
    net_positions(book, "safe", "after corrections")


def safe_share_count(book: Book, case: CaseFile) -> None:
    plus, minus = amounts(book, _effects(case), "share_count")
    book.total("share_count.safe", "Number of shares after corrections",
               {"reported": "result:share_count.reported"} | plus, minus)


def reported_profit(book: Book, case: CaseFile) -> None:
    """Operating income of the last twelve months after the fixed tax. Nothing added, nothing removed."""
    formula, inputs = book.last_twelve_months("operating_income")
    book.calc("operating_income.reported", "Operating income, last twelve months", formula, inputs)
    _after_tax(book, "reported", "as reported")


def added_items(book: Book, case: CaseFile) -> None:
    """Income outside operating income that belongs to lasting profit, such as our part of a 20-50% stake."""
    book.value("operating_income.reported")  # without it, there is nothing to add to
    plus, minus = {}, {}
    for item in (e for e in case.entries if e.kind == "profit_item"):
        _item_amount(book, item)
        if item.treatment == "add":
            source = f"result:{item.id}.amount"
            if not item.after_tax:
                source = f"result:{item.id}.after_tax"
                book.calc(f"{item.id}.after_tax", f"{_label(book, item)}, after tax", "amount * (1 - tax_rate)",
                          {"amount": f"result:{item.id}.amount", "tax_rate": "parameter:tax_rate"})
            (plus if item.nature == "income" else minus)[item.id] = source
    book.total("profit.from_stakes", "Items outside operating income, after tax", plus, minus)


def _label(book: Book, item) -> str:
    kind, _, name = item.line.partition(":")
    return book.entries[name].label if kind == "evidence" else book.results[name].label


def _item_amount(book: Book, item) -> None:
    """The item over the last twelve months, if it is reported for several periods; otherwise the single figure."""
    kind, _, name = item.line.partition(":")
    fact = book.facts.get(name) if kind == "evidence" else None
    if fact is None and not (kind == "result" and book.has(name)):
        raise Missing(f"'{name}' for the profit item '{item.id}' is missing")
    formula, inputs = "amount", {"amount": item.line}
    if fact and fact.concept and sum(f.concept == fact.concept for f in book.facts.values()) > 1:
        formula, inputs = book.last_twelve_months(fact.concept)
    book.calc(f"{item.id}.amount", _label(book, item), formula, inputs)


def _after_tax(book: Book, version: str, words: str, plus: dict | None = None, minus: dict | None = None) -> None:
    """Profit of the own business after tax, and the total with everything that is added after tax."""
    book.calc(f"profit.own_business.{version}", f"Profit of the own business after tax, {words}",
              "operating_income * (1 - tax_rate)",
              {"operating_income": f"result:operating_income.{version}", "tax_rate": "parameter:tax_rate"})
    book.total(f"profit.{version}", f"Profit after tax, {words}",
               {"own_business": f"result:profit.own_business.{version}"} | (plus or {}), minus)


def lasting_profit(book: Book, case: CaseFile) -> None:
    """Operating income without the items that won't repeat, then the agent's corrections."""
    before, after = ({}, {}), ({}, {})  # (plus, minus) before and after tax
    for item in (e for e in case.entries if e.kind == "profit_item" and e.treatment == "remove"):
        plus, minus = after if item.after_tax else before
        (minus if item.nature == "income" else plus)[item.id] = f"result:{item.id}.amount"
    book.total("operating_income.lasting", "Operating income without items that won't repeat",
               {"reported": "result:operating_income.reported"} | before[0], before[1])
    plus, minus = amounts(book, _effects(case), "lasting_profit")
    _after_tax(book, "lasting", "that will last",
               {"outside": "result:profit.from_stakes"} | after[0] | plus, after[1] | minus)
