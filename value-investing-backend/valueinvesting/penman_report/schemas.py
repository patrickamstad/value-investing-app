"""
The formats of everything that agent and code exchange.

Three files carry one report:
  evidence.json  what was reported   (Evidence)
  case.json      what was decided    (Decision)
  results.json   what was computed   (Result)

Rules for all models: unknown fields and wrong types are rejected. Entries are always validated from JSON text
(model_validate_json), so dates are written as "2026-12-28" and numbers are never written as text.
"""
import re
from datetime import date
from enum import StrEnum
from typing import Annotated, Any, Literal, Self

from pydantic import (
    AfterValidator, BaseModel, ConfigDict, Discriminator, Field, StringConstraints, Tag, ValidationError, model_validator,
)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


# --- Shared building blocks -------------------------------------------------------------------------------------------

UNIT_HELP = (
    "use a currency ('USD', 'USD thousands', 'USD millions', 'USD billions', 'USD per share'), "
    "an exchange rate ('CNY per USD'), "
    "'shares', 'shares thousands', 'shares millions', 'percent', 'ratio', 'count', 'days', 'months' or 'years'"
)
_UNIT = re.compile(
    r"[A-Z]{3}( (thousands|millions|billions|per share|per [A-Z]{3}))?|shares( (thousands|millions))?"
    r"|percent|ratio|count|days|months|years"
)


def _known_unit(value: str) -> str:
    if not _UNIT.fullmatch(value):
        raise ValueError(f"unknown unit '{value}': {UNIT_HELP}")
    return value


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10)]
Id = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,79}$")]
Unit = Annotated[str, AfterValidator(_known_unit)]
EvidenceRef = Annotated[str, StringConstraints(pattern=r"^evidence:[a-z][a-z0-9_]*$")]
ResultRef = Annotated[str, StringConstraints(pattern=r"^result:[a-z][a-z0-9_.]*$")]
Ref = Annotated[str, StringConstraints(pattern=r"^(evidence|result|parameter):[a-z][a-z0-9_.]*$")]
InputName = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]


# --- Evidence: what was reported --------------------------------------------------------------------------------------

class SourceType(StrEnum):
    """In order of priority: if sources disagree, the first one counts."""
    FILING = "filing"
    COMPANY = "company"
    DATA_PROVIDER = "data_provider"
    NEWS = "news"
    ANALYST = "analyst"
    SHORT_SELLER = "short_seller"


OPINION = {SourceType.ANALYST, SourceType.SHORT_SELLER}


class Source(Strict):
    type: SourceType
    title: Text
    published: date
    url: Text | None = None
    document: Text | None = Field(None, description="Path inside the folder documents/")

    @model_validator(mode="after")
    def _can_be_found(self) -> Self:
        if not (self.url or self.document):
            raise ValueError("give a url or a document, so that the source can be found again")
        return self


class Location(Strict):
    """Where in the source. At least one of the fields."""
    page: int | None = Field(None, ge=1)
    section: Text | None = None
    note: Text | None = None
    field: Text | None = Field(None, description="Name of the field at a data provider or in structured SEC data")

    @model_validator(mode="after")
    def _not_empty(self) -> Self:
        if not (self.page or self.section or self.note or self.field):
            raise ValueError("give at least one of page, section, note or field")
        return self


class Period(Strict):
    """A date (balance sheet, price) has only an end. A period (income, cash flow) has a start and an end."""
    start: date | None = None
    end: date

    @model_validator(mode="after")
    def _right_order(self) -> Self:
        if self.start and self.start >= self.end:
            raise ValueError("start must be before end")
        return self


class StatementLine(Strict):
    """Position of a figure in a financial statement."""
    statement: Literal["balance_sheet", "income_statement", "cash_flow"]
    side: Literal["asset", "liability", "equity"] | None = None
    role: Literal["line", "total"] = "line"

    @model_validator(mode="after")
    def _side_only_in_balance_sheet(self) -> Self:
        if (self.statement == "balance_sheet") != (self.side is not None):
            raise ValueError("side is required for the balance sheet and not allowed elsewhere")
        return self


