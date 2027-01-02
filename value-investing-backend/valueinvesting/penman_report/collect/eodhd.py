"""
Share price, number of shares, figures for comparison and peers from EODHD.

Filings come first: whatever a filing also reports is only used to compare. The figures of EODHD are always the newest
ones, also if we look at an earlier day. So everything that wasn't public on the data date is left out.
"""
import json
import math
import re
from datetime import date, timedelta
from urllib.parse import quote, urlencode

from ..files import PenmanError, fail
from ..schemas import Fact, Location, Period, Source, SourceType
from ..settings import setting
from .web import Fetch, NotFound, fetcher

API = "https://eodhd.com/api/"
PAGE = "https://eodhd.com/financial-summary/"  # for people; needs no key
YEARS, PEER_YEARS = 5, 3
PEERS, CANDIDATES, MOST_TRIED = 5, 10, 25
OLDEST_PRICE = 30  # days; an older price means that the share isn't traded any more
# A report is normally public after this many days; used if EODHD doesn't know when it was filed
DAYS_TO_PUBLISH = {"yearly": 120, "quarterly": 75}
# Some exchanges quote in hundredths of the currency
HUNDREDTHS = {"GBX": "GBP", "ILA": "ILS", "ZAC": "ZAR"}

_FIGURES = [  # our name, statement, field
    ("revenue", "Income_Statement", "totalRevenue"),
    ("operating_income", "Income_Statement", "operatingIncome"),
    ("operating_cash_flow", "Cash_Flow", "totalCashFromOperatingActivities"),
]


def symbol_of(ticker: str) -> str:
    """AAPL -> AAPL.US, BRK.B -> BRK-B.US, 11B.WAR stays."""
    name, _, ending = ticker.upper().partition(".")
    if not ending:
        return f"{name}.US"
    return f"{name}-{ending}.US" if ending in ("A", "B", "C") else f"{name}.{ending}"


