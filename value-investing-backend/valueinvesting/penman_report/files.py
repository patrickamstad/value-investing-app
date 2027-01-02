"""Read and write the JSON files of a run. Nothing is written unless it is valid."""
import fcntl
import json
import os
from contextlib import contextmanager
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from . import schemas
from .schemas import Problem, problems


class PenmanError(Exception):
    """A problem the agent can solve. Carries one or more messages."""

    def __init__(self, *found: Problem):
        self.problems = list(found)
        super().__init__("; ".join(f"{p.where}: {p.message}" for p in found))


def fail(where: str, message: str) -> PenmanError:
    return PenmanError(Problem(where=where, message=message))


# name of the entry -> file, model of one entry, model of the file
KINDS = {
    "evidence": ("evidence.json", TypeAdapter(schemas.Evidence), schemas.EvidenceFile),
    "decision": ("case.json", TypeAdapter(schemas.Decision), schemas.CaseFile),
    "review": ("review.json", TypeAdapter(schemas.ReviewFinding), schemas.ReviewFile),
}
FILES = {file: model for file, _, model in KINDS.values()} | {
    "results.json": schemas.ResultsFile, "documents.json": schemas.DocumentsFile}


@contextmanager
def locked(run: Path):
    """Only one command at a time changes a run."""
    with open(run / ".lock", "w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def write(path: Path, text: str) -> None:
    """Replace the file in one step, so that an interruption never leaves half a file."""
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def read(run: Path, file: str):
    """The file as a model. A missing file is an empty one; a broken file is an error."""
    path = run / file
    model = FILES[file]
    if not path.exists():
        return model()
    try:
        return model.model_validate_json(path.read_bytes())
    except ValidationError as error:
        raise PenmanError(
            *(Problem(where=f"{file}: {p.where}", message=f"{p.message} (was the file changed by hand?)")
              for p in problems(error))
        ) from None


def check_all(run: Path) -> None:
    """Raise if any file of the run is broken."""
    found = []
    for file in FILES:
        try:
            read(run, file)
        except PenmanError as error:
            found += error.problems
    if found:
        raise PenmanError(*found)


def _evidence_refs(value) -> set[str]:
    """All references to evidence inside an entry, at any depth."""
    if isinstance(value, dict):
        return set().union(*(_evidence_refs(v) for v in value.values()))
    if isinstance(value, list):
        return set().union(*(_evidence_refs(v) for v in value))
    if isinstance(value, str) and value.startswith("evidence:") and " " not in value:
        return {value.removeprefix("evidence:")}
    return set()


def _check_formula(run: Path, entry) -> None:
    """Formulas are checked before they are saved, also those of the alternative treatment."""
    if not getattr(entry, "formula", None):
        return
    from .calculate.book import Book  # here, because the calculations use this file as well
    from .calculate.formula_calculator import FormulaError
    book = Book(read(run, "evidence.json"))
    alternative = getattr(entry, "alternative", None)
    for where, inputs in (("formula", entry.inputs),
                          ("alternative", alternative and alternative.inputs and entry.inputs | alternative.inputs)):
        if inputs:
            try:
                book.check(entry.formula, inputs)
            except FormulaError as error:
                raise fail(f"{entry.id}: {where}", str(error)) from None


def add(run: Path, name: str, text: str, replace: bool = False) -> str:
    """Add one entry and return its id. With replace, an existing entry with the same id is exchanged."""
    file, entry_model, file_model = KINDS[name]
    try:
        entry = entry_model.validate_json(text)
    except ValidationError as error:
        raise PenmanError(*problems(error)) from None

    with locked(run):
        check_all(run)
        entries = list(read(run, file).entries)
        ids = [e.id for e in entries]
        if replace and entry.id not in ids:
            raise fail("id", f"there is no entry '{entry.id}' to replace")
        if not replace and entry.id in ids:
            raise fail("id", f"'{entry.id}' already exists; use --replace to change it")

        if name != "evidence":
            known = {e.id for e in read(run, "evidence.json").entries}
            missing = sorted(_evidence_refs(entry.model_dump(mode="json")) - known)
            if missing:
                raise PenmanError(*(
                    Problem(where=f"evidence:{m}", message="not in evidence.json; save the evidence first")
                    for m in missing
                ))
            _check_formula(run, entry)

        if replace:
            entries[ids.index(entry.id)] = entry
        else:
            entries.append(entry)
        save(run, file, file_model(entries=entries))
    return entry.id


def add_new_evidence(run: Path, entries: list) -> int:
    """Add what isn't there yet, and say how many that are. Existing entries stay as they are."""
    with locked(run):
        known = list(read(run, "evidence.json").entries)
        ids = {e.id for e in known}
        new = [e for e in entries if e.id not in ids]
        if new:
            save(run, "evidence.json", schemas.EvidenceFile(entries=known + new))
    return len(new)


def save(run: Path, file: str, content) -> None:
    text = json.dumps(content.model_dump(mode="json", exclude_none=True, by_alias=True), indent=2, ensure_ascii=False)
    write(run / file, text + "\n")