class _EvidenceBase(Strict):
    id: Id
    label: Text
    source: Source
    location: Location
    period: Period
    reliability: Literal["high", "medium", "low"]
    quote: Annotated[str, StringConstraints(max_length=300)] | None = None
    answers: Text | None = Field(None, description="The question this answers, if it was added during the analysis")


class Fact(_EvidenceBase):
    """A reported figure, or a fact in words. Exactly as reported, before any interpretation."""
    kind: Literal["fact"]
    value: float | None = None
    unit: Unit | None = None
    text: Text | None = None
    concept: InputName | None = Field(None, description="Common name such as 'revenue', to compare sources")
    line: StatementLine | None = None

    @model_validator(mode="after")
    def _figure_or_text(self) -> Self:
        if self.value is None and self.text is None:
            raise ValueError("give a value or a text")
        if (self.value is None) != (self.unit is None):
            raise ValueError("value and unit belong together")
        if self.source.type in OPINION:
            raise ValueError("statements by analysts and short sellers are claims, not facts: use kind 'claim'")
        return self


class Claim(_EvidenceBase):
    """What someone says: a short seller, an analyst, a news article, or management about the future."""
    kind: Literal["claim"]
    text: Text
    value: float | None = None
    unit: Unit | None = None

    @model_validator(mode="after")
    def _value_has_unit(self) -> Self:
        if (self.value is None) != (self.unit is None):
            raise ValueError("value and unit belong together")
        return self


class Company(Strict):
    """Facts about the company that decide how its reports are read. One entry per run."""
    kind: Literal["company"]
    id: Literal["company"] = "company"
    name: Text
    type: Literal["operating", "lender"]
    exchange: Text
    reporting_currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
    price_currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
    accounting_standard: Text
    language: Text
    fiscal_year_end: Annotated[str, StringConstraints(pattern=r"^(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")]
    reporting_frequency: Literal["quarterly", "half_yearly", "yearly"]


class Gap(Strict):
    """A report that could not be found, also after asking the user. The run continues and the report names the gap."""
    kind: Literal["gap"]
    id: Id
    report: Text
    period_end: date
    reason: Reason


Evidence = Annotated[Fact | Claim | Company | Gap, Field(discriminator="kind")]


# --- Case: what was decided -------------------------------------------------------------------------------------------

class Judgement(Strict):
    """A number we chose ourselves."""
    judgement: float
    label: Text
    reason: Reason
    unit: Unit = "ratio"
    evidence: list[EvidenceRef] = []


# The tags make sure that a wrong entry gives one clear message instead of one per possible type.
Input = Annotated[
    Annotated[Ref, Tag("reference")] | Annotated[Judgement, Tag("judgement")],
    Discriminator(lambda value: "reference" if isinstance(value, str) else "judgement"),
]
Inputs = Annotated[dict[InputName, Input], Field(min_length=1)]


class Target(StrEnum):
    """Value per share is calculated from these seven inputs and nothing else."""
    OPERATING_ASSETS = "operating_assets"
    OPERATING_LIABILITIES = "operating_liabilities"
    FINANCIAL_ASSETS = "financial_assets"
    FINANCIAL_LIABILITIES = "financial_liabilities"
    NONCONTROLLING_INTEREST = "noncontrolling_interest"
    LASTING_PROFIT = "lasting_profit"
    SHARE_COUNT = "share_count"


class Effect(Strict):
    target: Target
    direction: Literal["increase", "decrease"]
    amount: ResultRef | None = Field(None, description="Empty: the result of this entry's own formula")


class NoEffect(Strict):
    """The finding fits none of the seven targets. It is shown as an open point and doesn't change the value."""
    target: Literal["none"]
    explanation: Reason


