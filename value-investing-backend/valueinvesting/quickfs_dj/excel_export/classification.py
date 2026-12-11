"""
Operating vs financial classification used by the Excel export.

Reference: migrations/quickfs_database/migrate_op_assets_and_liabilities.py
(the migration job is not part of the backend image, so the constants are copied here;
tests/test_classification_sync.py checks that both copies stay identical).

    operating_assets      = total_assets - FINANCIAL_CASH_SHARE * cash_and_equiv - Σ FINANCIAL_ASSET_FIELDS
    operating_liabilities = total_liabilities - Σ FINANCIAL_LIABILITY_FIELDS
    net_operating_assets  = operating_assets - operating_liabilities
"""

FINANCIAL_CASH_SHARE = 0.7
FINANCIAL_ASSET_FIELDS = ["st_investments", "equity_and_other_investments"]
FINANCIAL_LIABILITY_FIELDS = [
    "st_debt",
    "current_capital_leases",
    "lt_debt",
    "noncurrent_capital_leases",
    "pension_liabilities",
]
