"""
Turns the Markdown of the agent into LaTeX. Only what a report needs is allowed, and everything else gives a clear message:

  ## 2.1                     starts the sub-section; its title is fixed
  ### Any title              a heading without a number
  **bold**  *italic*  [text](https://…)  [[Good]] as a coloured label
  - item    1. item          lists
  | Item | USD M |           tables; a column with |---:| is aligned to the right, as numbers should be
  Note: …                    small print below a table
  > **Question.** … and > **Answer.** …   the box at the start of a section; any other > text becomes a box as well
  $r$ and $$V = …$$          formulas
"""
import re
from collections.abc import Callable

from ..schemas import Problem

LABELS = {
    "ok": ["Good", "Safe", "None", "Low", "Known", "Invest"],
    "medium": ["Partly", "Partly known", "Corrected", "Medium", "Some", "Watch"],
    "bad": ["Weak", "Open", "High", "Serious", "Uncertain", "Pass"],
}
_COLOURS = {label.lower(): colour for colour, labels in LABELS.items() for label in labels}
LONG_TABLE = 25  # rows; longer tables may continue on the next page
_ESCAPED = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&", "#": r"\#", "_": r"\_", "%": r"\%",
            "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", "<": r"\textless{}", ">": r"\textgreater{}", '"': r"\textquotedbl{}"}
_SIGNS = {"−": "$-$", "×": r"$\times$", "÷": r"$\div$", "±": r"$\pm$", "≥": r"$\geq$", "≤": r"$\leq$", "≈": r"$\approx$", "≠": r"$\neq$",
          "→": r"$\rightarrow$", "Δ": r"$\Delta$", "–": "--", "—": "---", "’": "'", "‘": "`", "“": "``", "”": "''", "„": r"\quotedblbase{}",
          "…": r"\ldots{}", "€": r"\texteuro{}", "£": r"\pounds{}", "¥": r"\textyen{}", "•": r"\textbullet{}", "°": r"\textdegree{}",
          "½": r"$\frac{1}{2}$", "₀": r"$_0$", "₁": r"$_1$", "₂": r"$_2$", "²": r"$^2$", "³": r"$^3$", "\u00a0": "~", "\u202f": "~", "\u2009": "~",
          "\u2011": "-", "\u200b": ""}
_MATH = re.compile(r"\$(?=\S)([^$\n]*?\S)\$(?!\d)")  # "US$5 and $10" is no formula
_ALIGNMENT = re.compile(r"\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?")
_FORBIDDEN_IN_MATH = re.compile(r"\\(input|include|write|openin|openout|read|def|let|catcode|csname|usepackage|immediate)\b")