def _effect_type(value: Any) -> str:
    target = value.get("target") if isinstance(value, dict) else getattr(value, "target", None)
    return "none" if target == "none" else "effect"


AnyEffect = Annotated[
    Annotated[Effect, Tag("effect")] | Annotated[NoEffect, Tag("none")], Discriminator(_effect_type)
]


class LineType(Strict):
    """What a line of the balance sheet is."""
    kind: Literal["line_type"]
    id: Id
    line: EvidenceRef
    type: Literal["operating", "financial", "cash", "stake", "noncontrolling_interest"]
    ownership_percent: float | None = Field(None, gt=0, le=100)
    reason: Reason | None = None
    evidence: list[EvidenceRef] = []

    @model_validator(mode="after")
    def _stake_has_ownership(self) -> Self:
        if (self.type == "stake") != (self.ownership_percent is not None):
            raise ValueError("ownership_percent is required for a stake and not allowed for other types")
        return self


class Alternative(Strict):
    """Another reasonable treatment. The code calculates value and decision for it as well."""
    label: Text
    reason: Reason
    inputs: Inputs | None = Field(None, description="Inputs that differ; empty means: without this correction")
    equally_valid: bool = Field(description="If true and the decisions differ, the more cautious decision counts")


class OperatingIncome(Strict):
    """
    For a company that reports no operating income: the lines of its income statement that belong to the business. The code
    adds them up for the last twelve months and for each year. Interest, income from stakes and taxes stay out.
    """
    kind: Literal["operating_income"]
    id: Literal["operating_income"] = "operating_income"
    add: Annotated[list[EvidenceRef], Field(min_length=1, description="For example sales. Any period; the code finds the others")]
    subtract: list[EvidenceRef] = Field([], description="For example costs")
    left_out: dict[EvidenceRef, Reason] = Field({}, description="Lines that don't belong to the business, each with its reason")
    reason: Reason

    @model_validator(mode="after")
    def _each_line_once(self) -> Self:
        lines = [*self.add, *self.subtract, *self.left_out]
        if twice := sorted({line for line in lines if lines.count(line) > 1}):
            raise ValueError(f"{twice[0]} is used twice")
        return self


class ProfitItem(Strict):
    """
    What to do with an item next to operating income.
      keep    it is in operating income and will repeat
      remove  it is in operating income and won't repeat
      add     it is not in operating income but belongs to lasting profit, such as the income of a 20-50% stake
    """
    kind: Literal["profit_item"]
    id: Id
    line: EvidenceRef | ResultRef = Field(description="The reported figure, or an own calculation such as an average")
    treatment: Literal["keep", "remove", "add"]
    nature: Literal["income", "expense"] = Field(description="Whether the item raised or lowered profit")
    after_tax: bool = Field(False, description="True if the amount is already after tax, such as equity income")
    reason: Reason
    alternative: Alternative | None = None
    evidence: list[EvidenceRef] = []

    @model_validator(mode="after")
    def _alternative_has_no_inputs(self) -> Self:
        if self.alternative and self.alternative.inputs:
            raise ValueError("the alternative of a profit item is to leave it as reported; it has no inputs")
        return self


class Finding(Strict):
    """Anything that was found: with an own calculation, or in words only."""
    kind: Literal["finding"]
    id: Id
    label: Text
    question: Text
    formula: Text | None = None
    inputs: Inputs | None = None
    effects: list[AnyEffect] = Field([], description="Amounts for lasting_profit are after tax")
    reason: Reason | None = None
    alternative: Alternative | None = None
    evidence: list[EvidenceRef] = []

    @model_validator(mode="after")
    def _complete(self) -> Self:
        if (self.formula is None) != (self.inputs is None):
            raise ValueError("formula and inputs belong together")
        if self.formula is None:
            if self.reason is None:
                raise ValueError("a finding without a formula needs a reason")
            if any(isinstance(e, Effect) and e.amount is None for e in self.effects):
                raise ValueError("an effect needs an amount: give a formula, or name the result to use")
        if self.alternative and self.alternative.inputs and not set(self.alternative.inputs) <= set(self.inputs or {}):
            raise ValueError("the alternative can only change inputs of this formula")
        if len(self.effects) > 1 and any(isinstance(e, NoEffect) for e in self.effects):
            raise ValueError("target 'none' can't be combined with other effects")
        return self


