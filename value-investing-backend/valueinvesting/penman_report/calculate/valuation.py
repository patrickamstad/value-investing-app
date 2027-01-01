"""
Penman's model in both directions.

  from profit to value:  ReOI = profit - r x NOA        value = book value + ReOI / (r - g)
  from price to profit:  target value = market value / (1 - margin of safety)
                         required ReOI = (r - g) x (target value - book value)
"""
from .book import Book

_R = {"required_return": "parameter:required_return"}
_RG = _R | {"growth": "parameter:growth"}


def market(book: Book) -> None:
    """Price, number of shares and what the market pays for the whole company."""
    book.calc("price.today", "Share price", "price", {"price": book.latest("share_price")})
    book.calc("share_count.reported", "Number of shares", "shares", {"shares": book.latest("share_count")})
    book.calc("market_value.today", "Market value of equity", "price * shares",
              {"price": "result:price.today", "shares": "result:share_count.reported"})
    book.calc("value_per_share.required", "Value per share needed for the margin of safety",
              "price / (1 - margin_of_safety)",
              {"price": "result:price.today", "margin_of_safety": "parameter:margin_of_safety"})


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
