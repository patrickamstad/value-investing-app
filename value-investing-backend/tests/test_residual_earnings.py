"""
Valuation job (migrations/quickfs_database/migrate_valuation_data.py): required and actual residual earnings,
exchange rates, net operating assets, and the debt that EODHD leaves empty on the newest quarter.

The formula tests need no database. The tests with `conn` run the real SQL on temporary tables that hide the
real ones, on the dev database (DB_HOST / DB_PORT / POSTGRES_* env vars). Stored data is not read or changed.
"""
import os
import sys
from pathlib import Path

import pytest

MIGRATION_DIR = Path(__file__).resolve().parents[1] / "migrations" / "quickfs_database"
sys.path.insert(0, str(MIGRATION_DIR))

import migrate_screener_data as screener  # noqa: E402
import migrate_valuation_data as mv  # noqa: E402
from eodhd_field_mappings import transform_balance_sheet  # noqa: E402

M = 1e6


# --- formulas -----------------------------------------------------------------------------------
def test_required_travelzoo_by_hand():
    # price 5.65 x 10.197M shares = 57.6M market cap, B0 = -14.956M
    mcap = 5.65 * 10.197 * M
    # 50%: 0.1 * (115.226 + 14.956) = 13.018    30%: 0.1 * (82.304 + 14.956) = 9.726
    assert mv.required_residual_earnings(mcap, -14.956 * M, 0.5) == pytest.approx(13.018 * M, rel=1e-3)
    assert mv.required_residual_earnings(mcap, -14.956 * M, 0.3) == pytest.approx(9.726 * M, rel=1e-3)


def test_required_puts_the_full_model_on_the_target_value():
    mcap, b0, r, g = 500.0, 120.0, mv.WACC, 0.0
    re = mv.required_residual_earnings(mcap, b0, 0.5)
    full_model = b0 + re / (1 + r) + re / ((1 + r) * (r - g))
    assert full_model == pytest.approx(mcap / (1 - 0.5))


def test_required_is_negative_far_below_book_value():
    assert mv.required_residual_earnings(100.0, 1000.0, 0.5) == pytest.approx(-80.0)


def test_actual_operating_and_equity():
    assert mv.actual_residual_earnings_operating(200.0, 1000.0) == pytest.approx(200 * 0.75 - 100)
    assert mv.actual_residual_earnings_equity(15.0, 100.0) == pytest.approx(5.0)


def test_both_methods_agree_if_debt_costs_exactly_r():
    noa, debt, op_income = 1000.0, 400.0, 200.0
    b0 = noa - debt
    net_income = op_income * (1 - mv.TAX_RATE) - mv.WACC * debt
    assert (mv.actual_residual_earnings_equity(net_income, b0)
            == pytest.approx(mv.actual_residual_earnings_operating(op_income, noa)))


@pytest.mark.parametrize("pe,passes", [(4.9, True), (5.1, False)])
def test_equity_basis_at_50_percent_means_pe_of_5(pe, passes):
    r = mv.residual_earnings_from_inputs("equity", 1000.0, 333.0, 0.0, 0.0, 0.0, 1000.0 / pe, 0.0)
    assert (r["residual_earnings_ttm"] >= r["required_residual_earnings_50_mos"]) is passes


@pytest.mark.parametrize("industry,basis", [
    ("Credit Services", "equity"), (" Credit Services ", "equity"),
    ("Banks - Diversified", None), ("Insurance - Life", None), ("Asset Management", None),
    ("Mortgage Finance", None), ("Insurance Brokers", "operating"),
    ("Auto Manufacturers", "operating"), (None, "operating"),
])
def test_valuation_basis(industry, basis):
    assert mv.valuation_basis(industry) == basis


def test_basis_selects_the_method_and_comparison_uses_both():
    args = (100.0, 50.0, -500.0, 40.0, 40.0, 8.0, 6.0)   # required at 50% = 15, operating = 80, equity = 3
    op, eq = (mv.residual_earnings_from_inputs(b, *args) for b in ("operating", "equity"))
    assert (op["residual_earnings_ttm"], eq["residual_earnings_ttm"]) == (pytest.approx(80), pytest.approx(3))
    assert eq["residual_earnings_3y_avg"] == pytest.approx(1)
    for r in (op, eq):
        assert r["re_method_diff"] == pytest.approx((3 - 80) / 100)
        assert r["re_methods_disagree"] == 1


