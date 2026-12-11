"""
Computes operating_assets, operating_liabilities and net_operating_assets for the
balance sheet tables.

OPERATING vs FINANCIAL CLASSIFICATION
=====================================
Everything is derived by SUBTRACTION from the reported totals: whatever is not
explicitly financial counts as operating. This keeps the result correct when the
data provider leaves line items empty or lumps them into "other" positions.

    operating_assets      = total_assets
                            - FINANCIAL_CASH_SHARE * cash_and_equiv
                            - Σ FINANCIAL_ASSET_FIELDS
    operating_liabilities = total_liabilities
                            - Σ FINANCIAL_LIABILITY_FIELDS
    net_operating_assets  = operating_assets - operating_liabilities

Financial assets (subtracted from total_assets):
    cash_and_equiv                 70%  (the other 30% is treated as operating / working cash)
    st_investments                 100%
    equity_and_other_investments   100%

Financial liabilities (subtracted from total_liabilities):
    st_debt, current_capital_leases, lt_debt, noncurrent_capital_leases, pension_liabilities

Not subtracted: preferred_stock. It is reported in equity, not in total_liabilities,
so it does not affect operating liabilities. In the Excel export's reformulated
balance sheet it is shown as financial debt (below NOA).

Missing values are treated as 0 (COALESCE).

The same constants are used by:
  - valueinvesting/quickfs_dj/management/commands/helpers.py (update_operating_entries)
  - valueinvesting/quickfs_dj/excel_export/classification.py (Excel export)
tests/test_classification_sync.py checks that they stay identical.
"""
import psycopg2
from psycopg2 import sql
import os
from dotenv import load_dotenv
load_dotenv()


FINANCIAL_CASH_SHARE = 0.7
FINANCIAL_ASSET_FIELDS = ["st_investments", "equity_and_other_investments"]
FINANCIAL_LIABILITY_FIELDS = [
    "st_debt",
    "current_capital_leases",
    "lt_debt",
    "noncurrent_capital_leases",
    "pension_liabilities",
]


def _minus(fields):
    return sql.SQL("").join(
        sql.SQL(" - COALESCE({},0)").format(sql.Identifier(f)) for f in fields
    )


# SQL expressions, built once from the constants above.
OPERATING_ASSETS_SQL = sql.SQL("(COALESCE(total_assets,0) - {share} * COALESCE(cash_and_equiv,0){rest})").format(
    share=sql.Literal(FINANCIAL_CASH_SHARE),
    rest=_minus(FINANCIAL_ASSET_FIELDS),
)
OPERATING_LIABILITIES_SQL = sql.SQL("(COALESCE(total_liabilities,0){rest})").format(
    rest=_minus(FINANCIAL_LIABILITY_FIELDS),
)


def update_operating_entries(
    dbname: str,
    user: str,
    password: str,
    table: str,
    host: str = "localhost",
    port: int = 5432,
    batch_size: int = 10000,  # adjust for performance
):
    """
    Compute operating_assets, operating_liabilities, and net_operating_assets
    for all rows of `table` in batches. Only rows whose stored values differ are updated.
    """
    conn = psycopg2.connect(
        dbname=dbname, user=user, password=password, host=host, port=port
    )
    try:
        with conn:
            with conn.cursor() as cur:
                while True:
                    query = sql.SQL("""
                        WITH to_update AS (
                            SELECT id,
                                   {oa} AS new_operating_assets,
                                   {ol} AS new_operating_liabilities
                            FROM {table}
                            WHERE (
                                    operating_assets IS DISTINCT FROM {oa}
                                 OR operating_liabilities IS DISTINCT FROM {ol}
                                 OR net_operating_assets IS DISTINCT FROM ({oa} - {ol})
                                  )
                            ORDER BY id
                            LIMIT {batch_size}
                        )
                        UPDATE {table} t
                        SET operating_assets     = u.new_operating_assets,
                            operating_liabilities = u.new_operating_liabilities,
                            net_operating_assets  = (u.new_operating_assets - u.new_operating_liabilities)
                        FROM to_update u
                        WHERE t.id = u.id;
                    """).format(
                        oa=OPERATING_ASSETS_SQL,
                        ol=OPERATING_LIABILITIES_SQL,
                        table=sql.Identifier(table),
                        batch_size=sql.Literal(batch_size),
                    )

                    cur.execute(query)
                    rows_updated = cur.rowcount
                    conn.commit()

                    if rows_updated == 0:
                        break

                    # print(f"Updated {rows_updated} rows in {table}...")
        print(f"Updated all rows successfully for {table} in a single SQL statement.")
    finally:
        conn.close()


if __name__ == "__main__":
    update_operating_entries(dbname=os.environ['POSTGRES_DB'], user=os.environ['POSTGRES_USER'], password=os.environ['POSTGRES_PASSWORD'], host=os.environ['DB_HOST'], port=int(os.environ['DB_PORT']), table="quickfs_dj_balancesheetannual")
    update_operating_entries(dbname=os.environ['POSTGRES_DB'], user=os.environ['POSTGRES_USER'], password=os.environ['POSTGRES_PASSWORD'], host=os.environ['DB_HOST'], port=int(os.environ['DB_PORT']), table="quickfs_dj_balancesheetquarter")
