"""Create runs and keep track of what is done. One folder per run, so runs never touch each other."""
import hashlib
import json
import os
import re
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from . import PROCEDURE_VERSION, files
from .files import PenmanError, fail
from .schemas import Strict, problems

Check = Literal["evidence", "case", "build", "report"]

# Each check covers these files. If one of them changes, the check is no longer valid.
COVERS: dict[str, list[str]] = {
    "evidence": ["evidence.json"],
    "case": ["evidence.json", "case.json", "results.json"],
    "build": ["evidence.json", "case.json", "results.json", "sections"],
    "report": ["evidence.json", "case.json", "results.json", "sections", "report.pdf", "review.json"],
}
TICKER = re.compile(r"[A-Z0-9][A-Z0-9.\-]{0,14}")


class State(Strict):
    ticker: str
    run: str
    data_date: date
    procedure_version: str
    passed: dict[Check, str] = {}


def runs_folder() -> Path:
    return Path(os.environ.get("PENMAN_RUNS_DIR") or Path(__file__).parent / "runs")


def create(ticker: str, data_date: date) -> Path:
    ticker = ticker.upper()
    if not TICKER.fullmatch(ticker):
        raise fail("ticker", f"'{ticker}' is not a ticker; letters, digits, dot and dash are allowed")
    if data_date > date.today():
        raise fail("date", "the data date can't be in the future")
    parent = runs_folder() / ticker
    parent.mkdir(parents=True, exist_ok=True)
    number = 0
    while True:
        run = parent / f"{data_date}-{_letters(number)}"
        try:
            run.mkdir()  # fails if it exists, also when two runs start at the same moment
            break
        except FileExistsError:
            number += 1
    (run / "documents").mkdir()
    (run / "sections").mkdir()
    save(run, State(ticker=ticker, run=f"{ticker}/{run.name}", data_date=data_date,
                    procedure_version=PROCEDURE_VERSION))
    for file in ("evidence.json", "case.json"):
        files.write(run / file, '{\n  "entries": []\n}\n')
    return run


def _letters(number: int) -> str:
    """0 -> a, 25 -> z, 26 -> aa"""
    text = ""
    number += 1
    while number:
        number, rest = divmod(number - 1, 26)
        text = chr(97 + rest) + text
    return text


def find(name: str) -> Path:
    """The folder of a run such as 'GDEV/2026-12-28-a'."""
    parts = name.split("/")
    run = runs_folder() / name
    if len(parts) != 2 or ".." in parts or not (run / "state.json").is_file():
        raise fail("run", f"there is no run '{name}'; expected a name such as GDEV/2026-12-28-a")
    return run


def load(run: Path) -> State:
    try:
        return State.model_validate_json((run / "state.json").read_bytes())
    except ValidationError as error:
        raise PenmanError(*problems(error)) from None


def save(run: Path, state: State) -> None:
    files.write(run / "state.json", json.dumps(state.model_dump(mode="json"), indent=2) + "\n")


def fingerprint(run: Path, check: str) -> str:
    """Changes as soon as any covered file changes."""
    digest = hashlib.sha256()
    for name in COVERS[check]:
        path = run / name
        for file in sorted(path.rglob("*")) if path.is_dir() else [path]:
            digest.update(str(file.relative_to(run)).encode())
            digest.update(hashlib.sha256(file.read_bytes()).digest() if file.is_file() else b"missing")
    return digest.hexdigest()


def mark_passed(run: Path, check: Check) -> None:
    state = load(run)
    state.passed[check] = fingerprint(run, check)
    save(run, state)


def is_valid(run: Path, check: Check) -> bool:
    return load(run).passed.get(check) == fingerprint(run, check)


def next_step(run: Path) -> str:
    if not files.read(run, "evidence.json").entries:
        return "collect the evidence (collect, add evidence)"
    if not is_valid(run, "evidence"):
        return "check evidence"
    if not is_valid(run, "case"):
        done = {e.section for e in files.read(run, "case.json").entries if e.kind == "section"}
        for section in range(2, 8):
            if section not in done:
                return f"Section {section}: add decision, calculate, then add the entry 'section_{section}'"
        return "check case"
    if not is_valid(run, "build"):
        return "write the sections, then build"
    if not is_valid(run, "report"):
        return "check report"
    return "finished"