def test_equity_value_lexin_by_hand():
    # LX.US 2026-12-25: B0 = 1710.1M, 165.49M shares, RE 3y average = 18.42M, RE ttm = -183.58M
    per_share, total = mv.equity_value_from_residual_earnings(1710.098 * M, 18.424 * M, 165.49 * M)
    assert (per_share, total) == (pytest.approx(11.447, rel=1e-3), pytest.approx(1894.34 * M, rel=1e-3))
    assert mv.equity_value_from_residual_earnings(1710.098 * M, -183.58 * M, 165.49 * M)[0] < 0
    assert mv.equity_value_from_residual_earnings(None, 1.0, 1.0) == (None, None)
    assert mv.equity_value_from_residual_earnings(100.0, None, 1.0) == (None, None)
    assert mv.equity_value_from_residual_earnings(100.0, 1.0, None) == (None, pytest.approx(110.0))


def test_missing_inputs_stay_empty():
    r = mv.residual_earnings_from_inputs("operating", None, 50.0, 100.0, 40.0, None, 8.0, 8.0)
    assert r["required_residual_earnings_50_mos"] is None and r["residual_earnings_3y_avg"] is None
    assert r["re_method_diff"] is None and r["re_methods_disagree"] is None
    assert r["residual_earnings_ttm"] == pytest.approx(20)
    assert set(mv.residual_earnings_from_inputs(None, *[1.0] * 7).values()) == {None}


# --- import: long-term debt empty on the newest quarter -------------------------------------------
def _bs(**kw):
    return transform_balance_sheet({"date": "2026-10-31", "currency_symbol": "USD", **kw}, "X.US")


def test_missing_long_term_debt_comes_from_total_debt():
    # Deere 2026-10-31 as returned by EODHD
    row = _bs(totalAssets=105568 * M, totalLiab=77313 * M, totalCurrentLiabilities=34844 * M,
              totalStockholderEquity=28248 * M, shortTermDebt=20605 * M, shortLongTermDebtTotal=61217 * M)
    assert row["lt_debt"] == pytest.approx(40612 * M)
    assert row["st_debt"] == pytest.approx(20605 * M)
    assert (row["total_current_liabilities"] + row["lt_debt"] + row["other_lt_liabilities"]
            == pytest.approx((105568 - 28248) * M))


def test_reported_debt_is_never_changed():
    row = _bs(shortTermDebt=10, longTermDebt=20, shortLongTermDebtTotal=99)
    assert (row["st_debt"], row["lt_debt"]) == (10, 20)
    row = _bs(shortTermDebt=10, capitalLeaseObligations=5, shortLongTermDebtTotal=12)   # nothing unexplained
    assert (row["st_debt"], row["lt_debt"]) == (10, None)
    assert _bs(longTermDebt=20, shortLongTermDebtTotal=26)["st_debt"] == 6


# --- screener -------------------------------------------------------------------------------------
def test_every_valuation_column_reaches_the_screener():
    mapping = screener.SCREENERDATA_MAPPING["Valuation"]
    for column in mv.VALUATION_COLUMNS[2:]:
        assert mapping[column] == column


def test_screener_leaves_fundamentals_empty_without_rate():
    row = {"revenue": 100.0, "shares_diluted": 5.0}
    assert screener.map_columns(row, "IncomeAnnual", 2.0) == {"revenue_y": 200.0, "shares_diluted_y": 5.0}
    assert screener.map_columns(row, "IncomeAnnual", None) == {"revenue_y": None, "shares_diluted_y": 5.0}


# --- SQL on temporary tables ------------------------------------------------------------------------
TABLES = ["tradedcompanies", "incomestatementannual", "incomestatementquarter", "balancesheetquarter", "fxrate",
          "valuation"]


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
            # no constraints except the unique one the upsert needs; temp tables are found before the real ones
            cur.execute(f"CREATE TEMP TABLE quickfs_dj_{t} AS SELECT * FROM public.quickfs_dj_{t} LIMIT 0")
        cur.execute("CREATE UNIQUE INDEX ON pg_temp.quickfs_dj_valuation (qfs_symbol_id, valuation_date)")
    c.commit()
    yield c
    c.close()


