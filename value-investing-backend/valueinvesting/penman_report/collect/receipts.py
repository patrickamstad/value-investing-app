"""
Receipts such as American Depositary Shares (ADS). One receipt can stand for one, several or a part of an ordinary share.
Without this ratio, the price of a receipt would be compared with the value of something else.

No single source is reliable enough. Reports also describe old ratios, and the numbers of EODHD can be old or wrong. So we
find the ratio in up to three independent ways, and it counts only if two of them agree:
  report   the words in the annual report: "each representing eight ordinary shares"
  shares   ordinary shares in the report / receipts at EODHD
  price    price of the receipt / price of the ordinary share on its home exchange
"""
import math
import re
from collections import Counter

_WORDS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen",
          "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty"]
_NUMBERS = {word: float(i) for i, word in enumerate(_WORDS, 1)} | {
    "twenty-five": 25.0, "thirty": 30.0, "forty": 40.0, "fifty": 50.0, "hundred": 100.0, "one hundred": 100.0}
_PARTS = {"half": 2, "third": 3, "quarter": 4, "fourth": 4, "fifth": 5, "sixth": 6, "eighth": 8, "tenth": 10, "twentieth": 20}
_AMOUNT = (r"(?:(?P<top>one|two|three|\d+)(?:[\s-]+|/)(?P<part>half|third|quarter|fourth|fifth|sixth|eighth|tenth|twentieth|\d+)s?"
           r"|(?P<number>\d+(?:\.\d+)?|one hundred|twenty-five|[a-z]+))")
_RATIO = re.compile(r"represent(?:s|ing|ed)?\s+(?:the right to receive\s+|an interest in\s+)?" + _AMOUNT
                    + r"(?:\s*\(\d+\))?\s+(?:of\s+(?:an?|one)\s+)?(?:[\w'\"]+\s+){0,4}?shares?", re.I)
_RECEIPT = re.compile(r"\bADSs?\b|\bADRs?\b|depositary\s+(?:share|receipt)s?", re.I)


def is_receipt(titles: list[str]) -> bool:
    return any("deposit" in title.lower() for title in titles)


# "twenty (20) ADSs representing one (1) share": the number of receipts stands in front
_SEVERAL = re.compile(r"(?P<count>\d+|[a-z]+(?:-five)?)\s*(?:\(\d+\)\s*)?(?:ADSs|ADRs|American Depositary (?:Shares|Receipts))\s*$", re.I)
CLOSE = 0.18  # the numbers of shares are from different days, and prices differ a little between exchanges


def ratio(texts: list[str]) -> tuple[float, str] | None:
    """Ordinary shares per receipt and the words that say so. If a text has several, the most frequent one counts."""
    found = []
    for text in texts:
        for match in _RATIO.finditer(text):
            before = text[max(0, match.start() - 120):match.start()]
            value = _value(match)
            if value and _RECEIPT.search(before):
                several = _SEVERAL.search(before)
                value /= (_number(several["count"]) or 1) if several else 1
                found.append((value, " ".join(text[max(0, match.start() - 80):match.end()].split())))
    if not found:
        return None
    value = Counter(v for v, _ in found).most_common(1)[0][0]
    return value, next(words for v, words in found if v == value)[:300]


def settle(report: float | None, shares: float | None, price: float | None) -> tuple[float | None, str]:
    """The ratio if two ways agree, and a sentence about what each of them says."""
    ways = {"the report says": report, "the numbers of shares give": shares, "the prices give": price}
    words = "; ".join(f"{name} {value:.3g}" for name, value in ways.items() if value) or "no source names it"
    others = [v for v in (shares, price) if v]
    if report and any(_close(report, v) for v in others):
        return report, words
    if report is None and len(others) == 2 and _close(*others):
        return _usual(others[1]), words
    return None, words


def _close(a: float, b: float) -> bool:
    return abs(math.log(a / b)) <= CLOSE


def _usual(value: float) -> float | None:
    """3.96 -> 4 and 0.49 -> 0.5. Only if it is clearly one of the usual ratios."""
    usual = [float(n) for n in (*range(1, 11), 12, 15, 20, 25, 30, 40, 50, 100)]
    best = min([*usual, *(1 / n for n in usual)], key=lambda n: abs(math.log(n / value)))
    return best if abs(math.log(best / value)) < 0.05 else None


def _value(match: re.Match) -> float | None:
    if match["part"]:
        top, part = match["top"].lower(), match["part"].lower()
        return (_NUMBERS.get(top) or float(top)) / (_PARTS.get(part) or float(part))
    return _number(match["number"])


def _number(text: str) -> float | None:
    return _NUMBERS.get(text.lower()) or (float(text) if re.fullmatch(r"\d+(\.\d+)?", text) else None)
