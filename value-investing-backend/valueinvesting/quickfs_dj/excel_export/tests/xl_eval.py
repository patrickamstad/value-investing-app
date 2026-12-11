"""
Tiny Excel formula evaluator for the formulas the export generates (tests only).

Supports numbers, "strings", cell refs ('Sheet'!$C$5, C5), ranges (C5:G5), + - * /, comparisons
(= <> < > <= >=) and IF, IFERROR, AVERAGE, MAX, ABS, AND. Blank cells are None (0 in arithmetic,
skipped by AVERAGE/MAX); text in arithmetic or a division by zero is an error, caught by IFERROR.
"""
import re

from openpyxl.utils import column_index_from_string, get_column_letter


class XLError(Exception):
    pass


_TOKEN = re.compile(r"""
    \s*(?:
      (?P<num>\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)
    | (?P<str>"[^"]*")
    | (?P<ref>(?:'[^']+'!|[A-Za-z_][A-Za-z_ ]*!)?\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}\$?\d+)?)
    | (?P<func>[A-Z]+)\(
    | (?P<op><>|<=|>=|[-+*/(),=<>])
    )""", re.X)


def _tokens(expr):
    pos, out = 0, []
    expr = expr.strip()
    while pos < len(expr):
        m = _TOKEN.match(expr, pos)
        if not m or m.end() == pos:
            raise ValueError(f"cannot parse {expr[pos:]!r} in {expr!r}")
        kind = m.lastgroup
        out.append((kind, m.group(kind)))
        pos = m.end()
    return out


def _num(v):
    if v is None:
        return 0.0
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        return float(v)
    raise XLError(f"#VALUE! ({v!r})")


class Evaluator:
    def __init__(self, wb):
        self.wb = wb
        self.cache = {}

    def cell(self, sheet, coord):
        key = (sheet, coord)
        if key not in self.cache:
            value = self.wb[sheet][coord].value
            if isinstance(value, str) and value.startswith("="):
                try:
                    value = self.formula(sheet, value[1:])
                except (XLError, ZeroDivisionError) as e:
                    value = XLError(str(e))
            self.cache[key] = value
        value = self.cache[key]
        if isinstance(value, XLError):
            raise value
        return value

    def formula(self, sheet, expr):
        self.sheet, self.toks, self.i = sheet, _tokens(expr), 0
        node = self._compare()
        assert self.i == len(self.toks), f"trailing tokens in {expr!r}"
        return node()

    # --- recursive descent parser producing thunks (lazy, so IF/IFERROR only evaluate what they need)
    def _peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else (None, None)

    def _take(self, value=None):
        tok = self.toks[self.i]
        if value is not None:
            assert tok[1] == value, f"expected {value}, got {tok}"
        self.i += 1
        return tok

    def _compare(self):
        left = self._additive()
        kind, op = self._peek()
        if op in ("=", "<>", "<", ">", "<=", ">="):
            self._take()
            right = self._additive()

            def cmp(left=left, right=right, op=op):
                a, b = left(), right()
                if op in ("=", "<>"):
                    a = "" if a is None else a
                    b = "" if b is None else b
                    return (a == b) if op == "=" else (a != b)
                a, b = _num(a), _num(b)
                return {"<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]
            return cmp
        return left

    def _additive(self):
        node = self._term()
        while self._peek()[1] in ("+", "-"):
            op = self._take()[1]
            right = self._term()
            node = (lambda l, r: lambda: _num(l()) + _num(r()))(node, right) if op == "+" else \
                   (lambda l, r: lambda: _num(l()) - _num(r()))(node, right)
        return node

    def _term(self):
        node = self._unary()
        while self._peek()[1] in ("*", "/"):
            op = self._take()[1]
            right = self._unary()
            node = (lambda l, r: lambda: _num(l()) * _num(r()))(node, right) if op == "*" else \
                   (lambda l, r: lambda: _num(l()) / _num(r()))(node, right)
        return node

    def _unary(self):
        if self._peek()[1] == "-":
            self._take()
            inner = self._unary()
            return lambda: -_num(inner())
        if self._peek()[1] == "+":
            self._take()
        return self._primary()

    def _primary(self):
        kind, val = self._take()
        if kind == "num":
            return lambda v=float(val): v
        if kind == "str":
            return lambda v=val[1:-1]: v
        if kind == "op" and val == "(":
            node = self._compare()
            self._take(")")
            return node
        if kind == "ref":
            return self._ref(val)
        if kind == "func":
            args = []
            if self._peek()[1] != ")":
                args.append(self._compare())
                while self._peek()[1] == ",":
                    self._take()
                    args.append(self._compare())
            self._take(")")
            return self._func(val, args)
        raise ValueError(f"unexpected token {val!r}")

    def _ref(self, text):
        sheet = self.sheet
        if "!" in text:
            sheet, text = text.rsplit("!", 1)
            sheet = sheet.strip("'")
        text = text.replace("$", "")
        if ":" in text:
            a, b = text.split(":")
            ca, ra = re.match(r"([A-Z]+)(\d+)", a).groups()
            cb, rb = re.match(r"([A-Z]+)(\d+)", b).groups()
            coords = [f"{get_column_letter(c)}{r}"
                      for r in range(int(ra), int(rb) + 1)
                      for c in range(column_index_from_string(ca), column_index_from_string(cb) + 1)]
            return lambda s=sheet: _Range([self.cell(s, c) for c in coords])
        return lambda s=sheet, c=text: self.cell(s, c)

    def _func(self, name, args):
        def values():
            out = []
            for a in args:
                v = a()
                out.extend(v.items if isinstance(v, _Range) else [v])
            return out

        if name == "IF":
            cond, yes = args[0], args[1]
            no = args[2] if len(args) > 2 else (lambda: False)
            return lambda: yes() if cond() else no()
        if name == "IFERROR":
            def iferror():
                try:
                    v = args[0]()
                    if isinstance(v, XLError):
                        raise v
                    return v
                except (XLError, ZeroDivisionError):
                    return args[1]()
            return iferror
        if name == "AND":
            return lambda: all(bool(a()) for a in args)
        if name == "ABS":
            return lambda: abs(_num(args[0]()))
        if name in ("AVERAGE", "MAX"):
            def agg():
                nums = [float(v) for v in values() if isinstance(v, (int, float)) and not isinstance(v, bool)]
                if not nums:
                    if name == "MAX":
                        return 0.0
                    raise XLError("#DIV/0!")
                return sum(nums) / len(nums) if name == "AVERAGE" else max(nums)
            return agg
        raise ValueError(f"unsupported function {name}")


class _Range:
    def __init__(self, items):
        self.items = items


def evaluate(wb, sheet, coord):
    """Value of a cell; errors are returned as XLError instances."""
    try:
        return Evaluator(wb).cell(sheet, coord)
    except XLError as e:
        return e