QUARTERS = ["2026-09-30", "2026-06-30", "2026-03-31", "2025-12-31", "2025-09-30"]
HALVES = ["2026-06-30", "2025-12-31", "2025-06-30"]


def _insert(conn, table, **values):
    with conn.cursor() as cur:
        cur.execute(f"INSERT INTO pg_temp.quickfs_dj_{table} ({', '.join(values)}) "
                    f"VALUES ({', '.join(['%s'] * len(values))})", list(values.values()))
    conn.commit()


def _company(conn, symbol="X.US", industry="Software", dates=QUARTERS, reporting="USD", trading="USD",
             noa=(1000, 900, 900, 900, 600), op_income=(50, 40, 30, 20, 999), newest_currency=True):
    _insert(conn, "tradedcompanies", qfs_symbol=symbol, industry=industry, currency=trading, last_close_price=10.0,
            has_new_financials=True)
    for i, date in enumerate(dates):
        currency = reporting if (i or newest_currency) else None
        _insert(conn, "incomestatementquarter", qfs_symbol_id=symbol, period_end_date=date, revenue=500,
                operating_income=op_income[i], net_income_available_to_shareholders=25, shares_diluted=60,
                reporting_currency=currency)
        _insert(conn, "balancesheetquarter", qfs_symbol_id=symbol, period_end_date=date, total_equity=700 + i,
                net_operating_assets=noa[i], total_assets=5000, total_liabilities=4000, reporting_currency=currency)
    for i, year in enumerate((2025, 2024, 2023, 2022)):
        _insert(conn, "incomestatementannual", qfs_symbol_id=symbol, period_end_date=f"{year}-12-31", revenue=1000,
                operating_income=(100, 200, 300, 9999)[i], net_income_available_to_shareholders=(70, 80, 90, 9999)[i],
                reporting_currency=reporting)


def _values(conn, symbol="X.US", industry="Software"):
    fx = mv.get_fx_rates(conn)[symbol]
    return dict(zip(mv.VALUATION_COLUMNS[2:], mv.value_company(conn, symbol, industry, fx)))


def test_newest_noa_for_valuation_average_for_rnoa(conn):
    _company(conn)
    v = _values(conn)
    # TTM = 50+40+30+20 = 140 -> NOPAT 105; NOA0 = 1000 (newest), B0 = 700
    assert v["residual_earnings_ttm"] == pytest.approx(105 - 100)
    assert v["penman_equity_ttm"] == pytest.approx(700 + 5 / 0.1)
    assert v["rnoa_ttm"] == pytest.approx(105 / ((1000 + 600) / 2))     # today and one year ago
    # 3y average = 200 -> NOPAT 150, last three years only
    assert v["residual_earnings_3y_avg"] == pytest.approx(150 - 100)
    # required: market cap 600
    assert v["required_residual_earnings_50_mos"] == pytest.approx(0.1 * (1200 - 700))
    assert v["residual_earnings_ttm_equity"] == pytest.approx(100 - 70)


def test_rnoa_uses_todays_noa_if_last_year_is_missing(conn):
    _company(conn, dates=QUARTERS[:4])
    assert _values(conn)["rnoa_ttm"] == pytest.approx(105 / 1000)


def test_half_year_reporter(conn):
    _company(conn, dates=HALVES, noa=(1000, 900, 600), op_income=(80, 60, 999))
    v = _values(conn)
    assert v["residual_earnings_ttm"] == pytest.approx(105 - 100)
    assert v["rnoa_ttm"] == pytest.approx(105 / 800)


def _income(conn, rows, symbol="X.US"):
    """Replace the income statements: (date, revenue, gross profit, operating income, net income). Tax = 25% of pretax."""
    with conn.cursor() as cur:
        cur.execute("DELETE FROM pg_temp.quickfs_dj_incomestatementquarter")
    for date, revenue, gross, op, net in rows:
        _insert(conn, "incomestatementquarter", qfs_symbol_id=symbol, period_end_date=date, revenue=revenue,
                gross_profit=gross, operating_income=op, net_income=net, net_income_available_to_shareholders=net,
                pretax_income=net / 0.75, income_tax=net / 3, shares_diluted=60, reporting_currency="USD")


