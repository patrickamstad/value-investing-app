"""What all sources share: reading a document, saving it with its text, and searching it."""
import io
import logging
import re
from datetime import date
from pathlib import Path

from bs4 import BeautifulSoup, NavigableString
from bs4.element import PreformattedString
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from .. import files
from ..files import PenmanError, fail
from ..schemas import Document, DocumentsFile, Passage, PassagesFile, Problem, SourceType

logging.getLogger("pypdf").setLevel(logging.ERROR)  # it reports every unusual font, thousands of times
LONGEST_PASSAGE = 4000  # characters; longer sections are split, so that a search result stays readable
_BLOCKS = ["p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "section", "br"]
_HEADINGS = ["h1", "h2", "h3", "h4", "h5", "h6"]
# Filings rarely use real headings. These lines start a new section in practice.
_LOOKS_LIKE_HEADING = re.compile(r"(item\s+\d+[a-z]?\.|note\s+\d+|\d+(\.\d+)*[.\s]\s*[A-Z]).{0,120}", re.I)


class AlreadyThere(PenmanError):
    """The same file is in the run already."""


def read_document(content: bytes, suffix: str) -> list[Passage]:
    """The text of a PDF, web page or text file, with its places. Raises with a clear reason if there is none."""
    suffix = suffix.lower()
    if not content.strip():
        raise fail("file", "is empty")
    if suffix == ".pdf":
        passages = _pdf(content)
    elif suffix in (".htm", ".html", ".xhtml"):
        passages = _html(content)
    elif suffix in (".txt", ".md"):
        passages = _split([(None, _decode(content))])
    else:
        raise fail("file", f"files of the type '{suffix or 'unknown'}' can't be read; use PDF, HTML or text")
    if not passages:
        raise fail("file", "contains no text; if it is a scan, it needs text recognition first")
    return passages


def _pdf(content: bytes) -> list[Passage]:
    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted and not reader.decrypt(""):
            raise fail("file", "the PDF is protected with a password")
        pages = [(number, _tidy(page.extract_text() or "")) for number, page in enumerate(reader.pages, 1)]
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise fail("file", f"the PDF can't be read: {error}") from None
    return [Passage(page=number, text=text) for number, text in pages if text]


def _html(content: bytes) -> list[Passage]:
    """
    Sections start at headings, or at bold lines that look like one, such as 'Note 17'. Press releases have neither;
    there, every short bold paragraph starts a section.
    """
    passages = _html_sections(content, any_bold_line=False)
    if len({p.section for p in passages}) < 3:
        passages = _html_sections(content, any_bold_line=True)
    return passages


def _html_sections(content: bytes, any_bold_line: bool) -> list[Passage]:
    soup = BeautifulSoup(content, "html.parser")
    for tag in soup(["script", "style", "head", "ix:header"]):
        tag.decompose()
    for text in soup.find_all(string=True):
        if isinstance(text, PreformattedString):  # comments and the like, never shown to a reader
            text.extract()
        else:  # line breaks inside the source code mean nothing
            text.replace_with(NavigableString(re.sub(r"\s+", " ", str(text))))

    def start_section(tag):
        tag.insert(0, "\n\x01")

    for tag in soup.find_all(_HEADINGS):
        start_section(tag)
    for tag in soup.find_all(["b", "strong"]) + soup.find_all(style=re.compile(r"font-weight\s*:\s*(bold|[6-9]00)")):
        text = _tidy(tag.get_text(" "))
        if tag.find_parent("table") or not text:
            continue
        block = tag.find_parent(["p", "div"]) or tag
        alone = any_bold_line and len(text) < 120 and _tidy(block.get_text(" ")) == text
        if alone or _LOOKS_LIKE_HEADING.fullmatch(text):
            start_section(tag)
    for cell in soup.find_all(["td", "th"]):
        cell.append(" ")
    for tag in soup.find_all(_BLOCKS):
        end = " " if tag.find_parent(["td", "th"]) else "\n"  # a row of a table stays in one line
        tag.append(end)
        tag.insert_before(end)
    for tag in soup.find_all(["tr", "table"]):
        tag.append("\n")
        tag.insert_before("\n")

    sections, title, lines = [], None, []
    for line in soup.get_text("").split("\n"):
        if "\x01" in line:
            sections.append((title, "\n".join(lines)))
            title, lines = _tidy(line.replace("\x01", "")) or None, []
        lines.append(line.replace("\x01", ""))
    sections.append((title, "\n".join(lines)))
    return _split(sections)


def _split(sections: list[tuple[str | None, str]]) -> list[Passage]:
    passages = []
    for number, (title, text) in enumerate(sections, 1):
        part = ""
        for line in _tidy(text).split("\n"):
            if part and len(part) + len(line) > LONGEST_PASSAGE:
                passages.append((number, title, part))
                part = ""
            part = f"{part}\n{line}" if part else line
        if part:
            passages.append((number, title, part))
    return [Passage(section=(title or f"Part {number}")[:150], text=text) for number, title, text in passages]


def _tidy(text: str) -> str:
    lines = (re.sub(r"[ \t\xa0\u2009\u202f\u200b\ufeff]+", " ", line).strip() for line in text.split("\n"))
    return "\n".join(line for line in lines if line)


def _decode(content: bytes) -> str:
    for encoding in ("utf-8", "cp1252"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("latin-1")


# --- saving and searching ---

def save(run: Path, content: bytes, name: str, title: str, published: date, kind: SourceType, url: str | None,
         added_by: str, period_end: date | None = None) -> Document:
    """Put a document into the run. The same file twice is an error, so that no fact has two sources."""
    passages = read_document(content, Path(name).suffix)  # first, so that nothing unreadable is saved
    with files.locked(run):
        known = list(files.read(run, "documents.json").entries)
        for other in known:
            if (run / other.file).read_bytes() == content:
                raise AlreadyThere(Problem(where="file", message=f"is already there as '{other.id}'"))
        identifier = _free_id(title, {d.id for d in known})
        file = f"documents/{identifier}{Path(name).suffix.lower()}"
        (run / file).write_bytes(content)
        files.save(run, f"documents/{identifier}.passages.json", PassagesFile(entries=passages))
        document = Document(id=identifier, file=file, title=title, type=kind, published=published, url=url,
                            added_by=added_by, passages=len(passages), period_end=period_end)
        files.save(run, "documents.json", DocumentsFile(entries=[*known, document]))
    return document


def _free_id(title: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:60] or "document"
    base = base if base[0].isalpha() else f"d_{base}"
    number, identifier = 2, base
    while identifier in taken:
        identifier, number = f"{base}_{number}", number + 1
    return identifier


def passages_of(run: Path, document: Document) -> list[Passage]:
    return PassagesFile.model_validate_json((run / f"documents/{document.id}.passages.json").read_bytes()).entries


def search(run: Path, text: str, only: str | None = None, most: int = 20) -> list[dict]:
    """Places where the words stand next to each other, ignoring case and line breaks."""
    words = text.split()
    if not words:
        raise fail("text", "is empty")
    known = files.read(run, "documents.json").entries
    if only and only not in {d.id for d in known}:
        raise fail("document", f"there is no document '{only}'")
    pattern = re.compile(r"\s+".join(map(re.escape, words)), re.I)
    found = []
    for document in known:
        if only and document.id != only:
            continue
        for passage in passages_of(run, document):
            for match in pattern.finditer(passage.text):
                start, end = max(0, match.start() - 150), match.end() + 250
                place = {"page": passage.page} if passage.page else {"section": passage.section}
                found.append({"document": document.id, **place,
                              "text": " ".join(passage.text[start:end].split())})
                if len(found) == most:
                    return found
    return found
