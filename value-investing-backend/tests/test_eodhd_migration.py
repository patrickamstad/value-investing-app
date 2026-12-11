"""
EODHD import (migrations/quickfs_database): balance sheet mapping with minority interest, and the upsert
that lets re-imports pick up restated / backfilled values.

The migration folder is not a package of the backend, so its modules are loaded from their path.
The upsert test uses temporary tables on the dev database (DB_HOST / DB_PORT / POSTGRES_* env vars).
"""
import os
import sys
from pathlib import Path

import pandas as pd
import pytest

MIGRATION_DIR = Path(__file__).resolve().parents[1] / "migrations" / "quickfs_database"
sys.path.insert(0, str(MIGRATION_DIR))

from eodhd_field_mappings import transform_balance_sheet  # noqa: E402
import migration_utils  # noqa: E402

# TZOO.US 2026-03-31 as returned by EODHD (balance sheet, non-zero fields)
TZOO_2026Q1 = {
    "date": "2026-03-31", "currency_symbol": "USD",
    "totalAssets": "50935000.00", "totalCurrentAssets": "28487000.00", "cash": "10571000.00",
    "netReceivables": "15119000.00", "otherCurrentAssets": "2797000.00", "goodWill": "10944000.00",
    "intangibleAssets": "1450000.00", "propertyPlantAndEquipmentNet": "4974000.00",
    "totalLiab": "54090000.00", "totalCurrentLiabilities": "39267000.00", "accountsPayable": "8327000.00",
    "shortTermDebt": "2116000.00", "currentDeferredRevenue": "10657000.00",
    "capitalLeaseObligations": "6623000.00",
    "totalStockholderEquity": "-8269000.00", "commonStock": "104000.00", "retainedEarnings": "6461000.00",
    "accumulatedOtherComprehensiveIncome": "-14834000.00",
    "noncontrollingInterestInConsolidatedEntity": "5114000.00",
    "liabilitiesAndStockholdersEquity": "50935000.00",
}


def test_minority_interest_is_kept_out_of_equity_and_liabilities():
    row = transform_balance_sheet(TZOO_2026Q1, "TZOO.US")
    assert row["minority_interest_liability"] == pytest.approx(5_114_000)
    assert row["total_equity"] == pytest.approx(-8_269_000)          # parent equity, as reported
    # liabilities + equity + minority interest = total assets (= EODHD liabilitiesAndStockholdersEquity)
    assert row["total_liabilities_and_equity"] == pytest.approx(50_935_000)
    # the minority interest is not hidden in other long-term liabilities: line items sum to totalLiab
    assert row["other_lt_liabilities"] == pytest.approx(54_090_000 - 39_267_000 - 6_623_000)
    liab = (row["total_current_liabilities"] + (row["lt_debt"] or 0) + row["noncurrent_capital_leases"]
            + row["other_lt_liabilities"])
    assert liab == pytest.approx(row["total_liabilities"])
    # equity components sum to total_equity without the minority interest
    eq = (row["common_stock"] + row["retained_earnings"] + row["aoci"] + (row["apic"] or 0)
          + (row["treasury_stock"] or 0) + (row["preferred_stock"] or 0) + row["other_equity"])
    assert eq == pytest.approx(row["total_equity"])
    assert row["other_equity"] == pytest.approx(0)


def test_without_minority_interest_the_gap_stays_in_other_lt_liabilities():
    raw = {k: v for k, v in TZOO_2026Q1.items() if k != "noncontrollingInterestInConsolidatedEntity"}
    row = transform_balance_sheet(raw, "TZOO.US")
    assert row["minority_interest_liability"] is None
    assert row["other_lt_liabilities"] == pytest.approx(50_935_000 + 8_269_000 - 39_267_000 - 6_623_000)
    assert row["total_liabilities_and_equity"] == pytest.approx(54_090_000 - 8_269_000)


# --- upsert -------------------------------------------------------------------------------------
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
        cur.execute("""
            CREATE TEMP TABLE t_target (id serial PRIMARY KEY, qfs_symbol_id text, period_end_date date,
                                        total_equity float, minority_interest_liability float,
                                        operating_assets float, UNIQUE (qfs_symbol_id, period_end_date));
            CREATE TEMP TABLE t_staging (id serial, qfs_symbol_id text, period_end_date date,
                                         total_equity float, minority_interest_liability float,
                                         operating_assets float);
        """)
    c.commit()
    yield c
    c.close()


def _load(conn, rows, update_columns):
    df = pd.DataFrame(rows)
    migration_utils.bulk_insert_staging(conn, df, "t_staging")
    out = migration_utils.insert_from_staging(conn, "t_staging", "t_target", ["qfs_symbol_id", "period_end_date"],
                                              update_columns=update_columns(df) if update_columns else None)
    with conn.cursor() as cur:
        cur.execute("TRUNCATE t_staging")
    conn.commit()
    return out


def _rows(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT qfs_symbol_id, period_end_date::text, total_equity, minority_interest_liability, "
                    "operating_assets FROM t_target ORDER BY 1, 2")
        return cur.fetchall()


def test_upsert_fills_backfilled_values_and_keeps_other_columns(conn):
    # like transform_balance_sheet, the rows carry operating_assets = None (filled by a later migration)
    first = [{"qfs_symbol_id": "TZOO.US", "period_end_date": "2026-03-31", "total_equity": -8.269e6,
              "minority_interest_liability": None, "operating_assets": None}]
    _load(conn, first, lambda df: list(df.columns))
    with conn.cursor() as cur:   # filled by a later migration (migrate_op_assets_and_liabilities)
        cur.execute("UPDATE t_target SET operating_assets = 43.5e6")
    conn.commit()

    backfilled = [{**first[0], "minority_interest_liability": 5.114e6},
                  {"qfs_symbol_id": "TZOO.US", "period_end_date": "2026-06-30", "total_equity": -11.74e6,
                   "minority_interest_liability": 5.114e6, "operating_assets": None}]
    touched = _load(conn, backfilled, lambda df: list(df.columns))
    assert touched == ["TZOO.US", "TZOO.US"]                         # one update + one insert
    assert _rows(conn) == [("TZOO.US", "2026-03-31", -8.269e6, 5.114e6, 43.5e6),
                           ("TZOO.US", "2026-06-30", -11.74e6, 5.114e6, None)]

    # unchanged values: nothing is rewritten
    assert _load(conn, backfilled, lambda df: list(df.columns)) == []


def test_upsert_handles_duplicate_keys_in_one_batch(conn):
    dup = [{"qfs_symbol_id": "X.US", "period_end_date": "2025-12-31", "total_equity": 1.0,
            "minority_interest_liability": None}] * 2
    _load(conn, dup, lambda df: list(df.columns))
    assert len(_rows(conn)) == 1


def test_without_update_columns_existing_rows_are_kept(conn):
    row = {"qfs_symbol_id": "TZOO.US", "period_end_date": "2026-03-31", "total_equity": -8.269e6,
           "minority_interest_liability": None}
    _load(conn, [row], None)
    _load(conn, [{**row, "minority_interest_liability": 5.114e6}], None)
    assert _rows(conn)[0][3] is None