class Eodhd:
    def __init__(self, fetch: Fetch | None = None, token: str | None = None):
        self._token = token or setting("EODHD_API_TOKEN", "for prices and peers")
        self._fetch = fetch or fetcher()
        self._companies: dict[str, dict] = {}

    def _get(self, path: str, **options):
        query = urlencode(options | {"fmt": "json", "api_token": self._token}, quote_via=quote)
        try:
            return json.loads(self._fetch(f"{API}{path}?{query}"))
        except NotFound:
            raise fail("EODHD", f"has nothing for '{path}'") from None
        except ValueError:
            raise fail("EODHD", f"the answer for '{path}' can't be read") from None

    def company(self, symbol: str) -> dict:
        if symbol not in self._companies:
            found = self._get(f"fundamentals/{symbol}",
                              filter="General,Highlights,outstandingShares,Financials::Income_Statement,Financials::Cash_Flow")
            if not isinstance(found, dict) or not found.get("General"):
                raise fail("EODHD", f"doesn't know '{symbol}'")
            self._companies[symbol] = found
        return self._companies[symbol]

    def price_currency(self, symbol: str) -> str:
        currency = self.company(symbol)["General"]["CurrencyCode"]
        return HUNDREDTHS.get(currency, currency)

    def quarters(self, symbol: str) -> list[date]:
        """The ends of the periods with figures, newest first."""
        found = _statement(self.company(symbol), "Income_Statement").get("quarterly") or {}
        return sorted((date.fromisoformat(d) for d, e in found.items() if e.get("totalRevenue")), reverse=True)

    def reporting_currency(self, symbol: str) -> str | None:
        return _statement(self.company(symbol), "Income_Statement").get("currency_symbol")

    # --- the company itself ---

    def price(self, symbol: str, data_date: date) -> Fact:
        """
        The last closing price before the data date. The close of the data date itself is left out: during the day it
        doesn't exist yet, so the same run would give another result in the morning than in the evening.
        """
        days = self._closing_prices(symbol, data_date - timedelta(days=1))
        if not days:
            raise fail("share price", f"EODHD has no price of {symbol} in the {OLDEST_PRICE} days before {data_date}")
        day, currency = days[-1], self.company(symbol)["General"]["CurrencyCode"]
        value = day["close"] / 100 if currency in HUNDREDTHS else day["close"]
        end = date.fromisoformat(day["date"])
        return _fact(symbol, f"share_price_{end:%Y_%m_%d}", f"Closing price on {end}", round(value, 6),
                     f"{HUNDREDTHS.get(currency, currency)} per share", "share_price", Period(end=end), end, "end of day, close")

    def _closing_prices(self, symbol: str, last: date) -> list[dict]:
        found = self._get(f"eod/{symbol}", **{"from": str(last - timedelta(days=OLDEST_PRICE)), "to": str(last)})
        return [d for d in found if d.get("close")]

    def exchange_rate(self, reporting: str, trading: str, data_date: date) -> Fact:
        """How many units of the reporting currency one unit of the trading currency costs; same day as the share price."""
        pair = f"{trading}{reporting}"
        days = self._closing_prices(f"{pair}.FOREX", data_date - timedelta(days=1))
        if not days:
            raise fail("exchange rate", f"EODHD has no rate for {reporting} per {trading}")
        end = date.fromisoformat(days[-1]["date"])
        return _fact(f"{pair}.FOREX", f"exchange_rate_{end:%Y_%m_%d}", f"1 {trading} in {reporting} on {end}", days[-1]["close"],
                     f"{reporting} per {trading}", "exchange_rate", Period(end=end), end, "end of day, close")

    def shares(self, symbol: str, data_date: date) -> Fact:
        """The newest number that was public. Usually an average of the quarter, so a filing is always better."""
        quarters = _statement(self.company(symbol), "Income_Statement").get("quarterly") or {}
        for entry in sorted(_entries(self.company(symbol).get("outstandingShares"), "quarterly"),
                            key=lambda e: e["dateFormatted"], reverse=True):
            end = date.fromisoformat(entry["dateFormatted"])
            public = _public_since(quarters.get(str(end)) or {}, end, "quarterly")
            if entry.get("shares") and public <= data_date:
                return _fact(symbol, f"share_count_eodhd_{end:%Y_%m_%d}", f"Number of shares, quarter to {end} (often an average)",
                             float(entry["shares"]), "shares", "share_count", Period(end=end), public, "outstandingShares.quarterly")
        raise fail("share count", f"EODHD has no number of shares of {symbol} before {data_date}")

    def figures(self, symbol: str, data_date: date) -> list[Fact]:
        """A few yearly figures, to compare them with those of the filings."""
        return [_fact(symbol, f"{concept}_eodhd_{end:%Y_%m_%d}", f"{concept.replace('_', ' ').capitalize()}, EODHD", *amount,
                      concept, period, public, field)
                for concept, statement, field in _FIGURES
                for end, period, public, amount in _years(self.company(symbol), statement, field, data_date, YEARS)]

    def price_against_home(self, symbol: str, data_date: date) -> float | None:
        """Price of a receipt / price of the ordinary share at home, on the same day. Nothing if EODHD doesn't know the home."""
        home = self.company(symbol)["General"].get("PrimaryTicker")
        if not home or home == symbol:
            return None
        here, there = self.price(symbol, data_date), self.price(home, data_date)
        if abs((here.period.end - there.period.end).days) > 5:
            return None
        rate = 1.0
        if here.unit != there.unit:
            rate = self.exchange_rate(here.unit[:3], there.unit[:3], data_date).value
        return here.value / (there.value * rate)

    def is_depositary_receipt(self, symbol: str) -> bool:
        return self.company(symbol)["General"].get("HomeCategory") == "ADR"

    # --- peers ---

    def suggest_peers(self, symbol: str, data_date: date) -> tuple[list[str], list[str]]:
        """
        Five peers, and the other candidates. Candidates are the ten companies of the same industry and market that are
        closest in market value; the five closest in sales are taken. Market values are those of today.
        """
        own = self.company(symbol)
        industry, value = own["General"].get("Industry"), own["Highlights"].get("MarketCapitalization")
        currency = self.reporting_currency(symbol)
        sales = self._sales(symbol, data_date, currency)
        if not (industry and value and sales):
            raise fail("peers", f"EODHD doesn't know industry, market value or sales of {symbol}; name peers with --peers")
        found = {}
        for exchange in ("nasdaq", "nyse") if symbol.endswith(".US") else (symbol.split(".")[-1].lower(),):
            for sign, order in (("<", "desc"), (">", "asc")):  # the next smaller and the next larger ones
                filters = [["industry", "=", industry], ["exchange", "=", exchange], ["market_capitalization", sign, int(value)]]
                answer = self._get("screener", filters=json.dumps(filters), limit=MOST_TRIED,
                                   sort=f"market_capitalization.{order}")
                for other in answer.get("data", []):
                    if other.get("market_capitalization"):
                        found[f"{other['code']}.{other['exchange']}"] = other["market_capitalization"]
        found.pop(symbol, None)
        nearest = sorted(found, key=lambda s: (_distance(found[s], value), s))[:MOST_TRIED]
        known, companies = {}, {_same_company(own)}
        for other in nearest:
            if len(known) == CANDIDATES:
                break
            try:
                company = self.company(other)
                if company["General"].get("Type") != "Common Stock" or _same_company(company) in companies:
                    continue  # a preferred share, or another class of a share we have
                if not symbol.endswith(".US") and _country(company) != _country(own):
                    continue  # foreign companies that are only traded here as well, such as US shares in Zurich
                if amount := self._sales(other, data_date, currency):
                    known[other] = amount
                    companies.add(_same_company(company))
            except PenmanError:
                continue  # one unknown candidate doesn't matter
        ranked = sorted(known, key=lambda s: (_distance(known[s], sales), s))
        if not ranked:
            raise fail("peers", f"EODHD has no peers of {symbol}; name peers with --peers")
        return ranked[:PEERS], ranked[PEERS:]

    def _sales(self, symbol: str, data_date: date, currency: str | None) -> float | None:
        """Sales of the last year, in the given currency."""
        years = _years(self.company(symbol), "Income_Statement", "totalRevenue", data_date, 1)
        own = self.reporting_currency(symbol)
        if not years or not currency or not own:
            return None
        amount = float(_statement(self.company(symbol), "Income_Statement")["yearly"][str(years[0][0])]["totalRevenue"])
        if own != currency:
            rates = self._closing_prices(f"{own}{currency}.FOREX", data_date - timedelta(days=1))
            if not rates:
                return None
            amount *= rates[-1]["close"]
        return amount if amount > 0 else None

    def peer(self, symbol: str, data_date: date) -> list[Fact]:
        """Sales and operating income of the last three years, in the currency of the peer."""
        name = _clean(self.company(symbol)["General"]["Name"])
        short = f"peer_{re.sub(r'[^a-z0-9]+', '_', symbol.lower())}"
        found = [_fact(symbol, f"{short}_{concept}_{end:%Y_%m_%d}", f"{name} ({symbol}): {concept.replace('_', ' ')}", *amount,
                       f"{short}_{concept}", period, public, field)
                 for concept, statement, field in _FIGURES[:2]
                 for end, period, public, amount in _years(self.company(symbol), statement, field, data_date, PEER_YEARS)]
        if not found:
            raise fail("peers", f"EODHD has no figures of {symbol} before {data_date}")
        return found