def test_invented_quarters_are_not_counted_twice(conn):
    # Yü Group as returned by EODHD: real half-years are June and December, the other two are halves of them
    _company(conn)
    _income(conn, [("2026-06-30", 405.4, 49.4, 30.6, 15.9), ("2026-03-31", 202.7, 25.55, 9.9, 7.95),
                   ("2025-12-31", 359.362, 52.366, 33.479, 19.376), ("2025-09-30", 179.681, 26.9185, 12.2145, 9.688)])
    v = _values(conn)
    assert v["residual_earnings_ttm"] == pytest.approx(0.75 * (30.6 + 33.479) - 100)
    assert v["penman_equity_ttm"] == pytest.approx(700 + v["residual_earnings_ttm"] / 0.1)
    assert v["residual_earnings_ttm_equity"] == pytest.approx(15.9 + 19.376 - 70)


def test_half_year_followed_by_real_quarters(conn):
    # June is a half-year with an invented March; the second half of 2025 is split into two quarters
    _company(conn)
    _income(conn, [("2026-06-30", 200, 100, 80, 60), ("2026-03-31", 100.9, 50.4, 40.3, 30.2),
                   ("2025-12-31", 80, 40, 30, 20), ("2025-09-30", 80, 40, 30, 20)])
    assert _values(conn)["residual_earnings_ttm"] == pytest.approx(0.75 * (80 + 30 + 30) - 100)


def test_real_quarters_are_always_counted(conn):
    # revenue doubles, but the other lines do not
    _company(conn)
    _income(conn, [("2026-09-30", 200, 130, 90, 60), ("2026-06-30", 100, 55, 30, 20),
                   ("2026-03-31", 90, 50, 25, 15), ("2025-12-31", 95, 52, 28, 18)])
    assert _values(conn)["residual_earnings_ttm"] == pytest.approx(0.75 * (90 + 30 + 25 + 28) - 100)


def test_new_filter_equals_old_filter(conn):
    """RE_ttm >= RE_required  <=>  penman value per share / price >= 1 / (1 - MoS)."""
    for i, op in enumerate((10, 60, 90, 120, 123, 124, 130, 400)):
        s = f"S{i}.US"
        _company(conn, symbol=s, op_income=(op, op, op, op, 0))
        v = _values(conn, symbol=s)
        ratio = v["penman_per_share_ttm"] / 10.0
        assert (v["residual_earnings_ttm"] >= v["required_residual_earnings_50_mos"]) == (ratio >= 1 / 0.5)
        assert (v["residual_earnings_ttm"] >= v["required_residual_earnings_30_mos"]) == (ratio >= 1 / 0.7)


def test_missing_quarter_is_not_a_year(conn):
    _company(conn, op_income=(50, None, 30, 20, 999))
    v = _values(conn)
    assert v["residual_earnings_ttm"] is None and v["penman_equity_ttm"] is None
    assert v["residual_earnings_ttm_equity"] is not None


def test_foreign_currency_converts_financials_but_not_the_price(conn):
    _company(conn, reporting="CNY", newest_currency=False)     # currency empty on the newest quarter
    _insert(conn, "fxrate", from_currency="CNY", to_currency="USD", rate=0.15)
    v = _values(conn)
    assert v["residual_earnings_ttm"] == pytest.approx(0.15 * 5)
    assert v["required_residual_earnings_50_mos"] == pytest.approx(0.1 * (1200 - 0.15 * 700))
    assert v["penman_equity_ttm"] == pytest.approx(0.15 * 750)


@pytest.mark.parametrize("reporting", ["CNY", None])
def test_missing_rate_or_currency_gives_empty_values(conn, reporting):
    _company(conn, reporting=reporting)
    v = _values(conn)
    assert v.pop("valuation_basis") == "operating"
    assert set(v.values()) == {None}


