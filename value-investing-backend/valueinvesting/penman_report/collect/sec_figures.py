"""
Turns the data inside SEC filings into evidence.

Every filing with data contains three things we use: the figures (…_htm.xml), the sums (…_cal.xml: which lines make up
which total, and with which sign) and the names of the lines (…_lab.xml). Many newer filings have the sums and names
inside the file ….xsd instead. We read each filing itself and not the SEC's
collected figures, because a filing can be missing there.
"""
import hashlib
import re
from html import unescape
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from itertools import combinations

from ..schemas import Fact, Location, Period, Source, SourceType, StatementLine
from .sec import Company, Filing, Sec

LINK = "{http://www.xbrl.org/2003/linkbase}"
XLINK = "{http://www.w3.org/1999/xlink}"
INSTANCE = "{http://www.xbrl.org/2003/instance}"
LABEL = "http://www.xbrl.org/2003/role/label"

ASSETS = {"Assets"}
CLAIMS = {"LiabilitiesAndStockholdersEquity", "EquityAndLiabilities"}  # total of the other side
EQUITY = {"StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", "Equity",
          "EquityAttributableToOwnersOfParent", "PartnersCapital",
          "PartnersCapitalIncludingPortionAttributableToNoncontrollingInterest", "MembersEquity"}
OTHER_OWNERS = {"MinorityInterest", "NoncontrollingInterests"}
# Equity with a right to be paid out. It stands between liabilities and equity, and can exist next to the usual minority
REDEEMABLE = {"RedeemableNoncontrollingInterestEquityCarryingAmount",
              "TemporaryEquityCarryingAmountIncludingPortionAttributableToNoncontrollingInterests"}

