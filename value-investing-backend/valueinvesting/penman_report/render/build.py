"""
Puts the report together: parameters, contents, seven sections and the appendix. Writes report.tex and report.pdf.
"""
import io
import re
from datetime import date
from pathlib import Path

from pypdf import PdfReader

from .. import files, state
from ..calculate.book import PARAMETERS
from ..files import PenmanError
from ..schemas import EvidenceFile, Problem, ResultsFile
from .latex import make_pdf
from .markdown import Converter
from .structure import APPENDIX, SECTIONS, Part

TEMPLATE = Path(__file__).parent / "template" / "preamble.tex"
READERS = "Industry: Beginner. Method: Beginner"


def build(run: Path) -> dict:
    text = report(run)
    files.write(run / "report.tex", text)
    content = make_pdf(run / "report.tex")
    (run / "report.pdf").write_bytes(content)
    return {"file": str(run / "report.pdf"), "pages": len(PdfReader(io.BytesIO(content)).pages)}


def report(run: Path) -> str:
    """The LaTeX of the whole report. Raises with every problem of every file."""
    evidence, results = files.read(run, "evidence.json"), files.read(run, "results.json")
    company = next((e for e in evidence.entries if e.kind == "company"), None)
    name = _short(company.name) if company else state.load(run).ticker
    found: list[Problem] = []
    body = [_part(run, part, name, results, found) for part in SECTIONS]
    body.append(r"\clearpage\section{Appendix}")
    body += [_sources(evidence) if part.written_by_code else _part(run, part, name, results, found) for part in APPENDIX]
    known = {f"{p.name}.md" for p in SECTIONS + APPENDIX if not p.written_by_code}
    found += [Problem(where=f"sections/{f.name}", message=f"isn't a part of the report; the parts are {', '.join(sorted(known))}")
              for f in sorted((run / "sections").iterdir()) if f.name not in known and not f.name.startswith(".")]
    if found:
        raise PenmanError(*found)
    return "\n".join([TEMPLATE.read_text(encoding="utf-8"), _first_page(run, evidence, results, name), *body, r"\end{document}", ""])


def _part(run: Path, part: Part, company: str, results: ResultsFile, found: list[Problem]) -> str:
    where, file = f"sections/{part.name}.md", run / "sections" / f"{part.name}.md"
    plain = Converter(where)
    title = plain.inline(part.title.format(company=company))
    appendix = part.name.startswith("A")
    heading = rf"\subsection{{{part.name}. {title}}}" if appendix else rf"\clearpage\section{{{part.name}. {title}}}"
    if not file.is_file() or not (text := file.read_text(encoding="utf-8")).strip():
        found.append(Problem(where=where, message=f"is missing: '{part.title.format(company=company)}'"))
        return ""
    decision = next((r.value for r in results.entries if r.id == "decision.final"), "open") if part.name == "1" else None
    converter = Converter(where, part.parts, str(decision) if decision else None)
    latex = converter.convert(text)
    found += converter.problems
    if converter.found != list(part.parts) and not any("there is no sub-section" in p.message for p in converter.problems):
        found.append(Problem(where=where, message=f"needs the sub-sections {', '.join(part.parts)} in this order; "
                                                  f"found: {', '.join(converter.found) or 'none'}"))
    if part.box and converter.boxes[:1] != ["question"]:
        found.append(Problem(where=where, message="must open with its box: > **Question.** … and > **Answer.** …"))
    if part.name == "1" and converter.boxes[:1] != ["decision"]:
        found.append(Problem(where=where, message="must open with the decision in a box: > …"))
    return f"{heading}\n{latex}"


# --- first page ---

def _first_page(run: Path, evidence: EvidenceFile, results: ResultsFile, name: str) -> str:
    current = state.load(run)
    plain = Converter("first page")
    company = next((e for e in evidence.entries if e.kind == "company"), None)
    title = f"{current.ticker} report v{_version(run.name)}"
    full = f"{company.name} ({company.exchange}: {current.ticker})" if company else name
    day = _long_date(current.data_date)
    rows = "\n".join("&".join(plain.inline(cell) for cell in row) + r"\\" for row in _parameters(current, evidence, results))
    return rf"""\fancyhead[L]{{\small {plain.inline(title)}}}\fancyhead[R]{{\small {day}}}
\hypersetup{{pdftitle={{{plain.inline(title)}}}}}
\begin{{document}}
\begin{{center}}{{\Large\bfseries {plain.inline(title)}}}\\[3pt]
{{\large {plain.inline(full)}}}\\[2pt]
{{\small Data as of {day}}}\end{{center}}

{{\tb\begin{{tabularx}}{{\textwidth}}{{@{{}}P{{3.6cm}}P{{5.1cm}}Y@{{}}}}\toprule
\textbf{{Parameter}}&\textbf{{Value}}&\textbf{{Source}}\\\midrule
{rows}\bottomrule
\end{{tabularx}}}}
{{\footnotesize\setlength{{\parskip}}{{0pt}}\setlength{{\cftbeforesecskip}}{{2.5pt}}\renewcommand{{\contentsname}}{{\normalsize Contents}}\renewcommand{{\cftsecfont}}{{\footnotesize\bfseries}}\renewcommand{{\cftsecpagefont}}{{\footnotesize\bfseries}}\renewcommand{{\cftsubsecfont}}{{\footnotesize}}\renewcommand{{\cftsubsecpagefont}}{{\footnotesize}}\tableofcontents}}
"""


