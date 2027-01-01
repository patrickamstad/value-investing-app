"""Is the analysis complete, supported by evidence and connected from section to section?"""
from ..calculate.run import calculate, summary
from ..files import PenmanError
from ..schemas import CaseFile, EvidenceFile, Judgement, Problem, ResultsFile

NEEDED_SCENARIOS = {"run_rate": "the latest pace continues", "stress": "a stress case", "upside": "an upside case"}
NEEDED_DRIVERS = [{"sales"}, {"profit_margin"}, {"asset_turnover", "net_operating_assets"}]


def check(evidence: EvidenceFile, case: CaseFile, results: ResultsFile) -> dict:
    """The key results. Raises with everything that is missing or wrong."""
    now, still_open, wrong = calculate(evidence, case)
    found = [Problem(where="calculation", message=message) for message in still_open] + wrong
    if not found and now != results:
        found.append(Problem(where="results.json", message="doesn't fit the current decisions; run calculate again"))
    names = ({f"evidence:{e.id}" for e in evidence.entries} | {f"result:{r.id}" for r in now.entries}
             | {e.id for e in case.entries})
    for part in (_sections, _storyline, _evidence, _scenarios, _drivers):
        found += part(case, names)
    if found:
        raise PenmanError(*found)
    return {"key_results": summary(now)}


def _sections(case: CaseFile, names: set[str]) -> list[Problem]:
    found, links = [], {e.section: e for e in case.entries if e.kind == "section"}
    for section in range(2, 8):
        where = f"section_{section}"
        if section not in links:
            found.append(Problem(where=where, message="this section isn't finished: its entry is missing"))
            continue
        link = links[section]
        if not link.uses and not link.passes_on:
            found.append(Problem(where=where, message="isn't connected: it uses nothing and passes nothing on"))
        found += [Problem(where=where, message=f"uses '{name}', which doesn't exist") for name in link.uses
                  if name not in names]
    return found


def _storyline(case: CaseFile, names: set[str]) -> list[Problem]:
    kinds = {e.kind for e in case.entries}
    found = []
    if "storyline" not in kinds:
        found.append(Problem(where="storyline", message="the central question is missing"))
    if "verdict" not in kinds:
        found.append(Problem(where="verdict", message="the central question isn't answered: the verdict is missing"))
    return found


def _evidence(case: CaseFile, names: set[str]) -> list[Problem]:
    """Every judgement needs evidence: its own, or that of the entry it belongs to."""
    found = []
    for entry in case.entries:
        if getattr(entry, "evidence", None):
            continue
        parts = []
        for field in ("inputs", "values"):
            parts += [(name, part) for name, part in (getattr(entry, field, None) or {}).items()
                      if isinstance(part, Judgement)]
        if entry.kind == "driver":
            parts += [(name, getattr(entry, name)) for name in
                      ("historical_stability", "validity_of_history", "visibility", "control")]
        if entry.kind == "information_risk":
            parts += [(f"point {i}", point) for i, point in enumerate(entry.points, 1)]
        if entry.kind == "finding" and entry.formula is None:
            parts.append(("reason", entry))
        found += [Problem(where=f"{entry.id}: {name}", message="this judgement has no evidence")
                  for name, part in parts if not part.evidence]
    return found


def _scenarios(case: CaseFile, names: set[str]) -> list[Problem]:
    found = [e for e in case.entries if e.kind == "scenario"]
    problems = [Problem(where="scenarios", message=f"a scenario is missing: {what} (case '{kind}')")
                for kind, what in NEEDED_SCENARIOS.items() if kind not in {s.case for s in found}]
    if len(found) > 5:
        problems.append(Problem(where="scenarios", message=f"there are {len(found)} scenarios; at most five are allowed"))
    return problems


def _drivers(case: CaseFile, names: set[str]) -> list[Problem]:
    tested = {e.driver for e in case.entries if e.kind == "driver"}
    return [Problem(where="drivers", message=f"not tested: {' or '.join(sorted(needed))}") for needed in NEEDED_DRIVERS
            if not needed & tested]