def _statement(company: dict, name: str) -> dict:
    return company.get(f"Financials::{name}") or {}


def _entries(block, name: str) -> list[dict]:
    """EODHD sends lists sometimes as a list and sometimes as {'0': …, '1': …}."""
    found = (block or {}).get(name) or []
    return list(found.values()) if isinstance(found, dict) else found


def _public_since(entry: dict, end: date, kind: str) -> date:
    """The filing date at EODHD is sometimes empty or the end of the period itself. Then we assume the usual delay."""
    filed = entry.get("filing_date")
    filed = date.fromisoformat(filed) if filed else end
    return filed if filed > end else end + timedelta(days=DAYS_TO_PUBLISH[kind])


def _years(company: dict, statement: str, field: str, data_date: date, most: int) -> list[tuple]:
    """The last years that were public on the data date, newest first: end, period, public since, (value, unit)."""
    found = []
    for day, entry in sorted((_statement(company, statement).get("yearly") or {}).items(), reverse=True):
        end = date.fromisoformat(day)
        public = _public_since(entry, end, "yearly")
        currency = entry.get("currency_symbol") or _statement(company, statement).get("currency_symbol")
        if entry.get(field) is None or not currency or public > data_date:
            continue
        found.append((end, Period(start=_year_before(end) + timedelta(days=1), end=end), public,
                      _amount(float(entry[field]), currency)))
    return found[:most]


def _year_before(end: date) -> date:
    """31 December 2025 -> 31 December 2024; the end of February stays the end of February."""
    return (end + timedelta(days=1)).replace(year=end.year - (0 if (end.month, end.day) == (12, 31) else 1)) - timedelta(days=1)


def _amount(value: float, currency: str) -> tuple[float, str]:
    return (value / 1000, f"{currency} thousands") if value % 1000 == 0 else (value, currency)


def _distance(a: float, b: float) -> float:
    """How many times larger or smaller. Twice as large and half as large are equally far away."""
    return abs(math.log(a / b))


def _same_company(company: dict) -> str:
    """Equal for all shares of one company."""
    return company["General"].get("CIK") or _clean(company["General"]["Name"]).lower()


def _country(company: dict) -> str:
    """Country of the company, from the number of its share (ISIN). Empty if unknown."""
    return (company["General"].get("ISIN") or "")[:2]


def _clean(text: str) -> str:
    return " ".join(text.split())


def _fact(symbol: str, identifier: str, label: str, value: float, unit: str, concept: str, period: Period, published: date,
          field: str) -> Fact:
    return Fact(kind="fact", id=identifier, label=label, value=value, unit=unit, concept=concept, period=period,
                source=Source(type=SourceType.DATA_PROVIDER, title=f"EODHD, {symbol}", published=published, url=f"{PAGE}{symbol}"),
                location=Location(field=field), reliability="medium")
