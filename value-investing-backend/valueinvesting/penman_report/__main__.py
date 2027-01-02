"""
The commands. Every command prints one answer as JSON: status, result, errors and the next step.

  python -m penman_report new GDEV --date 2026-12-28
  python -m penman_report collect --run GDEV/2026-12-28-a
  python -m penman_report status --run GDEV/2026-12-28-a
  python -m penman_report add document --run GDEV/2026-12-28-a --file report.pdf --title "Annual report 2025" \\
      --published 2026-03-31
  python -m penman_report search "deferred revenue" --run GDEV/2026-12-28-a
  python -m penman_report add decision --run GDEV/2026-12-28-a --file entry.json
  python -m penman_report check evidence --run GDEV/2026-12-28-a
  python -m penman_report calculate --run GDEV/2026-12-28-a
  python -m penman_report check case --run GDEV/2026-12-28-a
  python -m penman_report build --run GDEV/2026-12-28-a
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

from . import files, run_log, state
from .calculate import run as calculation
from .collect import base as documents
from .collect import run as collection
from .collect import user_file
from .checks import case as case_check
from .checks import evidence as evidence_check
from .files import PenmanError, fail
from .render import build as report
from .schemas import CommandAnswer, Problem, SourceType


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise fail("command", message)


def _date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{text}' is not a date such as 2026-12-28") from None


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="penman_report", description="Automated analyst report after Penman")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command", parser_class=_Parser)

    new = commands.add_parser("new", help="start a run")
    new.add_argument("ticker")
    new.add_argument("--date", type=_date, default=None, help="data date, today if empty")

    status = commands.add_parser("status", help="show what is done and what comes next")
    status.add_argument("--run", required=True)

    collect = commands.add_parser("collect", help="get reports, figures, price and peers from all sources")
    collect.add_argument("--run", required=True)
    collect.add_argument("--peers", type=lambda text: text.split(","), help="such as PLTK.US,DDI.US; suggested if empty")

    add = commands.add_parser("add", help="add one entry to a run")
    add.add_argument("what", choices=["document", *files.KINDS])
    add.add_argument("--run", required=True)
    add.add_argument("--file", help="the document, or a JSON file with the entry (standard input if empty)")
    add.add_argument("--replace", action="store_true", help="change an existing entry")
    add.add_argument("--title", help="only for a document")
    add.add_argument("--published", type=_date, help="only for a document: date of publication")
    add.add_argument("--type", choices=[t.value for t in SourceType], default="filing", help="only for a document")
    add.add_argument("--url", help="only for a document: where it comes from")

    search = commands.add_parser("search", help="find a text in the documents")
    search.add_argument("text")
    search.add_argument("--run", required=True)
    search.add_argument("--document", help="id of one document; all if empty")

    calculate = commands.add_parser("calculate", help="compute everything again from evidence and decisions")
    calculate.add_argument("--run", required=True)

    build = commands.add_parser("build", help="make the PDF from the files in sections/")
    build.add_argument("--run", required=True)

    check = commands.add_parser("check", help="check the evidence or the case")
    check.add_argument("what", choices=list(CHECKS))
    check.add_argument("--run", required=True)
    return parser


def _new(args, run):
    run_folder = state.create(args.ticker, args.date or date.today())
    return run_folder, None, {"run": state.load(run_folder).run, "folder": str(run_folder)}


def _collect(args, run):
    files.check_all(run)
    return run, None, collection.collect(run, args.peers)


def _status(args, run):
    files.check_all(run)
    current = state.load(run)
    counts = {file: len(files.read(run, file).entries) for file in files.FILES}
    passed = [check for check in state.COVERS if state.is_valid(run, check)]
    return run, None, {"run": current.run, "data_date": str(current.data_date),
                       "procedure_version": current.procedure_version, "entries": counts, "checks_passed": passed}


def _add_document(args, run):
    for name in ("file", "title", "published"):
        if not getattr(args, name):
            raise fail(name, "is needed for a document")
    args.entry = args.file
    document = user_file.add(run, Path(args.file), args.title, args.published, SourceType(args.type), args.url)
    return run, document.id, {"saved": document.id, "file": document.file, "passages": document.passages}


def _search(args, run):
    found = documents.search(run, args.text, args.document)
    return run, None, {"found": found, "documents": [d.id for d in files.read(run, "documents.json").entries]}


def _add(args, run):
    if args.what == "document":
        return _add_document(args, run)
    try:
        text = Path(args.file).read_text(encoding="utf-8") if args.file else sys.stdin.read()
    except (OSError, UnicodeDecodeError) as error:
        raise fail("file", f"can't read '{args.file}': {error}") from None
    args.entry = _id_of(text)
    entry = files.add(run, args.what, text, args.replace)
    return run, entry, {"saved": entry, "replaced": args.replace}


def _calculate(args, run):
    _require(run, "evidence")
    with files.locked(run):
        files.check_all(run)
        evidence, case = files.read(run, "evidence.json"), files.read(run, "case.json")
        results, still_open, wrong = calculation.calculate(evidence, case)
        files.save(run, "results.json", results)  # also after an error, so that no old number stays behind
    if wrong:
        raise PenmanError(*wrong)
    return run, None, {"key_results": calculation.summary(results), "still_open": still_open,
                       "look_into": calculation.questions(evidence, case),
                       "results": len(results.entries)}


def _require(run, check):
    """Refuse to go on before the check has passed for the current files."""
    if not state.is_valid(run, check):
        raise fail("order", f"run 'check {check}' first: it hasn't passed for the current files")


def _build(args, run):
    _require(run, "case")
    with files.locked(run):
        files.check_all(run)
        result = report.build(run)
        state.mark_passed(run, "build")
    return run, None, result


def _check(args, run):
    with files.locked(run):
        files.check_all(run)
        result = CHECKS[args.what](run)
        state.mark_passed(run, args.what)
    return run, None, result


def _check_evidence(run):
    return evidence_check.check(files.read(run, "evidence.json"), state.load(run).data_date,
                                files.read(run, "documents.json").entries)


def _check_case(run):
    _require(run, "evidence")
    return case_check.check(*(files.read(run, f"{name}.json") for name in ("evidence", "case", "results")))


CHECKS = {"evidence": _check_evidence, "case": _check_case}


def _id_of(text: str) -> str | None:
    """The id of an entry for the log, also if the entry is rejected."""
    try:
        found = json.loads(text)
        return str(found["id"])[:80]
    except (ValueError, KeyError, TypeError):
        return None


ACTIONS = {"new": _new, "collect": _collect, "status": _status, "add": _add, "search": _search, "calculate": _calculate, "build": _build, "check": _check}


def run_command(arguments: list[str]) -> CommandAnswer:
    """Run one command, write it to the log and return the answer."""
    run, name, entry, args = None, "command", None, None
    try:
        args = _parser().parse_args(arguments)
        name = " ".join(filter(None, [args.command, getattr(args, "what", None)]))
        if getattr(args, "run", None):
            run = state.find(args.run)
        run, entry, result = ACTIONS[args.command](args, run)
        answer = CommandAnswer(status="ok", result=result, errors=[], next_step=state.next_step(run))
    except PenmanError as error:
        entry = getattr(args, "entry", None)
        answer = CommandAnswer(status="error", result={}, errors=error.problems,
                               next_step="correct the errors and repeat the command")
    except OSError as error:
        answer = CommandAnswer(status="error", result={}, errors=[Problem(where="file", message=str(error))],
                               next_step="correct the errors and repeat the command")
    if run:
        dumped = answer.model_dump(mode="json")
        run_log.write(run, name, entry, answer.status, dumped["result"], dumped["errors"])
    return answer


def main(arguments: list[str] | None = None) -> int:
    answer = run_command(sys.argv[1:] if arguments is None else arguments)
    print(run_log.hide_secrets(json.dumps(answer.model_dump(mode="json"), indent=2, ensure_ascii=False)))
    return 0 if answer.status == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
