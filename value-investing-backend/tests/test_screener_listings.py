"""
Screener job: one listing per company (main_listing.py), excluded depositary receipts, removal of old rows, and
the share count of depositary receipts. The cases are real EODHD data from December 2026.

The tests with `conn` need the dev database, but only use temporary tables that hide the real ones.
"""
import os
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

MIGRATION_DIR = Path(__file__).resolve().parents[1] / "migrations" / "quickfs_database"
sys.path.insert(0, str(MIGRATION_DIR))

import migrate_screener_data as screener  # noqa: E402
from main_listing import hidden_listings  # noqa: E402


def _l(symbol, primary=None, venue=None, isin=None, reports=(), name="", has_price=True):
    ticker, exchange = symbol.rsplit(".", 1)
    return dict(qfs_symbol=symbol, ticker=ticker, exchange=exchange, venue=venue or exchange, primary_ticker=primary,
                isin=isin, reports=reports, name=name, has_price=has_price)


# --- which listing stays --------------------------------------------------------------------------
def test_frankfurt_is_hidden_behind_the_primary_listing():
    assert hidden_listings([_l("ESEA.US", "ESEA.US", "NASDAQ"), _l("2LE1.F", "ESEA.US")]) == {"2LE1.F"}
    assert hidden_listings([_l("HAM.V", "HAM.V"), _l("7PD0.F", "HAM.V")]) == {"7PD0.F"}


def test_nyse_and_nasdaq_come_before_the_primary_listing_of_eodhd():
    assert hidden_listings([_l("SAN.PA", "SAN.PA"), _l("SNY.US", "SAN.PA", "NASDAQ")]) == {"SAN.PA"}
    assert hidden_listings([_l("2330.TW", "2330.TW"), _l("TSM.US", "2330.TW", "NYSE")]) == {"2330.TW"}


def test_over_the_counter_is_not_nasdaq():
    r = {("USD", "2024-12-31", 10066, 731)}
    assert hidden_listings([_l("CNSWY.US", None, "PINK", reports=r), _l("CSU.TO", "CSU.TO", reports=r)]) == {"CNSWY.US"}


def test_company_stays_if_its_main_listing_is_missing():
    # 9898.HK is not in the list: outdated, or an exchange we do not have
    assert hidden_listings([_l("2WB.F", "9898.HK")]) == set()
    # two listings with the same missing main listing: one stays
    assert hidden_listings([_l("2WB.F", "9898.HK"), _l("2WB.STU", "9898.HK")]) == {"2WB.STU"}


def test_same_annual_report_without_primary_or_isin():
    r23, r24, r25 = (("CNY", f"20{y}-12-31", 1, 2, 3) for y in (23, 24, 25))
    listings = [_l("MOMO.US", "MOMO.US", "NASDAQ", reports={r23, r24}), _l("1MO.F", "1MO.F", reports={r24, r25})]
    assert hidden_listings(listings) == {"1MO.F"}


def test_same_isin():
    assert hidden_listings([_l("X0T.F", isin="VGG270541169"), _l("X0T.STU", isin="VGG270541169")]) == {"X0T.STU"}


def test_share_classes_are_kept_on_the_home_exchange_only():
    r = {("USD", "2025-12-31", 1, 2, 3)}
    listings = [_l("GOOG.US", "GOOG.US", "NASDAQ", reports=r), _l("GOOGL.US", "GOOGL.US", "NASDAQ", reports=r),
                _l("ABEA.F", "GOOGL.US", reports=r)]
    assert hidden_listings(listings) == {"ABEA.F"}


def test_share_before_receipt_without_a_home_listing():
    r = {("USD", "2025-12-31", 1, 2, 3)}
    listings = [_l("AAGIY.US", "AAGIY.US", "PINK", reports=r, name="AIA Group Ltd ADR"),
                _l("AAIGF.US", None, "PINK", reports=r, name="AIA Group Limited")]
    assert hidden_listings(listings) == {"AAGIY.US"}


def test_listing_without_price_never_hides_the_others():
    listings = [_l("ESEA.US", "ESEA.US", "NASDAQ", has_price=False), _l("2LE1.F", "ESEA.US")]
    assert hidden_listings(listings) == {"ESEA.US"}


