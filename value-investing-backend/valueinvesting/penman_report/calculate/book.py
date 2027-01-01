"""Collects the results of one calculation. Every value is stored with its formula, its numbers and its inputs."""
from datetime import date, timedelta

from ..schemas import EvidenceFile, Fact, Judgement, Result, ResultInput, SourceType
from .formula_calculator import FormulaError, Quantity, check_structure, compute, quantity, show, unit_name

# Fixed by the procedure and the same for every company. No decision can change them.
PARAMETERS = {
    "required_return": (0.10, "Required return r"),
    "growth": (0.0, "Growth g"),
    "tax_rate": (0.25, "Tax rate"),
    "margin_of_safety": (0.50, "Required margin of safety"),
    "financial_cash_share": (0.80, "Share of cash that is spare money"),
    "zero": (0.0, "No such item"),
}


class Missing(Exception):
    """Something isn't there yet. The calculation goes on with the parts that don't need it."""

    def __init__(self, message: str, follow_up: bool = False):
        super().__init__(message)
        self.follow_up = follow_up  # only missing because something before it is missing


class Book:
    def __init__(self, evidence: EvidenceFile):
        self.facts = {e.id: e for e in evidence.entries if e.kind == "fact"}
        self.entries = {e.id: e for e in evidence.entries}
        self.results: dict[str, Result] = {}
        self._quantities: dict[str, Quantity] = {}

    # --- inputs ---

    def has(self, *ids: str) -> bool:
        return all(i in self.results for i in ids)

    def value(self, result_id: str) -> float:
        """A number in base units (USD, not USD millions)."""
        return self._quantity(result_id).base

    def _quantity(self, result_id: str) -> Quantity:
        if result_id not in self._quantities:
            raise Missing(f"'{result_id}' can't be calculated yet", follow_up=True)
        return self._quantities[result_id]

    def _resolve(self, source: str | Judgement) -> tuple[Quantity, ResultInput]:
        if isinstance(source, Judgement):
            return quantity(source.judgement, source.unit), _input(source.judgement, source.label, "judgement",
                                                                   source.reason)
        kind, _, name = source.partition(":")
        if kind == "parameter":
            if name not in PARAMETERS:
                raise FormulaError(f"there is no parameter '{name}'; available: {', '.join(PARAMETERS)}")
            value, label = PARAMETERS[name]
            return Quantity(value), _input(value, label, source)
        if kind == "result":
            q = self._quantity(name)
            return q, _input(q.value, self.results[name].label, source)
        entry = self.entries.get(name)
        if entry is None:
            raise Missing(f"evidence '{name}' is missing")
        if getattr(entry, "value", None) is None:
            raise FormulaError(f"evidence '{name}' has no number")
        return quantity(entry.value, entry.unit), _input(entry.value, entry.label, source)

    # --- calculations ---

    def calc(self, result_id: str, label: str, formula: str, inputs: dict, trusted: bool = True) -> float:
        """Compute, store and return the value in base units."""
        resolved = {name: self._resolve(source) for name, source in inputs.items()}
        quantities = {name: q for name, (q, _) in resolved.items()}
        q = compute(formula, quantities, trusted)
        self._quantities[result_id] = q
        self.results[result_id] = Result(
            id=result_id, label=label, formula=formula, calculation=show(formula, quantities), value=q.value,
            unit=unit_name(q), inputs={name: i for name, (_, i) in resolved.items()})
        return q.base

    def total(self, result_id: str, label: str, plus: dict, minus: dict | None = None) -> float:
        """Sum of named inputs. Without any, the result is zero."""
        plus, minus = plus or {"none": "parameter:zero"}, minus or {}
        formula = " + ".join(plus) + "".join(f" - {name}" for name in minus)
        return self.calc(result_id, label, formula, plus | minus)

    def text(self, result_id: str, label: str, rule: str, value: str, unit: str, inputs: dict[str, ResultInput]):
        """A result in words, such as a rating or the decision."""
        self.results[result_id] = Result(
            id=result_id, label=label, formula=rule, value=value, unit=unit, inputs=inputs,
            calculation=", ".join(f"{name}: {i.value}" for name, i in inputs.items()))

    def check(self, formula: str, inputs: dict) -> None:
        """Check a formula of the agent before it is saved. Results may not exist yet; then only the form is checked."""
        try:
            compute(formula, {name: self._resolve(source)[0] for name, source in inputs.items()})
        except Missing:
            check_structure(formula, set(inputs))

    # --- finding facts ---

    def latest(self, concept: str) -> str:
        """The newest fact of this kind. At the same date, a filing counts more than a data provider."""
        found = [f for f in self.facts.values() if f.concept == concept and f.value is not None]
        if not found:
            raise Missing(f"no evidence with the concept '{concept}'")
        return f"evidence:{max(found, key=lambda f: (f.period.end, -_priority(f), f.id)).id}"

    def last_twelve_months(self, concept: str) -> tuple[str, dict[str, str]]:
        """Formula and inputs for the last twelve months, from full years, year-to-date figures or quarters."""
        best: dict[tuple[date, int], Fact] = {}
        for fact in self.facts.values():
            if fact.concept == concept and fact.value is not None and fact.period.start:
                key = (fact.period.end, _months(fact))
                if key not in best or (_priority(fact), fact.id) < (_priority(best[key]), best[key].id):
                    best[key] = fact
        if not best:
            raise Missing(f"no evidence with the concept '{concept}' for a period")
        end = max(e for e, _ in best)

        def find(near: date, months: int) -> Fact | None:
            hits = [f for (e, m), f in best.items() if m == months and abs((e - near).days) <= 10]
            return hits[0] if hits else None

        if year := find(end, 12):
            return "full_year", {"full_year": f"evidence:{year.id}"}
        for months in sorted({m for e, m in best if e == end and m < 12}, reverse=True):
            current = best[(end, months)]
            year = find(current.period.start - timedelta(days=1), 12)
            before = find(_year_earlier(end), months)
            if year and before:
                return "full_year + year_to_date - year_to_date_before", {
                    "full_year": f"evidence:{year.id}", "year_to_date": f"evidence:{current.id}",
                    "year_to_date_before": f"evidence:{before.id}"}
        quarters, until = {}, end
        for number in range(1, 5):
            if not (quarter := find(until, 3)):
                break
            quarters[f"quarter_{number}"] = f"evidence:{quarter.id}"
            until = quarter.period.start - timedelta(days=1)
        if len(quarters) == 4:
            return " + ".join(quarters), quarters
        raise Missing(f"'{concept}' doesn't cover the last twelve months up to {end}")


def _input(value, label, source, reason=None) -> ResultInput:
    return ResultInput(value=value, label=label, reason=reason, **{"from": source})


def _priority(fact: Fact) -> int:
    return list(SourceType).index(fact.source.type)


def _months(fact: Fact) -> int:
    return round(((fact.period.end - fact.period.start).days + 1) / 30.44)


def _year_earlier(day: date) -> date:
    return day.replace(year=day.year - 1, day=28 if (day.month, day.day) == (2, 29) else day.day)
