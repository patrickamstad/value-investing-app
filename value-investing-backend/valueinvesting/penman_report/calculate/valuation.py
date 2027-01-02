"""
Penman's model in both directions.

  from profit to value:  ReOI = profit - r x NOA        value = book value + ReOI / (r - g)
  from price to profit:  target value = market value / (1 - margin of safety)
                         required ReOI = (r - g) x (target value - book value)
"""
from ..files import fail
from ..schemas import SourceType
from .book import Book, Missing

_R = {"required_return": "parameter:required_return"}
_RG = _R | {"growth": "parameter:growth"}


def market(book: Book) -> None:
    """Price, number of shares and what the market pays for the whole company."""
    _price(book)
    _shares(book)
    book.calc("market_value.today", "Market value of equity", "price * shares",
              {"price": "result:price.today", "shares": "result:share_count.reported"})
    book.calc("value_per_share.required", "Value per share needed for the margin of safety",
              "price / (1 - margin_of_safety)",
              {"price": "result:price.today", "margin_of_safety": "parameter:margin_of_safety"})


def _price(book: Book) -> None:
    """
    Everything is calculated in the currency of the reports. If the share trades in another one, we convert the price once,
    with the exchange rate of the same day. The results are then shown in both currencies.
    """
    price = book.latest("share_price")
    company = book.entries.get("company")
    trading = book.facts[price.removeprefix("evidence:")].unit[:3]
    if company is None or trading == company.reporting_currency:
        book.calc("price.today", "Share price", "price", {"price": price})
        return
    try:
        rate = book.latest("exchange_rate")
    except Missing:
        raise Missing(f"the price is in {trading} and the reports are in {company.reporting_currency}, but there is no evidence "
                      f"with the concept 'exchange_rate' (unit '{company.reporting_currency} per {trading}')") from None
    unit = book.facts[rate.removeprefix("evidence:")].unit
    if unit != f"{company.reporting_currency} per {trading}":
        raise fail("exchange rate", f"is in '{unit}', but '{company.reporting_currency} per {trading}' is needed")
    book.calc("exchange_rate.today", "Exchange rate", "rate", {"rate": rate})
    book.calc("price.trading", f"Share price in {trading}", "price", {"price": price})
    book.calc("price.today", f"Share price in {company.reporting_currency}", "price * exchange_rate",
              {"price": "result:price.trading", "exchange_rate": "result:exchange_rate.today"})


def _shares(book: Book) -> None:
    """
    The number in the newest report counts, also if EODHD has a newer one: that is often an average. If a receipt (ADS) is
    traded, we count receipts: the ordinary shares divided by the shares in one receipt.
    """
    counts = [f for f in book.facts.values() if f.concept == "share_count" and f.value is not None]
    reported = [f for f in counts if f.source.type != SourceType.DATA_PROVIDER]
    newest = max(reported or counts, key=lambda f: (f.period.end, f.source.published, f.id), default=None)
    if not any(f.concept == "depositary_receipt" for f in book.facts.values()):
        if newest is None:
            raise Missing("no evidence with the concept 'share_count'")
        book.calc("share_count.reported", "Number of shares", "shares", {"shares": f"evidence:{newest.id}"})
    elif reported and not _ratio_not_found(book):
        book.calc("share_count.reported", "Number of receipts (ADS)", "shares / shares_per_receipt",
                  {"shares": f"evidence:{newest.id}", "shares_per_receipt": book.latest("shares_per_receipt")})
    else:
        book.calc("share_count.reported", "Number of receipts (ADS)", "receipts", {"receipts": book.latest("receipt_count")})


def _ratio_not_found(book: Book) -> bool:
    """The agent looked for the ratio and wrote down that it can't be found. Then EODHD's number of receipts is used."""
    ratios = [f for f in book.facts.values() if f.concept == "shares_per_receipt"]
    return bool(ratios) and all(f.value is None and f.answers for f in ratios)


def in_trading_currency(book: Book) -> None:
    """The values per share in the currency in which the share trades, so that they can be compared with its price."""
    if not book.has("exchange_rate.today"):
        return
    for name in [n for n in book.results if "value_per_share" in n]:
        result = book.results[name]
        book.calc(f"trading.{name}", f"{result.label}, in the currency of the share price", "value / exchange_rate",
                  {"value": f"result:{name}", "exchange_rate": "result:exchange_rate.today"})


def value_from_profit(book: Book, version: str, words: str, sheet: str) -> None:
    """ReOI, value and margin of safety. version: reported or lasting; sheet: reported or safe."""
    shares = f"result:share_count.{sheet}"
    book.calc(f"reoi.{version}", f"ReOI, {words}", "profit - required_return * noa",
              {"profit": f"result:profit.{version}", "noa": f"result:noa.{sheet}"} | _R)
    book.calc(f"equity_value.{version}", f"Value of equity, {words}", "book_value + reoi / (required_return - growth)",
              {"book_value": f"result:book_value.{sheet}", "reoi": f"result:reoi.{version}"} | _RG)
    value = book.calc(f"value_per_share.{version}", f"Value per share, {words}", "equity_value / shares",
                      {"equity_value": f"result:equity_value.{version}", "shares": shares})
    if value > 0:  # with a value of zero or less, there is no margin of safety to calculate
        book.calc(f"margin_of_safety.{version}", f"Margin of safety, {words}", "1 - price / value",
                  {"price": "result:price.today", "value": f"result:value_per_share.{version}"})


def profit_from_price(book: Book, sheet: str, words: str) -> None:
    """What the company must earn for the margin of safety, and what today's price already assumes."""
    book_value = {"book_value": f"result:book_value.{sheet}"}
    noa = {"noa": f"result:noa.{sheet}"}
    market_value = "result:market_value.today"
    if sheet == "safe" and book.has("share_count.safe"):
        market_value = "result:market_value.safe"
        book.calc("market_value.safe", "Market value with the corrected number of shares", "price * shares",
                  {"price": "result:price.today", "shares": "result:share_count.safe"})
    book.calc(f"target_value.{sheet}", "Value needed for the margin of safety", "market_value / (1 - margin_of_safety)",
              {"market_value": market_value, "margin_of_safety": "parameter:margin_of_safety"})
    for name, label, value in (("required", "Required", f"result:target_value.{sheet}"),
                               ("priced", "Priced-in", market_value)):
        book.calc(f"reoi.{name}.{sheet}", f"{label} ReOI, {words}", "(required_return - growth) * (value - book_value)",
                  {"value": value} | book_value | _RG)
        book.calc(f"profit.{name}.{sheet}", f"{label} profit after tax, {words}", "reoi + required_return * noa",
                  {"reoi": f"result:reoi.{name}.{sheet}"} | noa | _R)
    book.calc(f"enterprise_value.{sheet}", f"What the market pays for the business, {words}",
              "market_value + nfo + noncontrolling_interest",
              {"market_value": market_value, "nfo": f"result:nfo.{sheet}",
               "noncontrolling_interest": f"result:noncontrolling_interest.{sheet}"})
