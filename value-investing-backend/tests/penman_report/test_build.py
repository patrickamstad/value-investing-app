"""T27: the template and the command build, with a short report about Bean & Co."""
import io
import re

import pytest
from pypdf import PdfReader, PdfWriter

from penman_report import state
from penman_report.__main__ import run_command
from penman_report.files import PenmanError
from penman_report.render import build, latex
from penman_report.render.build import _short, _version
from penman_report.render.structure import APPENDIX, SECTIONS

from .bean import CASE, EVIDENCE
from .examples import COMPANY

BOX = "> **Question.** What do we ask in this section?\n> **Answer.** This is the answer, with 50% and R&D.\n\n"
SPECIAL = "Costs rose by 12% & sales fell; US$5 and $10 are amounts, file_name #1 costs ~3 {or} 4^2, \"quoted\" − × ÷ ≥ € £ é."
TABLE = "| Item | USD M |\n|---|---:|\n| Coffee & cake | 1,000 |\n| **Profit** | −5.0% |\n\nNote: Rounded to USD 1M.\n"


def texts() -> dict[str, str]:
    """One file per part, as the agent writes them."""
    found = {}
    for part in SECTIONS + APPENDIX:
        if part.written_by_code:
            continue
        body = BOX if part.box else ""
        body += "".join(f"## {number}\n\nText of {number}.\n\n" for number in part.parts) or f"Text of {part.name}.\n"
        found[part.name] = body
    found["1"] = "> A share is worth **USD 48.50** and costs USD 20.\n\n**The company.** It sells coffee.\n"
    found["2"] = found["2"].replace("Text of 2.1.", f"{SPECIAL}\n\n{TABLE}\n- first\n- second\n  - inside\n\n1. one\n2. two")
    found["3"] = found["3"].replace("Text of 3.1.", "With $r = 10\\%$:\n\n$$V = CSE + \\frac{ReOI}{r}$$\n\n### A heading\n\n[[Good]] and [[Open]].")
    return found


@pytest.fixture
def bean(run, add):
    for entry in [COMPANY, *EVIDENCE]:
        assert add("evidence", entry).status == "ok"
    for entry in CASE:
        assert add("decision", entry).status == "ok"
    state.mark_passed(run, "evidence")
    assert run_command(["calculate", "--run", f"BEAN/{run.name}"]).status == "ok"
    for name, text in texts().items():
        (run / "sections" / f"{name}.md").write_text(text)
    return run


@pytest.fixture
def no_docker(monkeypatch):
    empty = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(200, 200)
    writer.write(empty)
    monkeypatch.setattr(build, "make_pdf", lambda source: empty.getvalue())


def command(run):
    return run_command(["build", "--run", f"BEAN/{run.name}"])


def test_build_refuses_before_the_case_is_checked(bean, no_docker):
    answer = command(bean)
    assert answer.status == "error" and "run 'check case' first" in answer.errors[0].message
    assert not (bean / "report.pdf").exists()


def test_build(bean, no_docker):
    state.mark_passed(bean, "case")
    answer = command(bean)
    assert answer.status == "ok", answer.errors
    assert (bean / "report.pdf").exists() and (bean / "report.tex").exists() and state.is_valid(bean, "build")
    assert answer.next_step == "check report" and answer.result["pages"] == 1
    (bean / "sections" / "7.md").write_text(texts()["7"] + "\nOne more sentence.")
    assert not state.is_valid(bean, "build"), "a changed text needs a new PDF"


def test_all_parts_in_the_right_order(bean):
    titles = re.findall(r"\\(?:sub)?section\{([^}]*)\}", build.report(bean).split(r"\begin{document}")[1])
    expected = []
    for part in SECTIONS:
        expected += [f"{part.name}. {part.title.format(company='Bean')}", *(f"{n} {t}" for n, t in part.parts.items())]
    expected += ["Appendix", *(f"{p.name}. {p.title}" for p in APPENDIX)]
    assert titles == expected
    assert len(SECTIONS) == 7 and [p.name for p in APPENDIX] == [f"A{i}" for i in range(1, 12)]


def test_first_page(bean):
    page = build.report(bean).split(r"\begin{document}")[1].split(r"\tableofcontents")[0]
    assert r"{\Large\bfseries BEAN report v1}" in page and "28 December 2026" in page
    for row in (r"Procedure version&v2.1&", r"Margin of safety (MoS)&50\%&", r"Required return r; growth g&10\%; 0\%&", r"Tax rate&25\%, fixed&",
                "Currency&USD only&", "Share price&USD 20 (31 December 2025)&", "Share count&20.000 million shares (31 December 2025)&",
                "Latest financial data&Income: 31 December 2025. Balance sheet: 31 December 2025&"):
        assert row in page


