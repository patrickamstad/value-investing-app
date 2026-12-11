"""
Period helpers (pure Python, no Django), so they can be unit-tested without a DB.

TTM uses the same rule as migrations/quickfs_database/migrate_valuation_data.py:
  - quarterly reporters (gap between the two latest interim periods 75-105 days): last 4 periods,
    which must span 250-300 days;
  - semi-annual reporters (gap 165-200 days): last 2 periods, spanning 150-200 days;
  - otherwise no TTM.
"""
from datetime import date


def interim_rows_per_year(rows: list[dict]) -> int | None:
    """rows: interim statements sorted newest first. Returns 4, 2 or None."""
    if len(rows) < 2:
        return None
    gap = (rows[0]["period_end_date"] - rows[1]["period_end_date"]).days
    if 75 <= gap <= 105:
        return 4
    if 165 <= gap <= 200:
        return 2
    return None


def ttm_rows(rows: list[dict]) -> list[dict] | None:
    """The interim rows covering the last 12 months, or None if there is no clean 12-month window."""
    n = interim_rows_per_year(rows)
    if n is None or len(rows) < n:
        return None
    span = (rows[0]["period_end_date"] - rows[n - 1]["period_end_date"]).days
    lo, hi = (250, 300) if n == 4 else (150, 200)
    return rows[:n] if lo <= span <= hi else None


def ttm_value(rows: list[dict], field: str, flow: bool):
    """Sum of the TTM rows for flow items (income/cash flow), latest value for stock items (share counts)."""
    if flow:
        values = [r.get(field) for r in rows]
        if all(v is None for v in values):
            return None
        return sum(v or 0.0 for v in values)
    return rows[0].get(field)


def annual_label(d: date) -> str:
    return d.strftime("%Y-%m")
