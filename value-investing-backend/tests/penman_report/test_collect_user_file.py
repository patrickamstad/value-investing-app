"""T21: documents the user provides. The PDF is a real one of 30 pages: GDEV report v3."""
import io
from pathlib import Path

import pytest
from pypdf import PdfWriter

from penman_report.__main__ import run_command

PDF = Path(__file__).parent / "fixtures" / "gdev_v3" / "GDEV report v3.pdf"
# As filings write it: no real headings, bold lines instead, tables, line breaks in the source code.
HTML = """<html><head><title>x</title><style>p {color: red}</style></head><body>
<p>GDEV Inc.</p>
<div style="font-weight:bold">Note 17 Commitments
and contingencies</div>
<p>A partner claims a <b>substantial
amount</b> in&nbsp;damages.</p>
<table><tr><td>Deferred revenue</td><td>171,939</td></tr><tr><td>Tax liability</td><td>4,227</td></tr></table>
<h2>Subsequent events</h2><p>All warrants expired in August.</p></body></html>"""


@pytest.fixture
def add_document(run):
    def _add(file, *options, title="Annual report 2025", published="2026-03-31"):
        return run_command(["add", "document", "--run", f"BEAN/{run.name}", "--file", str(file), "--title", title,
                            "--published", published, *options])
    return _add


@pytest.fixture
def search(run):
    def _search(text, *options):
        answer = run_command(["search", text, "--run", f"BEAN/{run.name}", *options])
        assert answer.status == "ok", answer.errors
        return answer.result["found"]
    return _search


@pytest.fixture
def page(tmp_path):
    file = tmp_path / "note.htm"
    file.write_text(HTML, encoding="utf-8")
    return file


def message(answer):
    assert answer.status == "error"
    return answer.errors[0].message


def test_pdf(run, add_document, search):
    answer = add_document(PDF)
    assert answer.result == {"saved": "annual_report_2025", "file": "documents/annual_report_2025.pdf", "passages": 30}
    assert (run / "documents" / "annual_report_2025.pdf").read_bytes() == PDF.read_bytes()
    found = search("The dispute matters most")
    assert [f["page"] for f in found] == [11, 22]
    assert found[0]["document"] == "annual_report_2025" and "neither the amount nor the probability" in found[0]["text"]


def test_html(add_document, search, page):
    assert add_document(page).status == "ok"
    [claim] = search("substantial amount in damages")
    assert claim["section"] == "Note 17 Commitments and contingencies"
    [revenue] = search("deferred revenue 171,939")  # a line of the table stays together
    assert "Tax liability 4,227" in revenue["text"]
    assert search("warrants expired")[0]["section"] == "Subsequent events"
    assert search("color: red") == []


def test_every_passage_has_a_place(run, add_document, page):
    from penman_report import files
    from penman_report.collect.base import passages_of
    add_document(PDF, title="PDF")
    add_document(page, title="Page")
    for document in files.read(run, "documents.json").entries:
        assert all(p.page or p.section for p in passages_of(run, document))


def test_search_in_one_document(add_document, search, page):
    add_document(PDF, title="PDF")
    add_document(page, title="Page")
    assert {f["document"] for f in search("deferred revenue")} == {"pdf", "page"}
    assert {f["document"] for f in search("DEFERRED  revenue", "--document", "page")} == {"page"}
    assert search("no such text anywhere") == []


@pytest.mark.parametrize("name, content, expected", [
    ("broken.pdf", b"%PDF-1.7 this is not a PDF", "can't be read"),
    ("empty.pdf", None, "contains no text; if it is a scan, it needs text recognition"),
    ("empty.html", b"<html><body></body></html>", "contains no text"),
    ("nothing.html", b"", "is empty"),
    ("report.docx", b"PK", "files of the type '.docx' can't be read"),
])
def test_unreadable_files(run, tmp_path, add_document, name, content, expected):
    if content is None:  # a page without text, like a scan
        buffer, writer = io.BytesIO(), PdfWriter()
        writer.add_blank_page(200, 200)
        writer.write(buffer)
        content = buffer.getvalue()
    (tmp_path / name).write_bytes(content)
    assert expected in message(add_document(tmp_path / name))
    assert list((run / "documents").iterdir()) == [], "nothing unreadable is saved"


def test_protected_pdf(tmp_path, add_document):
    writer = PdfWriter()
    writer.add_blank_page(200, 200)
    writer.encrypt("secret", algorithm="RC4-128")
    writer.write(tmp_path / "protected.pdf")
    assert "password" in message(add_document(tmp_path / "protected.pdf"))


def test_other_mistakes(run, tmp_path, add_document, page):
    assert "can't read" in message(add_document(tmp_path / "missing.pdf"))
    assert "after the data date" in message(add_document(page, published="2026-12-29"))
    assert add_document(page).status == "ok"
    assert "already there as 'annual_report_2025'" in message(add_document(page, title="Again"))
    answer = run_command(["add", "document", "--run", f"BEAN/{run.name}", "--file", str(page)])
    assert answer.errors[0].where == "title"


def test_same_title_twice(add_document, page):
    add_document(page)
    assert add_document(PDF).result["saved"] == "annual_report_2025_2"


def test_old_encoding(tmp_path, add_document, search):
    (tmp_path / "old.txt").write_bytes("Zażółć".encode("utf-8") + b"")
    (tmp_path / "older.txt").write_bytes("Umsatz für 2025: 5 Mio. \u20ac".encode("cp1252"))
    add_document(tmp_path / "old.txt", title="Polish")
    add_document(tmp_path / "older.txt", title="German")
    assert search("Zażółć")[0]["document"] == "polish"
    assert search("für 2025: 5 Mio. €")[0]["document"] == "german"
