"""
The parts of every report, always with the same numbers and titles. Who knows two reports finds everything in the third.

The agent writes one file per part, such as sections/2.md. In it, "## 2.1" starts a sub-section; the title comes from here.
"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Part:
    name: str  # also the name of the file
    title: str  # {company} is replaced
    parts: dict[str, str] = field(default_factory=dict)
    box: bool = False  # opens with its question and answer
    written_by_code: bool = False


SECTIONS = [
    Part("1", "Executive summary"),
    Part("2", "Business, history and industry", {
        "2.1": "Business model", "2.2": "Timeline of phases", "2.3": "The industry", "2.4": "Management's plan",
        "2.5": "The central question"}, box=True),
    Part("3", "What must {company} earn?", {
        "3.1": "The formula", "3.2": "The balance sheet, sorted", "3.3": "The requirement"}, box=True),
    Part("4", "Can we trust these numbers?", {
        "4.1": "Is the book value safe?", "4.2": "Is the profit real, and will it last?", "4.3": "The corrected picture"}, box=True),
    Part("5", "Can {company} reach the required profit?", {
        "5.1": "What is required", "5.2": "What drives residual operating income?", "5.3": "How well do we know each driver?",
        "5.4": "Which combinations of sales and margin are enough?", "5.5": "What must go right?"}, box=True),
    Part("6", "Accounting for risk", {
        "6.1": "How we think about risk", "6.2": "The four risk factors at a glance", "6.3": "Price risk",
        "6.4": "Growth risk: what if residual operating income falls?", "6.5": "Leverage risk", "6.6": "Information risk",
        "6.7": "Is there a margin of safety?"}, box=True),
    Part("7", "Verdict", {
        "7.1": "What would change the decision", "7.2": "What still has to be answered", "7.3": "What to monitor",
        "7.4": "How firm is the decision?"}),
]
APPENDIX = [
    Part("A1", "How the formula works"), Part("A2", "Book value: every check"), Part("A3", "Lasting profit: full calculation"),
    Part("A4", "Four warning signs of weak earnings"), Part("A5", "Line items and the gap between profit and cash"),
    Part("A6", "More combinations of the drivers"), Part("A7", "The scenarios: drivers and one example"),
    Part("A8", "Information checklist"), Part("A9", "Limits of the data and our own choices"), Part("A10", "Glossary"),
    Part("A11", "Sources", written_by_code=True),
]