def test_different_companies_are_not_mixed_up():
    assert hidden_listings([_l("A.US", "A.US", "NYSE"), _l("B.US", None, "NYSE"), _l("C.F")]) == set()


# --- depositary receipts --------------------------------------------------------------------------
@pytest.mark.parametrize("ticker,exchange,name,excluded", [
    ("E2NP34", "SA", "Enphase Energy, Inc.", True),
    ("QUAL3", "SA", "Qualicorp", False),
    ("TAEE11", "SA", "Taesa", False),
    ("RHM", "NEO", "Rheinmetall CDR (CAD Hedged)", True),
    ("CDR", "TO", "Some Mining Corp", False),
    ("VIAAY", "US", "Flughafen Wien AG ADR", False),
])
def test_receipts_without_known_ratio_are_excluded(ticker, exchange, name, excluded):
    comp = {"ticker": ticker, "exchange": exchange, "name": name, "company_type": "Common Stock"}
    assert bool(screener.exclusion_reason(comp, "USD")) is excluded


@pytest.mark.parametrize("shares,receipts,expected", [
    (11.2, 335.5, 335.5),      # Flughafen Wien: 30 receipts per share
    (21.2, 4238.3, 4238.3),    # Constellation: 200
    (272.1, 157.9, 272.1),     # Weibo: SharesOutstanding holds only class A
    (123.4, 121.7, 123.4),     # Qfin: already counted in receipts
])
def test_bulk_import_counts_receipts(monkeypatch, shares, receipts, expected):
    for name in ("EODHD_API_TOKEN", "S3_BUCKET_NAME", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(name, os.environ.get(name, "test"))
    pytest.importorskip("boto3")
    import download_eodhd_bulk as bulk
    import main as importer
    period = {"date": "2026-09-30", "currency_symbol": "EUR"}
    data = bulk.normalize_company({
        "General": {"Code": "X", "Exchange": "PINK", "CurrencyCode": "USD", "PrimaryTicker": "X.US"},
        "SharesStats": {"SharesOutstanding": receipts},
        "Financials": {"Income_Statement": {"quarterly_last_0": {**period, "totalRevenue": "100"}},
                       "Balance_Sheet": {"quarterly_last_0": {**period, "commonStockSharesOutstanding": str(shares)}}}})
    rows = importer._process_company(data, "US")
    assert rows["income_quarter"][0]["shares_diluted"] == pytest.approx(expected)
    company = rows["companies"][0]
    assert (company["qfs_symbol"], company["exchange"], company["venue"]) == ("X.US", "US", "PINK")


# --- the whole job --------------------------------------------------------------------------------
TABLES = ["tradedcompanies", "valuation", "incomestatementannual", "balancesheetannual", "balancesheetquarter",
          "cashflowstatementannual", "keyratiosquarter", "keyratiosannual", "fxrate", "screenerdata"]


@pytest.fixture
def conn():
    psycopg2 = pytest.importorskip("psycopg2")
    try:
        c = psycopg2.connect(host=os.environ.get("DB_HOST", "localhost"), port=os.environ.get("DB_PORT", "5433"),
                             dbname=os.environ["POSTGRES_DB"], user=os.environ["POSTGRES_USER"],
                             password=os.environ["POSTGRES_PASSWORD"], connect_timeout=3)
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"dev database not reachable: {e}")
    with c.cursor() as cur:
        for t in TABLES:
            cur.execute(f"CREATE TEMP TABLE quickfs_dj_{t} AS SELECT * FROM public.quickfs_dj_{t} LIMIT 0")
        cur.execute("CREATE UNIQUE INDEX ON pg_temp.quickfs_dj_screenerdata (qfs_symbol_id)")
    c.commit()
    yield c
    c.close()


class _KeepOpen:
    """The job closes its connection; the test still needs it for the temporary tables."""
    def __init__(self, conn):
        self._conn = conn

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def close(self):
        pass


def _insert(conn, table, **values):
    with conn.cursor() as cur:
        cur.execute(f"INSERT INTO pg_temp.quickfs_dj_{table} ({', '.join(values)}) "
                    f"VALUES ({', '.join(['%s'] * len(values))})", list(values.values()))
    conn.commit()


