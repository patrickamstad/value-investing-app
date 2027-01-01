"""Section 5: how well each driver is known, and which combinations of sales and margin are enough."""
from ..schemas import CaseFile, DriverTest, ResultInput
from .book import Book

QUESTIONS = {
    "historical_stability": "How much has it moved?",
    "validity_of_history": "Is the business still the same?",
    "visibility": "Is there evidence about the future?",
    "control": "Does management decide it?",
}


def rating(test: DriverTest) -> str:
    """Four good: known. Two or three good and at most one weak: partly known. Everything else: uncertain."""
    scores = [getattr(test, question).score for question in QUESTIONS]
    if test.hardly_affects_value or scores.count("good") == 4:
        return "known"
    if scores.count("good") >= 2 and scores.count("weak") <= 1:
        return "partly_known"
    return "uncertain"


def drivers(book: Book, case: CaseFile) -> None:
    tests = [e for e in case.entries if e.kind == "driver"]
    for test in tests:
        inputs = {
            name: ResultInput(value=getattr(test, name).score, label=label, reason=getattr(test, name).reason,
                              **{"from": "judgement"})
            for name, label in QUESTIONS.items()
        }
        if test.hardly_affects_value:
            inputs["effect"] = ResultInput(value="hardly any", label="Effect on value",
                                           reason=test.hardly_affects_value, **{"from": "judgement"})
        book.text(f"driver.{test.driver}", f"How well we know: {test.driver.replace('_', ' ')}",
                  "4 good = known; 2-3 good and at most 1 weak = partly known; hardly any effect = known; else uncertain",
                  rating(test), "rating", inputs)
        for name, source in test.values.items():
            label = source.label if not isinstance(source, str) else f"{test.driver}: {name}".replace("_", " ")
            book.calc(f"driver.{test.driver}.{name}", label, "value", {"value": source})


def grid(book: Book, case: CaseFile) -> None:
    """ReOI for every combination of sales and profit margin, with the safe NOA."""
    levels = {e.driver: list(e.values) for e in case.entries if e.kind == "driver"}
    for sales in levels.get("sales", []):
        for margin in levels.get("profit_margin", []):
            book.calc(
                f"grid.{sales}.{margin}", f"ReOI with sales '{sales}' and margin '{margin}'".replace("_", " "),
                "sales * margin + outside - required_return * noa",
                {"sales": f"result:driver.sales.{sales}", "margin": f"result:driver.profit_margin.{margin}",
                 "outside": "result:profit.from_stakes", "required_return": "parameter:required_return",
                 "noa": "result:noa.safe"})