class Converter:
    """One file. Collects all problems, so that the agent can correct them at once."""

    def __init__(self, file: str, titles: dict[str, str] | None = None, decision: str | None = None,
                 fill: Callable[[str], str] | None = None):
        self.file, self.titles, self.decision, self.fill = file, titles or {}, decision, fill
        self.problems: list[Problem] = []
        self.found: list[str] = []  # the sub-sections in their order
        self.boxes: list[str] = []
        self._line = 0

    def _problem(self, message: str) -> None:
        self.problems.append(Problem(where=f"{self.file}, line {self._line}", message=message))

    # --- blocks ---

    def convert(self, text: str) -> str:
        lines = text.replace("\r\n", "\n").split("\n")
        out, i = [], 0
        while i < len(lines):
            self._line, line = i + 1, lines[i]
            if not line.strip():
                i += 1
            elif line.startswith("#"):
                out.append(self._heading(line))
                i += 1
            elif line.lstrip().startswith("$$"):
                i = self._formula(lines, i, out)
            elif line.startswith(">"):
                i = self._take(lines, i, lambda l: l.startswith(">"), self._box, out)
            elif line.lstrip().startswith("|"):
                i = self._take(lines, i, lambda l: l.lstrip().startswith("|"), self._table, out)
            elif _item(line):
                i = self._take(lines, i, lambda l: bool(_item(l)) or (l.startswith("  ") and l.strip()), self._list, out)
            elif line.startswith(("```", "<", "![")):
                self._problem("code, HTML and pictures aren't possible here; charts are made by the code")
                i += 1
            else:
                i = self._take(lines, i, lambda l: l.strip() and not _starts_block(l), self._paragraph, out)
        return "\n\n".join(filter(None, out)) + "\n"

    def _take(self, lines, i, belongs, make, out) -> int:
        end = i + 1
        while end < len(lines) and belongs(lines[end]):
            end += 1
        out.append(make(lines[i:end]))
        return end

    def _heading(self, line: str) -> str:
        level, _, title = line.partition(" ")
        title = title.strip()
        if level == "##":
            number = title.split(" ")[0].rstrip(".")
            if number not in self.titles:
                allowed = ", ".join(self.titles) or "none; use ###"
                self._problem(f"there is no sub-section '{title}' here; allowed: {allowed}")
                return ""
            self.found.append(number)
            return rf"\subsection{{{number} {self.inline(self.titles[number])}}}"
        if level == "###" and title:
            return rf"\subsubsection{{{self.inline(title)}}}"
        self._problem("only '## 2.1' and '### Title' are possible; the title of the section is added by the code")
        return ""

    def _formula(self, lines, i, out) -> int:
        end, text = i, lines[i].strip()
        while text.count("$$") < 2 and end + 1 < len(lines):
            end += 1
            text += "\n" + lines[end].strip()
        if text.count("$$") != 2 or not text.endswith("$$"):
            self._problem("the formula isn't closed with $$")
            return end + 1
        out.append(rf"\begin{{equation}}{self._math(text.strip('$').strip())}\end{{equation}}")
        return end + 1

    def _box(self, lines: list[str]) -> str:
        text = "\n".join(line.lstrip(">").strip() for line in lines)
        question = re.fullmatch(r"\*\*Question\.?\*\*\.?\s*(.+?)\s*\*\*Answer\.?\*\*\.?\s*(.+)", text.strip(), re.S)
        if question:
            self.boxes.append("question")
            return rf"\qa{{{self.inline(question[1])}}}{{{self.inline(question[2])}}}"
        inner = "\n\n".join(self.inline(p) for p in re.split(r"\n\s*\n", text.strip()))
        if self.decision and not self.boxes:
            self.boxes.append("decision")
            return f"\\begin{{decisionbox}}{{{self.decision.upper()}}}\n{inner}\n\\end{{decisionbox}}"
        self.boxes.append("result")
        return f"\\begin{{resultbox}}\n{inner}\n\\end{{resultbox}}"

    def _paragraph(self, lines: list[str]) -> str:
        text = self.inline(" ".join(line.strip() for line in lines))
        note = lines[0].startswith("Note:")
        return rf"\note{{{text.removeprefix('Note:').strip()}}}" if note else text

    def _list(self, lines: list[str]) -> str:
        """Items of one kind; items indented by two or more spaces form a list inside the item above."""
        numbered = _item(lines[0]) == "1"
        kind, items, inner = "enumerate" if numbered else "itemize", [], []

        def close():
            if inner:
                items[-1] += "\n" + self._list([line[_indent(inner[0]):] for line in inner])
                inner.clear()
        for line in lines:
            if line.startswith("  ") and _item(line):
                inner.append(line)
            elif line.startswith("  "):
                if inner:
                    inner[-1] += " " + line.strip()
                else:
                    items[-1] += " " + self.inline(line.strip())
            else:
                close()
                items.append(rf"\item {self.inline(re.sub(r'^([-*]|\d+[.)])\s+', '', line))}")
        close()
        return f"\\begin{{{kind}}}\n" + "\n".join(items) + f"\n\\end{{{kind}}}"

    def _table(self, lines: list[str]) -> str:
        rows = [_cells(line) for line in lines]
        if len(rows) < 3 or not _ALIGNMENT.fullmatch(lines[1].strip()):
            self._problem("a table needs a header, a line such as |---|---:| and at least one row")
            return ""
        columns = len(rows[0])
        for number, row in enumerate(rows):
            if len(row) != columns:
                self._line += number
                self._problem(f"this row has {len(row)} cells, the header has {columns}")
                self._line -= number
                return ""
        right = [cell.endswith(":") for cell in rows[1]]
        layout = "".join("r" if r else "Y" for r in right)
        layout = layout if "Y" in layout else "Y" + layout[1:]

        def row(cells: list[str], bold: bool = False) -> str:
            return "&".join(rf"\textbf{{{self.inline(c)}}}" if bold and c else self.inline(c) for c in cells) + r"\\"
        header, body = row(rows[0], bold=True), "\n".join(row(r) for r in rows[2:])
        if len(rows) - 2 > LONG_TABLE:
            return (f"{{\\tb\\begin{{xltabular}}{{\\textwidth}}{{@{{}}{layout}@{{}}}}\\toprule\n{header}\\midrule\\endhead\n\\bottomrule\\endlastfoot\n"
                    f"{body}\n\\end{{xltabular}}}}")
        return (f"{{\\tb\\begin{{tabularx}}{{\\textwidth}}{{@{{}}{layout}@{{}}}}\\toprule\n{header}\\midrule\n{body}\\bottomrule\n"
                f"\\end{{tabularx}}}}")

    # --- inside a line ---

    def _math(self, text: str) -> str:
        if _FORBIDDEN_IN_MATH.search(text) or "%" in text.replace(r"\%", ""):
            self._problem(f"'{text}' contains something that isn't allowed in a formula")
            return ""
        return "".join(_SIGNS.get(c, c).strip("$") if c in _SIGNS else c for c in text)

    def inline(self, text: str) -> str:
        """Takes out everything that isn't plain text, escapes the rest and puts it back."""
        kept: list[str] = []

        def keep(latex: str) -> str:
            kept.append(latex)
            return f"\x02{len(kept) - 1}\x03"

        if re.search(r"[\x02\x03]", text):
            self._problem("contains a control character")
            return ""
        text = re.sub(r"\\\$", lambda _: keep(r"\$"), text)
        text = re.sub(r"\{\{(.+?)\}\}", lambda m: keep(self._placeholder(m[1].strip())), text)
        text = _MATH.sub(lambda m: keep(f"${self._math(m[1])}$"), text)
        text = re.sub(r"\[\[([^\[\]]+)\]\]", lambda m: keep(self._label(m[1].strip())), text)
        text = re.sub(r"\[([^\[\]]+)\]\((https?://[^\s)]+)\)", lambda m: keep(rf"\href{{{_address(m[2])}}}{{{self._plain(m[1])}}}"), text)
        text = re.sub(r"https?://[^\s)\x02]+[^\s).,;\x02]", lambda m: keep(rf"\url{{{_address(m[0])}}}"), text)
        text = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", "\x04\\1\x05", text, flags=re.S)
        text = re.sub(r"(?<![\w*])\*(?=\S)([^*\n]+?)(?<=\S)\*(?![\w*])", "\x06\\1\x05", text)
        text = self._plain(text).replace("\x04", r"\textbf{").replace("\x06", r"\textit{").replace("\x05", "}")
        while "\x02" in text:
            text = re.sub(r"\x02(\d+)\x03", lambda m: kept[int(m[1])], text)
        return text

    def _plain(self, text: str) -> str:
        out, opened = [], False
        for character in text:
            if character == '"':  # straight quotation marks become pairs
                out.append("''" if opened else "``")
                opened = not opened
            elif character in _ESCAPED:
                out.append(_ESCAPED[character])
            elif character in _SIGNS:
                out.append(_SIGNS[character])
            elif character in "\x02\x03\x04\x05\x06\n\t" or " " <= character <= "~" or "¡" <= character <= "ſ":
                out.append(character)
            else:
                self._problem(f"the character '{character}' can't be printed; write it in Latin letters")
        return "".join(out)

    def _label(self, text: str) -> str:
        colour = _COLOURS.get(text.lower())
        if colour is None:
            self._problem(f"there is no label '{text}'; allowed: {', '.join(l for ls in LABELS.values() for l in ls)}")
            return ""
        return rf"\chip{{{colour}}}{{{text}}}"

    def _placeholder(self, name: str) -> str:
        if self.fill is None:
            self._problem(f"'{{{{{name}}}}}' can't be filled in yet")
            return ""
        try:
            return self.fill(name)
        except LookupError as error:
            self._problem(str(error.args[0]))
            return ""


def _item(line: str) -> str:
    """'-' for a point, '1' for a number, '' for anything else."""
    if re.match(r"\s*[-*]\s+\S", line):
        return "-"
    return "1" if re.match(r"\s*\d+[.)]\s+\S", line) else ""


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _starts_block(line: str) -> bool:
    return line.startswith(("#", ">", "```", "Note:")) or line.lstrip().startswith(("|", "$$")) or bool(_item(line))


def _cells(line: str) -> list[str]:
    line = line.strip().removeprefix("|").removesuffix("|")
    return [cell.strip().replace("\x07", "|") for cell in line.replace(r"\|", "\x07").split("|")]


def _address(url: str) -> str:
    return re.sub(r"([%#&_{}])", r"\\\1", url.replace("\\", "%5C"))
