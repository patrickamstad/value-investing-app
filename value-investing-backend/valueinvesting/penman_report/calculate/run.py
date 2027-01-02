"""Runs all calculations in the right order, as far as the case allows."""
from ..files import PenmanError
from ..schemas import CaseFile, EvidenceFile, Finding, Problem, ProfitItem, ResultInput, ResultsFile
from . import corrections, drivers, reformulate, scenarios, valuation
from .book import Book, Missing
from .decision import decision, most_cautious
from .formula_calculator import FormulaError, readable

KEY_RESULTS = [
    "price.trading", "exchange_rate.today", "price.today", "value_per_share.required", "value_per_share.reported", "value_per_share.lasting",
    "margin_of_safety.lasting", "reoi.required.safe", "reoi.lasting", "probability_of_loss.all",
    "value_per_share.weighted", "trading.value_per_share.required", "trading.value_per_share.lasting",
    "trading.value_per_share.weighted", "decision.main", "decision.final",
]
_COMPARED = ["value_per_share.lasting", "margin_of_safety.lasting", "probability_of_loss.all", "decision.main"]


def _stages(book: Book, case: CaseFile) -> list:
    return [
        lambda: reformulate.reformulate(book, case),
        lambda: valuation.market(book),
        lambda: corrections.reported_profit(book, case),
        lambda: valuation.value_from_profit(book, "reported", "as reported", "reported"),
        lambda: valuation.profit_from_price(book, "reported", "as reported"),
        lambda: corrections.findings(book, case),
        lambda: corrections.safe_share_count(book, case),
        lambda: corrections.safe_balance_sheet(book, case),
        lambda: corrections.added_items(book, case),
        lambda: corrections.lasting_profit(book, case),
        lambda: valuation.value_from_profit(book, "lasting", "on lasting profit", "safe"),
        lambda: valuation.profit_from_price(book, "safe", "after corrections"),
        lambda: drivers.drivers(book, case),
        lambda: drivers.grid(book, case),
        lambda: corrections.findings(book, case),
        lambda: scenarios.scenarios(book, case),
        lambda: corrections.findings(book, case, last_try=True),
        lambda: decision(book, case),
        lambda: valuation.in_trading_currency(book),
    ]


def _run(evidence: EvidenceFile, case: CaseFile) -> tuple[Book, list[str], list[Problem]]:
    """The results, what is still open, and what is wrong."""
    book, still_open, follow_ups, wrong = Book(evidence), [], [], []
    for stage in _stages(book, case):
        try:
            stage()
        except Missing as missing:
            (follow_ups if missing.follow_up else still_open).append(str(missing))
        except FormulaError as error:
            wrong.append(Problem(where="formula", message=str(error)))
        except PenmanError as error:
            wrong += error.problems
    return book, list(dict.fromkeys(still_open or follow_ups)), wrong


def calculate(evidence: EvidenceFile, case: CaseFile) -> tuple[ResultsFile, list[str], list[Problem]]:
    book, still_open, wrong = _run(evidence, case)
    if book.has("value_per_share.lasting"):
        decisions = {}
        for prefix, other, equally_valid in _variants(case):
            variant, _, problems = _run(evidence, other)
            wrong += [Problem(where=f"{prefix}: {p.where}", message=p.message) for p in problems if p not in wrong]
            _copy_differences(book, variant, prefix)
            if equally_valid and variant.has("decision.main"):
                decisions[prefix] = variant.results["decision.main"].value
        if book.has("decision.main"):
            _final_decision(book, decisions)
    return ResultsFile(entries=list(book.results.values())), still_open, wrong


def _variants(case: CaseFile):
    """The case without each correction, and with each alternative."""
    for entry in case.entries:
        corrects = (isinstance(entry, Finding) and any(e.target != "none" for e in entry.effects)) or (
            isinstance(entry, ProfitItem) and entry.treatment == "remove")
        alternative = getattr(entry, "alternative", None)
        if corrects:
            change = {"effects": []} if isinstance(entry, Finding) else {"treatment": "keep"}
            valid = bool(alternative and not alternative.inputs and alternative.equally_valid)
            yield f"without.{entry.id}", _with(case, entry, change), valid
        if alternative and alternative.inputs:
            change = {"inputs": entry.inputs | alternative.inputs}
            yield f"alternative.{entry.id}", _with(case, entry, change), alternative.equally_valid


def _with(case: CaseFile, entry, change: dict) -> CaseFile:
    return CaseFile.model_construct(
        entries=[e.model_copy(update=change) if e is entry else e for e in case.entries])


def _copy_differences(book: Book, variant: Book, prefix: str) -> None:
    """Add the results of a variant that differ and that lead to value or decision, under their own names."""
    needed, queue = [], [name for name in _COMPARED if variant.has(name)]
    while queue:
        name = queue.pop()
        if name in needed:
            continue
        needed.append(name)
        queue += [i.source.removeprefix("result:") for i in variant.results[name].inputs.values()
                  if i.source.startswith("result:")]

    def differs(name: str) -> bool:
        return name not in book.results or book.results[name].value != variant.results[name].value

    changed = {name for name in needed if differs(name)} | {name for name in _COMPARED if variant.has(name)}
    for name in [n for n in variant.results if n in changed]:
        result = variant.results[name]
        inputs = {
            key: i.model_copy(update={"source": f"result:{prefix}.{i.source.removeprefix('result:')}"})
            if i.source.removeprefix("result:") in changed else i
            for key, i in result.inputs.items()
        }
        book.results[f"{prefix}.{name}"] = result.model_copy(update={"id": f"{prefix}.{name}", "inputs": inputs})


def _final_decision(book: Book, others: dict[str, str]) -> None:
    def given(name):
        return ResultInput(value=book.results[name].value, label=book.results[name].label, **{"from": f"result:{name}"})
    inputs = {"main": given("decision.main")} | {
        prefix.replace(".", "_"): given(f"{prefix}.decision.main") for prefix in others}
    book.text("decision.final", "Decision", "the most cautious decision of all equally valid treatments",
              most_cautious([book.results["decision.main"].value, *others.values()]), "decision", inputs)


def questions(evidence: EvidenceFile, case: CaseFile) -> list[str]:
    """Differences that the agent should look into. They don't stop anything."""
    return corrections.compared_with_provider(_run(evidence, case)[0])


def summary(results: ResultsFile) -> dict:
    """The few numbers that matter for the next decision."""
    found = {r.id: r for r in results.entries}
    return {name: readable(found[name].value, found[name].unit) if isinstance(found[name].value, float)
            else found[name].value for name in KEY_RESULTS if name in found}