# The figures that the calculations look for, under one name for both accounting standards. The first match counts.
COMMON = {
    "revenue": ["Revenues", "Revenue", "RevenuesNetOfInterestExpense",  # totals first, then revenue from contracts only
                "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "RevenueFromContractsWithCustomers"],
    "operating_income": ["OperatingIncomeLoss", "ProfitLossFromOperatingActivities"],
    "net_income": ["ProfitLoss", "NetIncomeLoss"],
    "operating_cash_flow": ["NetCashProvidedByUsedInOperatingActivities",
                            "CashFlowsFromUsedInOperatingActivities"],
}
_COMMON = {tag: (rank, name) for name, tags in COMMON.items() for rank, tag in enumerate(tags)}
TAX = {"IncomeTaxExpenseBenefit", "ProfitLossBeforeTax", "IncomeTaxExpenseContinuingOperations"}
SHARES = "EntityCommonStockSharesOutstanding"
TOLERANCE = 0.001
EXACT = 0.000001
MOST_MEMBERS = 15


@dataclass(frozen=True)
class Figure:
    tag: str  # prefix_Name, as in the file with the sums
    value: float
    unit: str
    start: date | None
    end: date

    @property
    def name(self) -> str:
        return self.tag.split("_", 1)[1]


@dataclass
class Data:
    """The data of one filing."""
    figures: dict[tuple[str, date | None, date], Figure]
    sums: list[dict[str, list[tuple[str, float]]]]  # one per statement or table: total -> parts with their sign
    labels: dict[str, str]
    # Lines of the balance sheet that are only given in pieces, such as by business area: (name, day) -> group -> member -> amount
    pieces: dict[tuple[str, date], dict[str, dict[str, float]]] = field(default_factory=dict)


def read(sec: Sec, company: Company, filing: Filing) -> Data | None:
    """Nothing if the filing has no data."""
    if not filing.has_data:
        return None
    names = sec.file_names(company, filing)

    def load(ending: str) -> ET.Element | None:
        name = next((n for n in names if n.endswith(ending)), None)
        return ET.fromstring(sec.get(company, filing, name)) if name else None

    figures = load("_htm.xml")
    if figures is None:
        return None
    sums, labels = (load(ending) if any(n.endswith(ending) for n in names) else load(".xsd")
                    for ending in ("_cal.xml", "_lab.xml"))
    return Data(_figures(figures), pieces=_pieces(figures), sums=_sums(sums) if sums is not None else [],
                labels=_labels(labels) if labels is not None else {})


def _figures(root: ET.Element) -> dict:
    """Figures for the whole company. Figures with a dimension (a segment, one shareholder) are left out."""
    contexts, units = {}, {}
    for context in root.iter(f"{INSTANCE}context"):
        if context.find(".//{*}explicitMember") is not None or context.find(".//{*}typedMember") is not None:
            continue
        period = context.find(f"{INSTANCE}period")
        end = period.findtext(f"{INSTANCE}endDate") or period.findtext(f"{INSTANCE}instant")
        if end:
            start = period.findtext(f"{INSTANCE}startDate")
            contexts[context.get("id")] = (date.fromisoformat(start[:10]) if start else None, date.fromisoformat(end[:10]))
    for unit in root.iter(f"{INSTANCE}unit"):
        measures = [m.text.split(":")[-1] for m in unit.iter(f"{INSTANCE}measure")]
        if len(measures) == 1:
            units[unit.get("id")] = measures[0]

    prefixes = _prefixes(root)
    found: dict = {}
    for element in root:
        context, unit = contexts.get(element.get("contextRef")), units.get(element.get("unitRef"))
        if not context or not unit or not (element.text or "").strip():
            continue
        namespace, name = element.tag[1:].split("}")
        try:
            figure = Figure(f"{prefixes(namespace)}_{name}", float(element.text), unit, *context)
        except ValueError:
            continue
        found.setdefault((figure.tag, *context), figure)
    return found


def _pieces(root: ET.Element) -> dict:
    """Amounts on one day that belong to exactly one member of one group, such as the area 'insurance'."""
    contexts: dict[str, tuple[str, str, date]] = {}
    for context in root.iter(f"{INSTANCE}context"):
        members = context.findall(".//{*}explicitMember")
        day = context.findtext(f"{INSTANCE}period/{INSTANCE}instant")
        if len(members) == 1 and context.find(".//{*}typedMember") is None and day:
            contexts[context.get("id")] = (members[0].get("dimension"), members[0].text or "", date.fromisoformat(day[:10]))
    prefixes, found = _prefixes(root), {}
    for element in root:
        if element.get("contextRef") not in contexts:
            continue
        group, member, day = contexts[element.get("contextRef")]
        namespace, name = element.tag[1:].split("}")
        try:
            value = float(element.text or "")
        except ValueError:
            continue
        found.setdefault((f"{prefixes(namespace)}_{name}", day), {}).setdefault(group, {}).setdefault(member, value)
    return found


def _add_up_pieces(data: Data, day: date) -> None:
    """
    Berkshire Hathaway shows its assets by business area, Deere its loans by kind, without a total for the line. We add
    the pieces up, but only if the balance sheet then adds up exactly. Some members are part of another one (the railroad
    belongs to "railroad and energy"), so we look for the two or three members that fit all missing lines together.
    """
    for table in data.sums:
        for parent, parts in table.items():
            total = data.figures.get((parent, None, day))
            missing = [(p, w) for p, w in parts if (p, None, day) not in data.figures and (p, day) in data.pieces]
            if not total or not missing:
                continue
            rest = total.value - sum(w * data.figures[(p, None, day)].value for p, w in parts if (p, None, day) in data.figures)
            sums = _fitting_pieces({p: (w, data.pieces[(p, day)]) for p, w in missing}, rest, EXACT * abs(total.value))
            data.figures.update({(p, None, day): Figure(p, value, total.unit, None, day) for p, value in sums.items()})


def _fitting_pieces(missing: dict[str, tuple[float, dict]], rest: float, tolerance: float) -> dict[str, float]:
    for group in sorted({g for _, groups in missing.values() for g in groups}):
        often = Counter(member for _, groups in missing.values() for member in groups.get(group, {}))
        members = [m for m, _ in sorted(often.items(), key=lambda item: (-item[1], item[0]))][:MOST_MEMBERS]
        for size in (1, 2, 3):
            for chosen in combinations(members, size):
                sums = {p: sum(groups.get(group, {}).get(m, 0.0) for m in chosen) for p, (_, groups) in missing.items()}
                if all(sums.values()) and abs(sum(w * sums[p] for p, (w, _) in missing.items()) - rest) <= tolerance:
                    return sums
    return {}


def _prefixes(root: ET.Element):
    """The short name of a namespace: '.../us-gaap/2026' -> us-gaap, 'http://nexters.com/20260630' -> own."""
    def prefix(namespace: str) -> str:
        for known in ("us-gaap", "ifrs-full", "dei", "srt"):
            if re.search(rf"[/:]{known}(/|$)", namespace):
                return known
        return "own"
    return prefix


def _tag(address: str) -> str:
    """'gdev-20260630.xsd#gdev_LoanReceivable' -> own_LoanReceivable"""
    prefix, _, name = address.split("#")[-1].partition("_")
    return f"{prefix if prefix in ('us-gaap', 'ifrs-full', 'dei', 'srt') else 'own'}_{name}"


def _sums(root: ET.Element) -> list[dict]:
    tables = []
    for link in root.iter(f"{LINK}calculationLink"):
        where = {loc.get(f"{XLINK}label"): _tag(loc.get(f"{XLINK}href")) for loc in link.iter(f"{LINK}loc")}
        parts = defaultdict(list)
        for arc in link.iter(f"{LINK}calculationArc"):
            parts[where[arc.get(f"{XLINK}from")]].append((where[arc.get(f"{XLINK}to")], float(arc.get("weight"))))
        if parts:
            tables.append(dict(parts))
    return tables


def _labels(root: ET.Element) -> dict[str, str]:
    where, texts, found = {}, {}, {}
    for loc in root.iter(f"{LINK}loc"):
        where[loc.get(f"{XLINK}label")] = _tag(loc.get(f"{XLINK}href"))
    for label in root.iter(f"{LINK}label"):
        if label.get(f"{XLINK}role") == LABEL and label.text:
            texts[label.get(f"{XLINK}label")] = " ".join(label.text.split())
    for arc in root.iter(f"{LINK}labelArc"):
        if (source := where.get(arc.get(f"{XLINK}from"))) and (text := texts.get(arc.get(f"{XLINK}to"))):
            found[source] = text
    return found


def titles_of_shares(sec: Sec, company: Company, filing: Filing) -> list[str]:
    """What is traded in the US, from the cover of the report: 'American Depositary Shares, each representing two …'."""
    name = next((n for n in sec.file_names(company, filing) if n.endswith("_htm.xml")), None)
    if not name or not filing.has_data:
        return []
    found = re.findall(rb"<dei:Security12bTitle[^>]*>([^<]*)<", sec.get(company, filing, name))
    return [" ".join(unescape(unescape(t.decode("utf-8", "ignore"))).split()) for t in found]


def all_shares(sec: Sec, company: Company, filing: Filing) -> float | None:
    """Ordinary shares of all classes on the cover. Some companies also give their total as if it were a class."""
    data = read(sec, company, filing)
    if data is None:
        return None
    total = [f.value for f in data.figures.values() if f.name == SHARES]
    if total:
        return max(total)
    for (tag, _), groups in sorted(data.pieces.items(), key=lambda item: item[0][1], reverse=True):
        if tag.endswith(f"_{SHARES}"):
            classes = list(next(iter(groups.values())).values())
            return max(classes) if abs(2 * max(classes) - sum(classes)) < 1 else sum(classes)
    return None


# --- from data to evidence --------------------------------------------------------------------------------------------

def evidence(sec: Sec, company: Company, filings: list[Filing]) -> tuple[list[Fact], list[str]]:
    """
    Facts from all filings with data, and the reports whose figures exist only as text.

    The same figure appears in several filings, because each one repeats the year before. We keep it once. If a company
    changed it later, both versions stay: the newer one counts, the older one is marked as first reported.
    """
    found: dict[tuple, Fact] = {}
    only_text, old, without, balanced = [], [], {}, set()
    for filing in sorted(filings, key=lambda f: f.filed, reverse=True):  # newest first
        data = read(sec, company, filing)
        if data is None:
            only_text.append(f"{filing.title(company.name)}: read the figures in the text")
            continue
        without[filing.period_end] = filing.title(company.name)
        for fact in _facts(company, filing, data, sec.address(company, filing, filing.documents[-1])):
            if fact.line and fact.line.side:
                balanced.add(filing.period_end)
            key = (fact.concept, fact.period.start, fact.period.end)
            newer = found.get(key)
            if newer is None:
                found[key] = fact
            elif newer.value != fact.value and fact.concept in COMMON:
                old.append(fact.model_copy(update={
                    "id": f"{fact.id}_filed_{filing.filed:%Y_%m_%d}"[:80], "label": f"{fact.label} (as first reported)"}))
    facts = list(found.values()) + [f for i, f in enumerate(old) if f.id not in {o.id for o in old[:i]}]
    only_text += [f"{title}: no balance sheet in the data, read it in the text" for end, title in without.items()
                  if end not in balanced]
    return sorted(facts, key=lambda f: (f.period.end, f.id)), list(reversed(only_text))


def _facts(company: Company, filing: Filing, data: Data, url: str) -> list[Fact]:
    source = Source(type=SourceType.FILING, title=filing.title(company.name), published=filing.filed, url=url)
    made: dict[tuple, Fact] = {}
    tags: dict[str, str] = {}

    def add(figure: Figure, concept: str, line: StatementLine | None = None, label: str | None = None):
        if concept in tags and tags[concept] != figure.tag and concept not in COMMON:
            concept = f"{concept[:55]}_own"  # the company uses the name of a standard line for another one
        tags.setdefault(concept, figure.tag)
        value, unit = _readable(figure)
        if unit and (concept, figure.start, figure.end) not in made:
            made[(concept, figure.start, figure.end)] = Fact(
                kind="fact", id=_id(concept, figure), label=(label or data.labels.get(figure.tag) or figure.name)[:200],
                value=value, unit=unit, concept=concept, line=line, source=source,
                location=Location(field=figure.tag.replace("_", ":", 1)),
                period=Period(start=figure.start, end=figure.end), reliability="high")

    for figure, side in balance_sheet(data, filing.period_end):
        add(figure, _concept(figure.name), StatementLine(statement="balance_sheet", side=side))
    for tag, statement in _flow_lines(data).items():
        for figure in data.figures.values():
            if figure.tag == tag and figure.start and _usual_period(figure) and figure.name not in _COMMON:
                add(figure, _concept(figure.name), StatementLine(statement=statement))
    for figure in sorted(data.figures.values(), key=lambda f: _COMMON.get(f.name, (9, ""))[0]):
        if figure.name in _COMMON and figure.start and _usual_period(figure):
            add(figure, _COMMON[figure.name][1])
        if figure.name == SHARES:
            add(figure, "share_count")
    return list(made.values())


def balance_sheet(data: Data, day: date) -> list[tuple[Figure, str]]:
    """
    The lines that add up to total assets, and those that add up to liabilities and equity. Some companies have both in
    one table, others in two, and groups with two legal entities have several. The table that adds up counts.
    """
    days = [end for (tag, start, end) in data.figures if start is None and tag.split("_", 1)[1] in ASSETS]
    near = [d for d in days if abs(d - day) <= timedelta(days=10)]
    if not near:
        return []
    day = max(near)
    _add_up_pieces(data, day)
    return _side(data, day, ASSETS, "asset") + _side(data, day, CLAIMS, "liability")


def _side(data: Data, day: date, totals: set[str], side: str) -> list[tuple[Figure, str]]:
    assets = next(f for (tag, start, end), f in data.figures.items()
                  if start is None and end == day and tag.split("_", 1)[1] in ASSETS)
    complete, incomplete = [], []
    for table in data.sums:
        for top in _tops(table, totals):
            total = data.figures.get((top, None, day), assets)  # both sides have the same total
            lines = [line for part, sign in table[top] for line in _lines(data, table, day, part, side, sign)]
            if not _adds_up(lines, total) and side == "liability":
                lines = _with_total_equity(data, table, day, total) or lines
            (complete if _adds_up(lines, total) else incomplete).append(lines)
        if side == "liability" and not _tops(table, totals):  # British layout: assets less liabilities = equity
            if lines := _with_total_equity(data, table, day, assets):
                complete.append(lines)
    # If a line is missing in the data, we keep the others. The check then says by how much they don't add up.
    return max(complete or incomplete, key=len, default=[])


def _adds_up(lines: list[tuple[Figure, str]], total: Figure) -> bool:
    return bool(lines) and _equal(sum(f.value for f, _ in lines), total.value)


def _with_total_equity(data: Data, table: dict, day: date, total: Figure) -> list[tuple[Figure, str]]:
    """If the sums don't lead to the equity of this company, take its total, as long as everything adds up."""
    tags = {tag for parent, parts in table.items() for tag in (parent, *(p for p, _ in parts))}
    for liabilities in sorted(t for t in tags if t.split("_", 1)[1] == "Liabilities"):
        lines = _lines(data, table, day, liabilities, "liability")
        for (tag, start, end), equity in data.figures.items():
            if start is None and end == day and tag.split("_", 1)[1] in EQUITY \
                    and _adds_up([*lines, (equity, "equity")], total):
                parts = _lines(data, table, day, tag, "equity")
                return [*lines, *(parts if _adds_up(parts, equity) else [(equity, "equity")])]
    return []


def _lines(data: Data, table: dict, day: date, top: str, side: str, sign: float = 1) -> list[tuple[Figure, str]]:
    """
    We start at the total and go down as long as the parts add up to it. If they don't, a part is missing in the data,
    and the sum itself is the line. So nothing is lost and nothing is counted twice.
    """
    def at(tag: str) -> Figure | None:
        return data.figures.get((tag, None, day))

    def lines(tag: str, side: str, sign: float = 1) -> list[tuple[Figure, str]]:
        figure, name = at(tag), tag.split("_", 1)[1]
        side = "equity" if name in EQUITY | OTHER_OWNERS | REDEEMABLE else side
        parts = [(p, w) for p, w in table.get(tag, []) if at(p) or any(at(q) for q, _ in table.get(p, []))]
        if name in EQUITY and not any(p.split("_", 1)[1] in EQUITY | OTHER_OWNERS for p, _ in parts):
            parts = []  # shares, reserves and retained earnings don't matter; the owners' total does
        complete = parts and all(at(p) for p, _ in parts) and figure \
            and _equal(sum(w * at(p).value for p, w in parts), figure.value)
        if complete or (parts and figure is None):
            return [line for p, w in parts for line in lines(p, side, sign * w)]
        # a deduction, such as accumulated depreciation, becomes negative, so that the lines add up
        return [(replace(figure, value=sign * figure.value), side)] if figure and figure.value else []

    return lines(top, side, sign)


def _equal(a: float, b: float) -> bool:
    return abs(a - b) <= TOLERANCE * abs(b)


def _tops(table: dict, names: set[str]) -> list[str]:
    return [tag for tag in table if tag.split("_", 1)[1] in names]


def _flow_lines(data: Data) -> dict[str, str]:
    """Lines of the income statement and the cash flow statement."""
    found = {}
    for table in data.sums:
        tags = {t for total, parts in table.items() for t in (total, *(p for p, _ in parts))}
        names = {t.split("_", 1)[1] for t in tags}
        if names & set(COMMON["operating_cash_flow"]) and len(names) > 5:
            found |= {t: "cash_flow" for t in tags}
        elif names & TAX and names & {n for c in ("revenue", "operating_income", "net_income") for n in COMMON[c]}:
            found |= {t: "income_statement" for t in tags if t not in found}
    return found


def _usual_period(figure: Figure) -> bool:
    return any(abs((figure.end - figure.start).days + 1 - days) <= 10 for days in (91, 182, 274, 365))


def _readable(figure: Figure) -> tuple[float, str | None]:
    """Amounts in thousands if nothing is lost, as in the filing."""
    if figure.unit == "shares":
        return figure.value, "shares"
    if not re.fullmatch(r"[A-Z]{3}", figure.unit):
        return figure.value, None
    if figure.value % 1000 == 0:
        return figure.value / 1000, f"{figure.unit} thousands"
    return figure.value, figure.unit


def _concept(name: str) -> str:
    """NoncurrentInvestments -> noncurrent_investments; the same name as in the calculations where there is one."""
    if name in OTHER_OWNERS:
        return "noncontrolling_interest"
    if name in _COMMON:
        return _COMMON[name][1]
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name).lower()
    words = re.sub(r"[^a-z0-9_]", "", words)
    if len(words) > 60:  # two long names can begin in the same way
        words = f"{words[:53].strip('_')}_{hashlib.sha256(words.encode()).hexdigest()[:6]}"
    return words.strip("_")


def _id(concept: str, figure: Figure) -> str:
    if figure.start is None:
        return f"{concept}_{figure.end:%Y_%m_%d}"
    months = round(((figure.end - figure.start).days + 1) / 30.44)
    return f"{concept}_{months}m_{figure.end:%Y_%m_%d}"