class Answer(Strict):
    score: Literal["good", "partly", "weak"]
    reason: Reason
    evidence: list[EvidenceRef] = []


class DriverTest(Strict):
    """The four questions of Step 5.3.1 for one driver."""
    kind: Literal["driver"]
    id: Id
    driver: Literal["sales", "profit_margin", "asset_turnover", "net_operating_assets"]
    historical_stability: Answer
    validity_of_history: Answer
    visibility: Answer
    control: Answer
    hardly_affects_value: Reason | None = Field(None, description="Why a change hardly moves the value, if so")
    values: Inputs


class Scenario(Strict):
    kind: Literal["scenario"]
    id: Id
    name: Text
    story: Reason
    case: Literal["severe", "run_rate", "stress", "base", "upside", "other"]
    formula: Text = Field(description="Gives the lasting profit after tax in this scenario")
    inputs: Inputs
    effects: list[Effect] = []
    probability_percent: int = Field(ge=0, le=100, multiple_of=5)
    probability_reasons: Annotated[list[Reason], Field(min_length=2)]
    survival: Literal["no_concern", "needs_refinancing", "at_risk"]
    evidence: list[EvidenceRef] = []

    @model_validator(mode="after")
    def _effects_have_amounts(self) -> Self:
        if any(e.amount is None for e in self.effects):
            raise ValueError("every effect of a scenario needs an amount, because the formula gives the profit")
        return self


class InformationPoint(Strict):
    group: Literal["others_know_more", "numbers_may_mislead", "business_is_genuine", "minority_shareholders"]
    finding: Reason
    concern: Literal["none", "some", "serious"]
    evidence: list[EvidenceRef] = []


class InformationRisk(Strict):
    kind: Literal["information_risk"]
    id: Literal["information_risk"] = "information_risk"
    rating: Literal["low", "medium", "high"]
    reason: Reason
    points: Annotated[list[InformationPoint], Field(min_length=1)]


class Storyline(Strict):
    """Runs through all sections. Replaced whenever the answer changes."""
    kind: Literal["storyline"]
    id: Literal["storyline"] = "storyline"
    central_question: Text
    current_answer: Text
    open_points: list[Text] = []


class SectionLink(Strict):
    """How a section is connected to the others."""
    kind: Literal["section"]
    id: Id
    section: int = Field(ge=2, le=7)
    uses: list[Ref | Id] = Field(description="Earlier results or decisions")
    finding: Reason
    changes_answer: Reason
    passes_on: list[Text]

    @model_validator(mode="after")
    def _id_fits(self) -> Self:
        if self.id != f"section_{self.section}":
            raise ValueError(f"the id must be 'section_{self.section}'")
        return self


class Deviation(Strict):
    """Another measure than the procedure's standard one. Both values are calculated by the code."""
    kind: Literal["deviation"]
    id: Id
    standard: Text
    replacement: Text
    reason: Reason
    value_standard: ResultRef
    value_replacement: ResultRef
    evidence: list[EvidenceRef] = []


class Verdict(Strict):
    """The words around the decision. The decision itself is calculated."""
    kind: Literal["verdict"]
    id: Literal["verdict"] = "verdict"
    answer_to_central_question: Reason
    would_change_decision: Annotated[list[Text], Field(min_length=1)]
    can_still_be_met: bool = Field(description="Could the unmet conditions be met within a foreseeable time? If not: pass")
    open_questions: list[Text] = []
    signals_to_monitor: list[Text] = []


