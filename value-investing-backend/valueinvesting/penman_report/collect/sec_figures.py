"""
Turns the data inside SEC filings into evidence.

Every filing with data contains three files we use: the figures (…_htm.xml), the sums (…_cal.xml: which lines make up
which total, and with which sign) and the names of the lines (…_lab.xml). We read each filing itself and not the SEC's
collected figures, because a filing can be missing there.
"""
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from ..schemas import Fact, Location, Period, Source, SourceType, StatementLine
from .sec import Company, Filing, Sec

LINK = "{http://www.xbrl.org/2003/linkbase}"
XLINK = "{http://www.w3.org/1999/xlink}"
INSTANCE = "{http://www.xbrl.org/2003/instance}"
LABEL = "http://www.xbrl.org/2003/role/label"

ASSETS = {"Assets"}
CLAIMS = {"LiabilitiesAndStockholdersEquity", "EquityAndLiabilities"}  # total of the other side
EQUITY = {"StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", "Equity",
          "EquityAttributableToOwnersOfParent", "PartnersCapital", "MembersEquity"}
OTHER_OWNERS = {"MinorityInterest", "NoncontrollingInterests", "RedeemableNoncontrollingInterestEquityCarryingAmount"}

# The figures that the calculations look for, under one name for both accounting standards. The first match counts.
COMMON = {
    "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "Revenue", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "RevenueFromContractsWithCustomers"],
    "operating_income": ["OperatingIncomeLoss", "ProfitLossFromOperatingActivities"],
    "net_income": ["ProfitLoss", "NetIncomeLoss"],
    "operating_cash_flow": ["NetCashProvidedByUsedInOperatingActivities",
                            "CashFlowsFromUsedInOperatingActivities"],
}
_COMMON = {tag: (rank, name) for name, tags in COMMON.items() for rank, tag in enumerate(tags)}
SHARES = "EntityCommonStockSharesOutstanding"
TOLERANCE = 0.001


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
    sums, labels = load("_cal.xml"), load("_lab.xml")
    return Data(_figures(figures), _sums(sums) if sums is not None else [],
                _labels(labels) if labels is not None else {})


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


# --- from data to evidence --------------------------------------------------------------------------------------------

def evidence(sec: Sec, company: Company, filings: list[Filing]) -> tuple[list[Fact], list[str]]:
    """
    Facts from all filings with data, and the reports whose figures exist only as text.

    The same figure appears in several filings, because each one repeats the year before. We keep it once. If a company
    changed it later, both versions stay: the newer one counts, the older one is marked as first reported.
    """
    found: dict[tuple, Fact] = {}
    only_text, old = [], []
    for filing in sorted(filings, key=lambda f: f.filed, reverse=True):  # newest first
        data = read(sec, company, filing)
        if data is None:
            only_text.append(f"{filing.title(company.name)}: read the figures in the text")
            continue
        for fact in _facts(company, filing, data, sec.address(company, filing, filing.documents[-1])):
            key = (fact.concept, fact.period.start, fact.period.end)
            newer = found.get(key)
            if newer is None:
                found[key] = fact
            elif newer.value != fact.value and fact.concept in COMMON:
                old.append(fact.model_copy(update={
                    "id": f"{fact.id}_filed_{filing.filed:%Y_%m_%d}"[:80], "label": f"{fact.label} (as first reported)"}))
    facts = list(found.values()) + [f for i, f in enumerate(old) if f.id not in {o.id for o in old[:i]}]
    return sorted(facts, key=lambda f: (f.period.end, f.id)), list(reversed(only_text))


def _facts(company: Company, filing: Filing, data: Data, url: str) -> list[Fact]:
    source = Source(type=SourceType.FILING, title=filing.title(company.name), published=filing.filed, url=url)
    made: dict[tuple, Fact] = {}

    def add(figure: Figure, concept: str, line: StatementLine | None = None, label: str | None = None):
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
    The lines that add up to total assets, and those that add up to liabilities and equity.

    We start at the total and go down as long as the parts add up to it. If they don't, a part is missing in the data,
    and the sum itself is the line. So nothing is lost and nothing is counted twice.
    """
    table = next((t for t in data.sums if _tops(t, ASSETS) and _tops(t, CLAIMS)), None)
    if table is None:
        return []
    days = [end for (tag, start, end) in data.figures if start is None and tag in _tops(table, ASSETS)]
    near = [d for d in days if abs(d - day) <= timedelta(days=10)]
    if not near:
        return []
    day = max(near)

    def at(tag: str) -> Figure | None:
        return data.figures.get((tag, None, day))

    def lines(tag: str, side: str) -> list[tuple[Figure, str]]:
        figure, name = at(tag), tag.split("_", 1)[1]
        side = "equity" if name in EQUITY | OTHER_OWNERS else side
        parts = [(p, w) for p, w in table.get(tag, []) if at(p) or any(at(q) for q, _ in table.get(p, []))]
        if name in EQUITY and not any(p.split("_", 1)[1] in EQUITY | OTHER_OWNERS for p, _ in parts):
            parts = []  # shares, reserves and retained earnings don't matter; the owners' total does
        total = sum(w * at(p).value for p, w in parts if at(p))
        if parts and all(at(p) for p, _ in parts) and figure and abs(total - figure.value) <= TOLERANCE * abs(figure.value):
            return [line for p, _ in parts for line in lines(p, side)]
        if parts and figure is None:
            return [line for p, _ in parts for line in lines(p, side)]
        return [(figure, side)] if figure and figure.value else []

    return lines(_tops(table, ASSETS)[0], "asset") + lines(_tops(table, CLAIMS)[0], "liability")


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
        elif names & set(COMMON["operating_income"]) and names & {"IncomeTaxExpenseBenefit", "ProfitLossBeforeTax",
                                                                 "IncomeTaxExpenseContinuingOperations"}:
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
    return re.sub(r"[^a-z0-9_]", "", words)[:60].strip("_")


def _id(concept: str, figure: Figure) -> str:
    if figure.start is None:
        return f"{concept}_{figure.end:%Y_%m_%d}"
    months = round(((figure.end - figure.start).days + 1) / 30.44)
    return f"{concept}_{months}m_{figure.end:%Y_%m_%d}"
