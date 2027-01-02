"""
Checks and computes formulas written as text, such as "max_exposure * probability".

The agent writes formulas for its own calculations; the standard calculations use the same calculator with our own
formulas. So every result can show its formula, its numbers and its inputs. Units are calculated along with the values.
"""
import ast
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

SCALES = {"": 1.0, "thousands": 1e3, "millions": 1e6, "billions": 1e9}
_PLAIN = {"ratio": 1.0, "count": 1.0, "percent": 0.01}


class FormulaError(ValueError):
    """Says in one sentence what is wrong with a formula."""


@dataclass(frozen=True)
class Quantity:
    """value x scale in base units. dims: for example (('USD', 1), ('share', -1)) for USD per share."""
    value: float
    dims: tuple[tuple[str, int], ...] = ()
    scale: float = 1.0

    @property
    def base(self) -> float:
        return self.value * self.scale


def quantity(value: float, unit: str) -> Quantity:
    """50, 'USD millions' -> Quantity"""
    if unit in _PLAIN:
        return Quantity(value, (), _PLAIN[unit])
    if unit.endswith(" per share"):
        return Quantity(value, ((unit[:3], 1), ("share", -1)))
    if " per " in unit:  # an exchange rate: CNY per USD
        return Quantity(value, tuple(sorted(((unit[:3], 1), (unit[-3:], -1)))))
    first, _, scale = unit.partition(" ")
    return Quantity(value, (("share" if first == "shares" else first, 1),), SCALES[scale])


def unit_name(q: Quantity) -> str:
    """The unit as text. The scale must be one that has a name."""
    word = {v: k for k, v in SCALES.items()}.get(q.scale)
    dims = dict(q.dims)
    if not dims:
        return "ratio"
    if len(dims) == 2 and dims.get("share") == -1 and word == "":
        currency = next(name for name in dims if name != "share")
        if dims[currency] == 1:
            return f"{currency} per share"
    if len(dims) == 2 and "share" not in dims and sorted(dims.values()) == [-1, 1] and word == "":
        return " per ".join(sorted(dims, key=lambda name: -dims[name]))
    if len(dims) == 1 and word is not None:
        name, power = next(iter(dims.items()))
        if power == 1:
            name = "shares" if name == "share" else name
            return f"{name} {word}".strip()
    raise FormulaError(f"the units don't fit: the result would be in {_describe(q)}")


def _describe(q: Quantity) -> str:
    return " x ".join(f"{name}^{power}" if power != 1 else name for name, power in q.dims) or "a plain number"


def _dims(a: Quantity, b: Quantity, sign: int) -> tuple:
    merged = dict(a.dims)
    for name, power in b.dims:
        merged[name] = merged.get(name, 0) + sign * power
    return tuple(sorted((n, p) for n, p in merged.items() if p))


def _add(a: Quantity, b: Quantity, sign: int) -> Quantity:
    if not a.dims and a.value == 0:
        return Quantity(sign * b.value, b.dims, b.scale)
    if not b.dims and b.value == 0:
        return a
    if a.dims != b.dims:
        raise FormulaError(f"the units don't fit: {_describe(a)} and {_describe(b)} can't be added or subtracted")
    return Quantity(a.value + sign * b.value * (b.scale / a.scale), a.dims, a.scale)


def _parse(formula: str) -> ast.expr:
    try:
        return ast.parse(formula.strip(), mode="eval").body
    except (SyntaxError, ValueError):
        raise FormulaError(f"the formula '{formula}' can't be read; check brackets and signs") from None


def check_structure(formula: str, names: set[str], trusted: bool = False) -> ast.expr:
    """Only names, + - * /, brackets and the number 1. Our own formulas (trusted) may use numbers, max and min."""
    tree = _parse(formula)
    used = set()

    def walk(node):
        if isinstance(node, ast.Name):
            used.add(node.id)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            walk(node.left)
            walk(node.right)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            walk(node.operand)
        elif isinstance(node, ast.Constant) and type(node.value) in (int, float):
            if not trusted and node.value != 1:
                raise FormulaError(
                    f"the number {node.value} is typed into the formula; make it an input with a source or a reason")
        elif trusted and isinstance(node, ast.Call) and node.func.id in ("max", "min"):
            for argument in node.args:
                walk(argument)
        else:
            raise FormulaError("only + - * /, brackets and named inputs are allowed in a formula")

    walk(tree)
    if missing := sorted(used - names):
        raise FormulaError(f"'{missing[0]}' is not in the inputs; available: {', '.join(sorted(names)) or 'none'}")
    if unused := sorted(names - used):
        raise FormulaError(f"the input '{unused[0]}' is not used in the formula")
    return tree


