"""Loads everything the Excel export needs from the DB into an ExportData (see builder.py)."""
from quickfs_dj.models import (
    BalanceSheetAnnual, BalanceSheetQuarter, CashFlowStatementAnnual, CashFlowStatementQuarter,
    IncomeStatementAnnual, IncomeStatementQuarter, TradedCompanies, Valuation,
)

from .builder import CompanyInfo, ExportData

MODELS = {
    "is": IncomeStatementAnnual,
    "bs": BalanceSheetAnnual,
    "cf": CashFlowStatementAnnual,
    "is_q": IncomeStatementQuarter,
    "bs_q": BalanceSheetQuarter,
    "cf_q": CashFlowStatementQuarter,
}


def load_company(qfs_symbol: str) -> CompanyInfo | None:
    row = (TradedCompanies.objects
           .filter(qfs_symbol=qfs_symbol)
           .values("qfs_symbol", "name", "currency", "last_close_price")
           .first())
    return CompanyInfo(**row) if row else None


def load_export_data(company: CompanyInfo, reporting_currency: str | None, fx_rate: float) -> ExportData:
    """All annual and quarterly periods available in the DB, newest first."""
    tables = {
        alias: list(model.objects.filter(qfs_symbol_id=company.qfs_symbol).order_by("-period_end_date").values())
        for alias, model in MODELS.items()
    }
    valuation = (Valuation.objects
                 .filter(qfs_symbol_id=company.qfs_symbol)
                 .order_by("-valuation_date")
                 .values("valuation_date", "penman_g", "penman_g_ttm")
                 .first())
    return ExportData(company=company, reporting_currency=reporting_currency, fx_rate=fx_rate, tables=tables,
                      valuation=valuation)
