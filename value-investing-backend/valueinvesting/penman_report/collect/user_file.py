"""Documents the user provides, for example a report of a company that doesn't file with the SEC."""
from datetime import date
from pathlib import Path

from .. import state
from ..files import fail
from ..schemas import Document, SourceType
from .base import save


def add(run: Path, file: Path, title: str, published: date, kind: SourceType, url: str | None = None) -> Document:
    if published > state.load(run).data_date:
        raise fail("published", f"{published} is after the data date of this run")
    try:
        content = file.read_bytes()
    except OSError as error:
        raise fail("file", f"can't read '{file}': {error.strerror}") from None
    return save(run, content, file.name, title, published, kind, url, added_by="user")