Decision = Annotated[
    LineType | OperatingIncome | ProfitItem | Finding | DriverTest | Scenario | InformationRisk | Storyline | SectionLink | Deviation
    | Verdict,
    Field(discriminator="kind"),
]


# --- Results: what was computed ---------------------------------------------------------------------------------------

class ResultInput(Strict):
    value: float | str
    label: Text
    source: Ref | Literal["judgement"] = Field(alias="from")
    reason: Text | None = None

    @model_validator(mode="after")
    def _judgement_has_reason(self) -> Self:
        if self.source == "judgement" and not self.reason:
            raise ValueError("a judgement needs its reason")
        return self


class Result(Strict):
    """A computed value that can be understood without opening another file."""
    id: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)*$")]
    label: Text
    formula: Text = Field(description="With names: max_exposure * probability")
    calculation: Text = Field(description="With numbers: 50 * 0.40")
    value: float | str
    unit: Unit | Literal["decision", "rating"]
    inputs: Annotated[dict[InputName, ResultInput], Field(min_length=1)]


# --- Review: what the second AI agent found ---------------------------------------------------------------------------

class ReviewFinding(Strict):
    id: Id
    about: Ref | Id = Field(description="The decision, result or piece of evidence in question")
    round: int = Field(ge=1, le=2)
    question: Text
    objection: Reason
    outcome: Literal["confirmed", "overturned", "unsupported"]


# --- Documents ---------------------------------------------------------------------------------------------------------

class Passage(Strict):
    """A piece of text with its place in the document: a page of a PDF or a section of a web page."""
    page: int | None = None
    section: Text | None = None
    text: Text


class Document(Strict):
    """A file in the folder documents/. Its text is saved next to it, in passages."""
    id: Id
    file: Text
    title: Text
    type: SourceType
    published: date
    url: Text | None = None
    added_by: Literal["code", "user"]
    passages: int
    period_end: date | None = Field(None, description="For a report: the end of the period it is about")


# --- Files ------------------------------------------------------------------------------------------------------------

def _unique_ids(entries: list[Any]) -> list[Any]:
    seen = set()
    for entry in entries:
        if entry.id in seen:
            raise ValueError(f"the id '{entry.id}' is used twice")
        seen.add(entry.id)
    return entries


class EvidenceFile(Strict):
    entries: Annotated[list[Evidence], AfterValidator(_unique_ids)] = []


class DocumentsFile(Strict):
    entries: Annotated[list[Document], AfterValidator(_unique_ids)] = []


class PassagesFile(Strict):
    entries: list[Passage] = []


class CaseFile(Strict):
    entries: Annotated[list[Decision], AfterValidator(_unique_ids)] = []


class ResultsFile(Strict):
    entries: Annotated[list[Result], AfterValidator(_unique_ids)] = []


class ReviewFile(Strict):
    entries: Annotated[list[ReviewFinding], AfterValidator(_unique_ids)] = []


# --- Answers of the commands ------------------------------------------------------------------------------------------

class Problem(Strict):
    where: Text
    message: Text


class CommandAnswer(Strict):
    """Every command answers like this, whether it worked or not."""
    status: Literal["ok", "error"]
    result: dict[str, Any]
    errors: list[Problem]
    next_step: Text

    @model_validator(mode="after")
    def _errors_fit_status(self) -> Self:
        if (self.status == "error") != bool(self.errors):
            raise ValueError("an error needs at least one problem, and a success has none")
        return self


def problems(error: ValidationError) -> list[Problem]:
    """Turn a validation error into messages that name the field."""
    found = []
    for e in error.errors():
        where = ".".join(str(part) for part in e["loc"]) or "entry"
        message = e["msg"].removeprefix("Value error, ")
        if e["type"] == "extra_forbidden":
            message = "unknown field"
        elif e["type"] == "missing":
            message = "this field is missing"
        found.append(Problem(where=where, message=message))
    return found
