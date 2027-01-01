"""Section 6: value in each scenario, probability of loss and weighted value."""
from ..files import fail
from ..schemas import CaseFile, Judgement, Scenario
from .book import Book
from .corrections import MOVES, amounts


def scenarios(book: Book, case: CaseFile) -> None:
    found = [e for e in case.entries if e.kind == "scenario"]
    for scenario in found:
        _one(book, scenario)
    if found:
        _all(book, found)


def _one(book: Book, s: Scenario) -> None:
    effects = [(effect, s.id) for effect in s.effects]
    book.calc(f"{s.id}.formula", f"{s.name}: profit after tax before further effects", s.formula, s.inputs,
              trusted=False)
    plus, minus = amounts(book, effects, "lasting_profit")
    book.total(f"{s.id}.profit", f"{s.name}: profit after tax", {"profit": f"result:{s.id}.formula"} | plus, minus)

    for part, position in (("book_value", 0), ("noa", 1)):
        plus, minus = {"safe": f"result:{part}.safe"}, {}
        for target, moves in MOVES.items():
            more, less = amounts(book, effects, target)
            if moves[position]:
                up, down = (more, less) if moves[position] > 0 else (less, more)
                plus |= up
                minus |= down
        book.total(f"{s.id}.{part}", f"{s.name}: {'book value' if part == 'book_value' else 'NOA'}", plus, minus)
    plus, minus = amounts(book, effects, "share_count")
    book.total(f"{s.id}.shares", f"{s.name}: number of shares", {"safe": "result:share_count.safe"} | plus, minus)

    book.calc(f"{s.id}.reoi", f"{s.name}: ReOI", "profit - required_return * noa",
              {"profit": f"result:{s.id}.profit", "required_return": "parameter:required_return",
               "noa": f"result:{s.id}.noa"})
    book.calc(f"{s.id}.equity_value", f"{s.name}: value of equity before the limit at zero",
              "book_value + reoi / (required_return - growth)",
              {"book_value": f"result:{s.id}.book_value", "reoi": f"result:{s.id}.reoi",
               "required_return": "parameter:required_return", "growth": "parameter:growth"})
    book.calc(f"{s.id}.value_per_share", f"{s.name}: value per share", "max(0 * equity_value, equity_value) / shares",
              {"equity_value": f"result:{s.id}.equity_value", "shares": f"result:{s.id}.shares"})
    book.calc(f"{s.id}.probability", f"{s.name}: probability", "probability", {"probability": Judgement(
        judgement=s.probability_percent, unit="percent", label=f"Probability of '{s.name}'",
        reason="; ".join(s.probability_reasons))})


def _all(book: Book, found: list[Scenario]) -> None:
    total = sum(s.probability_percent for s in found)
    if total != 100:
        raise fail("scenarios", f"the probabilities add up to {total}%, not 100%")
    price, target = book.value("price.today"), book.value("value_per_share.required")

    def probabilities(condition) -> dict:
        return {s.id: f"result:{s.id}.probability" for s in found if condition(book.value(f"{s.id}.value_per_share"))}

    book.total("probability_of_loss.all", "Probability that the value is below today's price",
               probabilities(lambda value: value < price))
    book.total("probability_of_target.all", "Probability that the value reaches the margin of safety",
               probabilities(lambda value: value >= target * (1 - 1e-9)))
    inputs, parts = {}, []
    for s in found:
        inputs |= {f"{s.id}_probability": f"result:{s.id}.probability", f"{s.id}_value": f"result:{s.id}.value_per_share"}
        parts.append(f"{s.id}_probability * {s.id}_value")
    book.calc("value_per_share.weighted", "Value per share, weighted with the probabilities", " + ".join(parts), inputs)