def _parameters(current, evidence: EvidenceFile, results: ResultsFile) -> list[tuple[str, str, str]]:
    """In the order that the procedure sets."""
    found, facts = {r.id: r for r in results.entries}, {e.id: e for e in evidence.entries if e.kind == "fact"}
    company = next((e for e in evidence.entries if e.kind == "company"), None)
    ours, percent = "Set for this analysis", lambda name: f"{PARAMETERS[name][0]:.0%}"

    def source(result_id: str) -> tuple[str, str]:
        """Title and date of the newest fact behind a result."""
        used, queue = [], [result_id]
        while queue:
            for entry in found[queue.pop()].inputs.values():
                kind, _, name = entry.source.partition(":")
                if kind == "result":
                    queue.append(name)
                elif kind == "evidence" and name in facts:
                    used.append(facts[name])
        newest = max(used, key=lambda f: f.period.end)
        return newest.source.title, _long_date(newest.period.end)

    rows = [("Procedure version", current.procedure_version, "Step-by-step procedure"), ("Reader levels", READERS, ours),
            ("Margin of safety (MoS)", percent("margin_of_safety"), ours),
            ("Required return r; growth g", f"{percent('required_return')}; {percent('growth')}", "The investor's personal hurdle rate; set for this analysis"),
            ("Tax rate", f"{percent('tax_rate')}, fixed", ours)]
    if "exchange_rate.today" in found:
        rate, (title, day) = found["exchange_rate.today"], source("exchange_rate.today")
        reports, trades = rate.unit.split(" per ")
        rows.append(("Currency", f"{trades} first, then {reports}. 1 {trades} = {rate.value:.4g} {reports} ({day})", title))
    elif company:
        rows.append(("Currency", f"{company.reporting_currency} only", f"Reports and share price are in {company.reporting_currency}"))
    price = "price.trading" if "price.trading" in found else "price.today"
    if price in found:
        title, day = source(price)
        currency = found[price].unit.split(" ")[0]
        rows.append(("Share price", f"{currency} {found[price].value:,.4g} ({day})", title))
    if "share_count.reported" in found:
        title, day = source("share_count.reported")
        count = found["share_count.reported"]
        rows.append(("Share count", f"{readable_count(count.value, count.unit)} {'receipts (ADS)' if 'receipt' in count.label else 'shares'} ({day})", title))
    ratio = next((f for f in facts.values() if f.concept == "shares_per_receipt"), None)
    if ratio:
        rows.append(("Shares per receipt (ADS)", f"{ratio.value:g}" if ratio.value else "Unknown", ratio.source.title))
    filed = [f for f in facts.values() if f.source.type in ("filing", "company") and f.value is not None]
    income = max((f.period.end for f in filed if f.period.start), default=None)
    balance = max((f.period.end for f in filed if f.line and f.line.side), default=None)
    if income and balance:
        rows.append(("Latest financial data", f"Income: {_long_date(income)}. Balance sheet: {_long_date(balance)}", "Reports of the company"))
    return rows


def readable_count(value: float, unit: str) -> str:
    """20,500,000 shares -> 20.500 million"""
    scale = {"shares": 1, "shares thousands": 1e3, "shares millions": 1e6}[unit]
    return f"{value * scale / 1e6:,.3f} million"


def _sources(evidence: EvidenceFile) -> str:
    """Every source once, in the order in which it was added."""
    plain, seen = Converter("sources"), {}
    for entry in evidence.entries:
        if entry.kind in ("fact", "claim"):
            seen.setdefault((entry.source.title, entry.source.url), entry.source)
    items = "\n".join(
        rf"\item {plain.inline(s.title)}, {_long_date(s.published)}." + (f" {plain.inline(s.url)}" if s.url else "") for s in seen.values())
    return ("\\subsection{A11. Sources}\n{\\footnotesize\\raggedright\n\\begin{enumerate}[label={[\\arabic*]},leftmargin=2.2em,itemsep=0pt]\n"
            f"{items}\n\\end{{enumerate}}}}")


# --- small helpers ---

def _long_date(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


def _version(folder: str) -> int:
    """2026-12-28-c -> 3"""
    number = 0
    for letter in folder.rsplit("-", 1)[-1]:
        number = number * 26 + ord(letter) - 96
    return number


def _short(name: str) -> str:
    """'GOOD FOOD HOLDINGS INC.' -> 'Good Food'; the legal form says nothing to a reader."""
    words = re.sub(r"[,.]", "", name).split("/")[0].split()
    while len(words) > 1 and words[-1].lower() in {"inc", "corp", "corporation", "co", "company", "ltd", "limited", "plc", "sa", "se", "nv", "ag",
                                                   "holdings", "holding", "group", "llc", "lp", "&", "the", "and"}:
        words.pop()
    return " ".join(w.capitalize() if name.isupper() and len(w) > 4 else w for w in words)