def _evaluate(node: ast.expr, inputs: dict[str, Quantity]) -> Quantity:
    if isinstance(node, ast.Name):
        return inputs[node.id]
    if isinstance(node, ast.Constant):
        return Quantity(float(node.value))
    if isinstance(node, ast.UnaryOp):
        q = _evaluate(node.operand, inputs)
        return Quantity(-q.value, q.dims, q.scale)
    if isinstance(node, ast.Call):
        values = [_evaluate(a, inputs) for a in node.args]
        for q in values[1:]:
            _add(values[0], q, 1)  # the units must fit
        return (max if node.func.id == "max" else min)(values, key=lambda q: q.base)
    left, right = _evaluate(node.left, inputs), _evaluate(node.right, inputs)
    if isinstance(node.op, ast.Add):
        return _add(left, right, 1)
    if isinstance(node.op, ast.Sub):
        return _add(left, right, -1)
    if isinstance(node.op, ast.Mult):
        return Quantity(left.value * right.value, _dims(left, right, 1), left.scale * right.scale)
    if right.value == 0:
        raise FormulaError("the formula divides by zero")
    return Quantity(left.value / right.value, _dims(left, right, -1), left.scale / right.scale)


def _in_usual_scale(q: Quantity, inputs: dict[str, Quantity]) -> Quantity:
    """Keep the scale of the inputs: USD millions in, USD millions out."""
    target = 1.0
    if len(q.dims) == 1:
        same = [i.scale for i in inputs.values() if i.dims == q.dims]
        target = same[0] if same else q.scale if q.scale in SCALES.values() else 1.0
    value = float(f"{q.value * (q.scale / target):.12g}")  # removes noise such as 20.000000000000004
    return Quantity(value + 0.0, q.dims, target)  # + 0.0 turns -0.0 into 0.0


def _check_limits(result: Quantity, inputs: dict[str, Quantity]) -> None:
    for name, q in inputs.items():
        if "probability" in name and not (not q.dims and 0 <= q.base <= 1):
            raise FormulaError(f"'{name}' must be between 0 and 1 (or 0 and 100 percent)")
    for name, q in inputs.items():
        if re.match(r"max(imum)?(_|$)", name) and q.dims == result.dims and result.base > q.base * (1 + 1e-9):
            raise FormulaError(f"the result is higher than '{name}'; check the formula")


def show(formula: str, inputs: dict[str, Quantity], result: Quantity) -> str:
    """The formula with numbers instead of names. Amounts are shown in the scale of the result: no 71130 + 19."""
    def number(match):
        q = inputs.get(match[0])
        if q is None:
            return match[0]
        text = f"{q.value * q.scale / result.scale if q.dims and q.dims == result.dims else q.value:.10g}"
        return f"({text})" if text.startswith("-") else text
    return re.sub(r"[a-z][a-z0-9_]*", number, formula)


def readable(value: float, unit: str) -> str:
    """For people: 28.4 USD millions, 49.50 USD per share, 42.9%. Halves are rounded up, as in the reports."""
    def rounded(number: float, digits: str) -> str:
        return f"{Decimal(f'{number:.12g}').quantize(Decimal(digits), ROUND_HALF_UP):,}"
    q = quantity(value, unit)
    if not q.dims:
        return rounded(q.base * 100, "0.1") + "%"
    if len(q.dims) == 1 and len(q.dims[0][0]) == 3:
        return f"{rounded(q.base / 1e6, '0.1')} {q.dims[0][0]} millions"
    return f"{rounded(value, '0.01' if 'share' in unit else '0.0001')} {unit}"


def compute(formula: str, inputs: dict[str, Quantity], trusted: bool = False) -> Quantity:
    tree = check_structure(formula, set(inputs), trusted)
    result = _in_usual_scale(_evaluate(tree, inputs), inputs)
    unit_name(result)  # raises if the unit makes no sense
    if not trusted:
        _check_limits(result, inputs)
    return result
