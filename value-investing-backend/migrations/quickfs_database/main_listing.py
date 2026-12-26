"""
Keeps one listing per company in the screener. EODHD has a separate symbol for every exchange a stock trades on
(Weibo: WB.US and 2WB.F), each with the same financial statements.

Two listings belong to the same company if
  - one names the other as its primary ticker, or both name the same primary ticker,
  - they have the same ISIN, or
  - they carry the same annual report (EODHD often leaves the first two empty for over-the-counter stocks).

Which one stays: NYSE / NASDAQ first, otherwise the home exchange that EODHD names as primary, see _rank.
"""
import re
from collections import Counter, defaultdict

US_MAJOR = {"NYSE", "NASDAQ", "AMEX", "NYSE MKT", "NYSE ARCA", "BATS"}
GERMAN = ["XETRA", "F", "STU", "MU", "DU", "HM", "HA", "BE"]
MOSTLY_FOREIGN = {"VI", "MX", "BA", "NEO"}               # mainly second listings of foreign companies
RECEIPT_NAME = re.compile(r"(?<![A-Z])(ADR|ADS|GDR)S?(?![A-Z])")  # AHOLD DELHAI.ADR16 EO-25
LSE_FOREIGN_TICKER = re.compile(r"^0[A-Z0-9]{3}$")       # 0A2O.LSE: foreign shares traded in London


def market(listing):
    """Exchange, with US over-the-counter stocks as an exchange of their own (EODHD calls both 'US')."""
    if listing["exchange"] != "US" or listing["venue"] is None:
        return listing["exchange"]
    return "US" if listing["venue"] in US_MAJOR else "OTC"


def is_home_market(listing):
    m = market(listing)
    if m == "XETRA":
        return (listing["isin"] or "DE").startswith("DE")
    if m == "LSE":
        return not LSE_FOREIGN_TICKER.match(listing["ticker"] or "")
    return m != "OTC" and m not in GERMAN and m not in MOSTLY_FOREIGN


def group_listings(listings):
    """Lists of listings that belong to the same company (union-find over the shared keys)."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for l in listings:
        me = ("symbol", l["qfs_symbol"])
        find(me)
        if l["primary_ticker"]:
            parent[find(("symbol", l["primary_ticker"]))] = find(me)
        if l["isin"]:
            parent[find(("isin", l["isin"]))] = find(me)
        for report in l["reports"]:
            parent[find(("report", report))] = find(me)

    groups = defaultdict(list)
    for l in listings:
        groups[find(("symbol", l["qfs_symbol"]))].append(l)
    return list(groups.values())


def _rank(listing, votes):
    """Smallest wins. votes: how many other listings of the company name this one as primary."""
    m = market(listing)
    return (
        not listing["has_price"],                         # without a price there is nothing to screen
        m != "US",                                        # NYSE / NASDAQ
        not is_home_market(listing),                      # not Frankfurt, over the counter, ...
        bool(RECEIPT_NAME.search((listing["name"] or "").upper())),  # share before receipt
        -votes[listing["qfs_symbol"]],                    # named as primary by EODHD
        listing["primary_ticker"] != listing["qfs_symbol"],
        GERMAN.index(m) if m in GERMAN else len(GERMAN),
        listing["qfs_symbol"],
    )


def hidden_listings(listings):
    """
    Symbols to leave out of the screener.

    Listings on the same exchange as the main listing are kept: these are share classes with their own price
    (GOOG / GOOGL, Volvo A / B). In Germany and over the counter they are second lines of the same share.
    """
    hidden = set()
    for group in group_listings(listings):
        if len(group) == 1:
            continue
        votes = Counter(l["primary_ticker"] for l in group if l["primary_ticker"] != l["qfs_symbol"])
        main = min(group, key=lambda l: _rank(l, votes))
        for l in group:
            share_class = market(l) == market(main) and is_home_market(main) and is_home_market(l) and l["has_price"]
            if l is not main and not share_class:
                hidden.add(l["qfs_symbol"])
    return hidden