def test_decision_comes_from_the_calculation(bean):
    assert r"\begin{decisionbox}{INVEST}" in build.report(bean)


def problems(run, name, text):
    (run / "sections" / f"{name}.md").write_text(text)
    with pytest.raises(PenmanError) as error:
        build.report(run)
    return [f"{p.where}: {p.message}" for p in error.value.problems]


@pytest.mark.parametrize("name, text, message", [
    ("7", "", "sections/7.md: is missing: 'Verdict'"),
    ("7", "## 7.1\n\nText\n\n## 7.3\n\nText", "needs the sub-sections 7.1, 7.2, 7.3, 7.4 in this order; found: 7.1, 7.3"),
    ("7", "## 8.1 Something", "sections/7.md, line 1: there is no sub-section '8.1 Something' here; allowed: 7.1, 7.2, 7.3, 7.4"),
    ("2", texts()["2"].replace(BOX, ""), "sections/2.md: must open with its box"),
    ("1", "No box", "sections/1.md: must open with the decision in a box"),
    ("A1", "| a | b |\n|---|---|\n| only one |", "sections/A1.md, line 3: this row has 1 cells, the header has 2"),
    ("A1", "Text\n\nA sign: 中", "sections/A1.md, line 3: the character '中' can't be printed"),
    ("A1", "[[Great]]", "there is no label 'Great'"), ("A1", "$\\input{x}$", "isn't allowed in a formula"),
    ("A1", "$$V = 1", "the formula isn't closed"), ("A1", "<b>bold</b>", "HTML"), ("A12", "Text", "sections/A12.md: isn't a part of the report")])
def test_clear_messages(bean, name, text, message):
    [found] = problems(bean, name, text)
    assert message in found


def test_all_problems_at_once(bean):
    (bean / "sections" / "A2.md").write_text("[[Great]]")
    assert len(problems(bean, "A1", "中\n\n[[Nice]]")) == 3


@pytest.mark.parametrize("folder, number", [("2026-12-28-a", 1), ("2026-12-28-c", 3), ("2026-12-28-aa", 27)])
def test_version(folder, number):
    assert _version(folder) == number


@pytest.mark.parametrize("name, short", [
    ("Bean & Co", "Bean"), ("COSTCO WHOLESALE CORP /NEW", "Costco Wholesale"), ("Apple Inc.", "Apple"), ("KRISPY KREME, INC.", "Krispy Kreme"),
    ("Canadian National Railway Co", "Canadian National Railway"), ("SAP SE", "SAP")])
def test_short_name(name, short):
    assert _short(name) == short


@pytest.mark.docker
def test_real_pdf(bean):
    """Everything arrives in the PDF: the order of the parts, the special characters, tables, lists and formulas."""
    state.mark_passed(bean, "case")
    answer = command(bean)
    assert answer.status == "ok", answer.errors
    pages = [" ".join(p.extract_text().split()) for p in PdfReader(bean / "report.pdf").pages]
    text = " ".join(pages[1:])
    assert "Procedure version" in pages[0] and "Contents" in pages[0] and answer.result["pages"] == len(pages)
    positions = [text.index(f"{p.name}. {p.title.format(company='Bean')}") for p in SECTIONS + APPENDIX]
    assert positions == sorted(positions)
    for expected in ("12% & sales", "US$5 and $10 are", "file_name #1", "{or}", "€", "£", "Coffee & cake", "1,000", "Decision: INVEST", "A heading"):
        assert expected in text, expected


@pytest.mark.docker
def test_a_long_table_continues_on_the_next_page(bean):
    rows = "\n".join(f"| Term {i} | {'Explanation of this term. ' * 4} |" for i in range(60))
    (bean / "sections" / "A10.md").write_text(f"| Term | Meaning |\n|---|---|\n{rows}\n")
    text = build.report(bean)
    (bean / "report.tex").write_text(text)
    pages = [p.extract_text() for p in PdfReader(io.BytesIO(latex.make_pdf(bean / "report.tex"))).pages]
    first, last = (next(i for i, p in enumerate(pages) if f"Term {n} " in p) for n in (0, 59))
    assert last > first