def test_credit_services_and_banks(conn):
    _company(conn, symbol="C.US", industry="Credit Services")
    v = _values(conn, "C.US", "Credit Services")
    assert v["residual_earnings_ttm"] == v["residual_earnings_ttm_equity"] == pytest.approx(30)
    assert v["residual_earnings_3y_avg"] == pytest.approx(80 - 70)
    # value = B0 + RE / r, 60 shares; RNOA and implied growth stay empty
    assert v["penman_equity_ttm"] == pytest.approx(700 + 30 / 0.1)
    assert v["penman_equity"] == pytest.approx(700 + 10 / 0.1)
    assert v["penman_per_share_ttm"] == pytest.approx(1000 / 60)
    assert v["penman_per_share"] == pytest.approx(800 / 60)
    assert all(v[c] is None for c in ("rnoa", "rnoa_ttm", "penman_g", "penman_g_ttm"))
    _company(conn, symbol="B.US", industry="Banks - Regional")
    v = _values(conn, "B.US", "Banks - Regional")
    assert set(v.values()) == {None}


def test_credit_services_filter_and_currency(conn):
    """Same rule as for all other companies: RE >= RE_required  <=>  value per share / price >= 1 / (1 - MoS)."""
    _insert(conn, "fxrate", from_currency="CNY", to_currency="USD", rate=0.15)
    for symbol, reporting, rate in (("U.US", "USD", 1.0), ("F.US", "CNY", 0.15)):
        _company(conn, symbol=symbol, industry="Credit Services", reporting=reporting)
        v = _values(conn, symbol, "Credit Services")
        assert v["penman_per_share_ttm"] == pytest.approx(rate * 1000 / 60)
        assert ((v["residual_earnings_ttm"] >= v["required_residual_earnings_30_mos"])
                == (v["penman_per_share_ttm"] / 10.0 >= 1 / 0.7))


def test_second_run_on_the_same_day_replaces_the_first(conn):
    _company(conn)
    # the temp table has no id default: values are all this test is about
    for price in (10.0, 12.0):
        with conn.cursor() as cur:
            cur.execute("UPDATE pg_temp.quickfs_dj_tradedcompanies SET last_close_price = %s", (price,))
        row = ("X.US", "2026-12-24") + mv.value_company(conn, "X.US", "Software", 1.0)
        mv.save_valuations(conn, [row])
        mv.update_prices(conn, ["X.US"], "2026-12-24")
    with conn.cursor() as cur:
        cur.execute("SELECT price, required_residual_earnings_50_mos FROM quickfs_dj_valuation")
        assert cur.fetchall() == [(12.0, pytest.approx(0.1 * (1440 - 700)))]


def test_one_bad_company_does_not_stop_the_job(conn, capsys):
    conn.autocommit = True
    _company(conn, symbol="A.US")
    _company(conn, symbol="BAD.US", noa=(1e308, 1e308, 1, 1, 1e308), op_income=(1e308,) * 5)
    _company(conn, symbol="C.US")
    industries = dict.fromkeys(("A.US", "BAD.US", "C.US"), "Software")
    failed = mv.value_companies(conn, industries, mv.get_fx_rates(conn), "2026-12-24")
    assert failed == ["BAD.US"]
    assert "[SKIPPED] BAD.US" in capsys.readouterr().out
    with conn.cursor() as cur:
        cur.execute("SELECT qfs_symbol_id, price FROM quickfs_dj_valuation ORDER BY 1")
        assert cur.fetchall() == [("A.US", 10.0), ("C.US", 10.0)]


def test_batches_are_saved_as_they_are_done(conn, monkeypatch):
    conn.autocommit = True
    monkeypatch.setattr(mv, "BATCH_SIZE", 1)
    _company(conn, symbol="A.US")
    _company(conn, symbol="B.US")
    original = mv.value_company

    def killed_at_second(c, symbol, *args):
        if symbol == "B.US":
            raise RuntimeError("stopped")
        return original(c, symbol, *args)

    monkeypatch.setattr(mv, "value_company", killed_at_second)
    with pytest.raises(RuntimeError):
        mv.value_companies(conn, dict.fromkeys(("A.US", "B.US"), "Software"), mv.get_fx_rates(conn), "2026-12-24")
    with conn.cursor() as cur:
        cur.execute("SELECT qfs_symbol_id FROM quickfs_dj_valuation")
        assert cur.fetchall() == [("A.US",)]