def _company(conn, symbol, days_old, primary=None, venue=None, net_income=78_600_000):
    ticker, exchange = symbol.split(".")
    _insert(conn, "tradedcompanies", qfs_symbol=symbol, ticker=ticker, exchange=exchange, name=ticker, currency="USD",
            last_close_price=10.0, primary_ticker=primary, venue=venue)
    _insert(conn, "balancesheetquarter", qfs_symbol_id=symbol, period_end_date=date.today() - timedelta(days=days_old),
            reporting_currency="USD")
    for years_ago, income in ((1, net_income), (2, 121_200_000)):
        day = date(date.today().year - years_ago, 3, 31)
        _insert(conn, "incomestatementannual", qfs_symbol_id=symbol, period_end_date=day, reporting_currency="USD",
                revenue=984_600_000, net_income=income)
        _insert(conn, "balancesheetannual", qfs_symbol_id=symbol, period_end_date=day, reporting_currency="USD",
                total_assets=3_424_200_000)


def _symbols(conn, monkeypatch):
    """Runs the job and returns what is in the screener afterwards."""
    # information_schema lists the columns of the real and the temporary table
    columns = screener.get_updatable_columns
    monkeypatch.setattr(screener, "get_updatable_columns", lambda **kw: list(dict.fromkeys(columns(**kw))))
    monkeypatch.setattr(screener.psycopg2, "connect", lambda **kw: _KeepOpen(conn))
    screener.main()
    with conn.cursor() as cur:
        cur.execute("SELECT qfs_symbol_id FROM quickfs_dj_screenerdata ORDER BY 1")
        return [r[0] for r in cur.fetchall()]


def test_old_rows_and_second_listings_are_removed(conn, monkeypatch):
    _company(conn, "RCO.PA", 90, primary="RCO.PA")
    _company(conn, "REMYY.US", 90, venue="PINK", net_income=78_700_000)  # differs in the newest year, like the real one
    _insert(conn, "tradedcompanies", qfs_symbol="UTGN.US", ticker="UTGN", exchange="US", name="UTG", currency="USD")
    _insert(conn, "balancesheetquarter", qfs_symbol_id="UTGN.US", period_end_date=date.today() - timedelta(days=400))
    for symbol in ("RCO.PA", "REMYY.US", "UTGN.US"):   # rows of an earlier run
        _insert(conn, "screenerdata", qfs_symbol_id=symbol, name="old")
    assert _symbols(conn, monkeypatch) == ["RCO.PA"]
    with conn.cursor() as cur:   # companies and statements are untouched
        cur.execute("SELECT count(*) FROM quickfs_dj_tradedcompanies")
        assert cur.fetchone()[0] == 3


def test_second_listing_stays_if_the_main_listing_is_outdated(conn, monkeypatch):
    _company(conn, "RCO.PA", 400, primary="RCO.PA")
    _company(conn, "REMYY.US", 90, venue="PINK")
    assert _symbols(conn, monkeypatch) == ["REMYY.US"]


def test_without_any_company_the_table_is_not_emptied(conn, monkeypatch):
    _insert(conn, "screenerdata", qfs_symbol_id="RCO.PA", name="old")
    assert _symbols(conn, monkeypatch) == ["RCO.PA"]


@pytest.mark.parametrize("currency,rate,expected", [("USD", None, 1e6), ("GBX", 0.0127, 12_700), ("SEK", None, None)])
def test_market_cap_in_usd(conn, monkeypatch, currency, rate, expected):
    _company(conn, "X.LSE", 90)
    with conn.cursor() as cur:
        cur.execute("UPDATE quickfs_dj_tradedcompanies SET currency = %s", (currency,))
        cur.execute("UPDATE quickfs_dj_incomestatementannual SET shares_eop = 100000")
        cur.execute("UPDATE quickfs_dj_balancesheetquarter SET net_operating_assets = 5000")
        for table in ("incomestatementannual", "balancesheetannual", "balancesheetquarter"):
            cur.execute(f"UPDATE quickfs_dj_{table} SET reporting_currency = %s", (currency,))
    if rate:
        _insert(conn, "fxrate", from_currency=currency, to_currency="USD", rate=rate)
    assert _symbols(conn, monkeypatch) == ["X.LSE"]
    with conn.cursor() as cur:
        cur.execute("SELECT market_cap_usd, net_operating_assets_q FROM quickfs_dj_screenerdata")
        market_cap, noa = cur.fetchone()
    assert market_cap == (pytest.approx(expected) if expected else None)
    assert noa == 5000
