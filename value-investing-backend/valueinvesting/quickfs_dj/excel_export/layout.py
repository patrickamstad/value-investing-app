"""
Declarative row layout of the statement sheets (template: "Copy of Travelzoo (TZOO_US).xlsx").

A Row is either
  - a data row: `field` is read from the column's data row (alias `data`, default: the sheet's own table),
  - a formula row: `formula` is an Excel formula template, written per column. Placeholders:
        {key}         cell of row `key` in the same sheet and column
        {ALIAS:key}   cell of row `key` in another sheet, same period (ALIAS resolved per column, see builder);
                      RBSP = the NOA of the period one year earlier (beginning of period)
        {A:key}       an input cell on the Assumptions sheet (see ASSUMPTION_CELLS)
  - a header / blank row.
The Source column shows `<db_table>.<field>` for data rows and the formula in words for formula rows.
"""
from dataclasses import dataclass

from .classification import FINANCIAL_ASSET_FIELDS, FINANCIAL_CASH_SHARE, FINANCIAL_LIABILITY_FIELDS

# Data aliases -> DB tables (for the Source column).
DB_TABLES = {
    "is": "quickfs_dj_incomestatementannual",
    "bs": "quickfs_dj_balancesheetannual",
    "cf": "quickfs_dj_cashflowstatementannual",
    "is_q": "quickfs_dj_incomestatementquarter",
    "bs_q": "quickfs_dj_balancesheetquarter",
    "cf_q": "quickfs_dj_cashflowstatementquarter",
}

# Sheet names (also used for cross-sheet aliases).
OVERVIEW = "Overview"
INCOME = "Income Statement"
BALANCE = "Balance Sheet"
BALANCE_Q = "BalanceSheetQuarterly"
CASH_FLOW = "Cash Flow Statement"
REFORMULATED = "Reformulated Balance Sheet"
ASSUMPTIONS = "Assumptions"
PENMAN = "Penman"

# Assumption cells, referenced as {A:<key>} from formulas (absolute reference, same for every column).
ASSUMPTION_CELLS = {
    "tax_rate": ("$B$5", "Tax Rate"),
    "wacc": ("$B$6", "WACC (r)"),
    "terminal_growth": ("$B$7", "Terminal Growth (g)"),
}

# Fixed cells on the Overview sheet (written by builder._write_overview, used by the Penman sheet).
OVERVIEW_CELLS = {"price": "$C$4", "unit_mult": "$C$15", "fx": "$C$16"}


@dataclass(frozen=True)
class Row:
    label: str
    field: str | None = None
    formula: str | None = None
    key: str | None = None          # id for formula references; defaults to `field`
    data: str | None = None         # data alias override, e.g. "is" for shares_eop on the balance sheet
    kind: str = "money"             # money | per_share | shares | ratio
    style: str = "normal"           # normal | total | header | blank | check
    flow: bool = True               # TTM: sum interim rows (True) or take the latest (False)

    @property
    def ref_key(self):
        return self.key or self.field


def header(label):
    return Row(label, style="header")


BLANK = Row("", style="blank")

_FIN_ASSETS = " - ".join(["{%s}" % f for f in FINANCIAL_ASSET_FIELDS])
_FIN_LIABS = " - ".join(["{%s}" % f for f in FINANCIAL_LIABILITY_FIELDS])
OA_FORMULA = f"={{total_assets}} - {FINANCIAL_CASH_SHARE}*{{cash_and_equiv}} - {_FIN_ASSETS}"
OL_FORMULA = f"={{total_liabilities}} - {_FIN_LIABS}"

INCOME_ROWS = [
    Row("Revenue", "revenue"),
    Row("Cost of Goods Sold", "cogs"),
    Row("Gross Profit", "gross_profit", style="total"),
    BLANK,
    header("Operating Expenses"),
    Row("Sales, General, & Administrative", "sga"),
    Row("Research & Development", "rnd"),
    Row("Special Charges", "special_charges"),
    Row("Other Operating Expense", "other_opex"),
    Row("Operating Profit", "operating_income", style="total"),
    Row("Operating Margin", key="op_margin", kind="ratio", formula='=IFERROR({operating_income}/{revenue},"")'),
    Row("NOPAT", key="nopat", formula="={operating_income}*(1-{A:tax_rate})"),
    # Penman: RNOA on the average of beginning and ending NOA; meaningless when NOA <= 0 -> "n/m"
    Row("Average NOA (beginning and end of period)", key="avg_noa", formula="=AVERAGE({RBSP:noa},{RBS:noa})"),
    Row("RNOA (NOPAT / average NOA; n/m if NOA <= 0)", key="rnoa", kind="ratio",
        formula='=IF({avg_noa}="","",IF({avg_noa}>0,{nopat}/{avg_noa},"n/m"))'),
    BLANK,
    Row("Net Interest Income", "net_interest_income_normal"),
    Row("Other Income (Expense)", "other_nonoperating_income"),
    Row("Pre-Tax Profit", "pretax_income", style="total"),
    BLANK,
    Row("Income Tax", "income_tax"),
    Row("Net Income from Continuing Ops.", "net_income_continuing", style="total"),
    BLANK,
    Row("Net Income from Discontinued Ops.", "net_income_discontinued"),
    Row("Minority Interest", "income_allocated_to_minority_interest"),
    Row("Other Items", "other_income_statement_items"),
    Row("Net Income", "net_income", style="total"),
    BLANK,
    Row("Basic EPS", "eps_basic", kind="per_share"),
    Row("Diluted EPS", "eps_diluted", kind="per_share"),
    BLANK,
    Row("Basic Shares Outstanding", "shares_basic", kind="shares", flow=False),
    Row("Diluted Shares Outstanding", "shares_diluted", kind="shares", flow=False),
    BLANK,
    header("EBITDA"),
    Row("Operating Profit", key="ebitda_op", formula="={operating_income}"),
    Row("Plus: Depreciation & Amortization", key="ebitda_da", formula="={CF:cfo_da}"),
    Row("EBITDA", key="ebitda", formula="={ebitda_op}+{ebitda_da}", style="total"),
]

BALANCE_ROWS = [
    header("Assets"),
    Row("Cash and Equivalents", "cash_and_equiv"),
    Row("Short-Term Investments", "st_investments"),
    Row("Accounts Receivable", "receivables"),
    Row("Inventories", "inventories"),
    Row("Other Current Assets", "other_current_assets"),
    Row("Total Current Assets", "total_current_assets", style="total"),
    BLANK,
    Row("Property, Plant, & Equipment, Gross", "ppe_gross"),
    Row("Accumulated Depreciation", "accumulated_depreciation"),
    Row("Property, Plant, & Equipment, Net", "ppe_net"),
    Row("Goodwill", "goodwill"),
    Row("Other Intangible Assets", "intangible_assets"),
    Row("Equity & Other Investments", "equity_and_other_investments"),
    Row("Other Long-Term Assets", "other_lt_assets"),
    Row("Total Assets", "total_assets", style="total"),
    Row("Operating Assets", key="oa", formula=OA_FORMULA, style="total"),
    BLANK,
    header("Liabilities"),
    Row("Accounts Payable", "accounts_payable"),
    Row("Tax Payable", "tax_payable"),
    Row("Other Accrued Liabilities", "current_accrued_liabilities"),
    Row("Deferred Revenue", "current_deferred_revenue"),
    Row("Short-term Debt", "st_debt"),
    Row("Deferred Tax Liabilities", "current_deferred_tax_liability"),
    Row("Current Portion of Capital Leases", "current_capital_leases"),
    Row("Other Current Liabilities", "other_current_liabilities"),
    Row("Total Current Liabilities", "total_current_liabilities", style="total"),
    BLANK,
    Row("Long-term Debt", "lt_debt"),
    Row("Capital Lease Obligations", "noncurrent_capital_leases"),
    Row("Pension Liabilities", "pension_liabilities"),
    Row("Deferred Revenue (non-current)", "noncurrent_deferred_revenue"),
    Row("Other Long-Term Liabilities", "other_lt_liabilities"),
    Row("Total Liabilities", "total_liabilities", style="total"),
    Row("Operating Liabilities", key="ol", formula=OL_FORMULA, style="total"),
    Row("Net Operating Assets", key="noa", formula="={oa}-{ol}", style="total"),
    BLANK,
    header("Shareholders' Equity"),
    Row("Additional Paid-in Capital", "apic"),
    Row("Retained Earnings", "retained_earnings"),
    Row("Treasury Stock", "treasury_stock"),
    Row("Common Stock", "common_stock"),
    Row("Preferred Stock", "preferred_stock"),
    Row("Accumulated Other Comprehensive Income", "aoci"),
    Row("Minority Interest", "minority_interest_liability"),
    Row("Other Equity", "other_equity"),
    Row("Total Shareholders' Equity", "total_equity", style="total"),
    BLANK,
    Row("Liabilities & Shareholders' Equity", "total_liabilities_and_equity", style="total"),
    BLANK,
    Row("Common Shares Outstanding (End of Period)", "shares_eop", data="is", kind="shares", flow=False),
    BLANK,
    header("Invested Capital"),
    Row("Total Equity", key="ic_equity", formula="={total_equity}"),
    Row("Plus: Long-Term Debt", key="ic_ltd", formula="={lt_debt}+{noncurrent_capital_leases}"),
    Row("Plus: Short-Term Debt", key="ic_std", formula="={st_debt}"),
    Row("Plus: Minority Interest", key="ic_mi", formula="={minority_interest_liability}"),
    Row("Less: Cash & Equivalents", key="ic_cash", formula="={cash_and_equiv}"),
    Row("Net Invested Capital", key="ic_net", formula="={ic_equity}+{ic_ltd}+{ic_std}+{ic_mi}-{ic_cash}",
        style="total"),
]

CASH_FLOW_ROWS = [
    Row("Net Income", "cfo_net_income"),
    BLANK,
    Row("Depreciation, Depletion, & Amortization", "cfo_da"),
    Row("Change in Receivables", "cfo_receivables"),
    Row("Change in Inventory", "cfo_inventory"),
    Row("Change in Prepaid Assets", "cfo_prepaid_expenses"),
    Row("Change in Other Working Capital", "cfo_other_working_capital"),
    Row("Change in Working Capital (Total)", "cfo_change_in_working_capital"),
    Row("Change in Deferred Tax", "cfo_deferred_tax"),
    Row("Stock-Based Compensation", "cfo_stock_comp"),
    Row("Other Cash from Operations", "cfo_other_noncash_items"),
    Row("Net Operating Cash Flow", "cf_cfo", style="total"),
    BLANK,
    Row("Net Purchases of PP&E", "cfi_ppe_net"),
    Row("Net Cash From Acquisitions and Divestitures", "cfi_acquisitions_net"),
    Row("Net Purchases of Investments", "cfi_investment_net"),
    Row("Net Purchases of Intangible Assets", "cfi_intangibles_net"),
    Row("Other Cash from Investing", "cfi_other"),
    Row("Net Investing Cash Flow", "cf_cfi", style="total"),
    BLANK,
    Row("Net Issuance of Common Stock", "cff_common_stock_net"),
    Row("Net Issuance of Preferred Stock", "cff_pfd_net"),
    Row("Net Issuance of Debt", "cff_debt_net"),
    Row("Cash Paid for Dividends", "cff_dividend_paid"),
    Row("Other Cash from Financing", "cff_other"),
    Row("Net Financing Cash Flow", "cf_cff", style="total"),
    BLANK,
    header("Free Cash Flow"),
    Row("Cash from Operations", key="fcf_cfo", formula="={cf_cfo}"),
    # capex sign differs between data sources (EODHD stores it positive) -> always subtract |capex|
    Row("Less: Capital Expenditures", key="fcf_capex", formula="=ABS({cfi_ppe_net})"),
    Row("Free Cash Flow", key="fcf", formula="={fcf_cfo}-{fcf_capex}", style="total"),
]

_LESS = "Less: "
_BS_LABELS = {r.field: r.label for r in BALANCE_ROWS if r.field}

# Subtraction lines generated from the classification constants (one row per financial field).
_FA_ROWS = [Row(f"{_LESS}{FINANCIAL_CASH_SHARE:.0%} of Cash and Equivalents (financial)", key="fa_cash_and_equiv",
                formula=f"={FINANCIAL_CASH_SHARE}*{{BS:cash_and_equiv}}")] + [
    Row(f"{_LESS}{_BS_LABELS[f]}", key=f"fa_{f}", formula=f"={{BS:{f}}}") for f in FINANCIAL_ASSET_FIELDS]
_FL_ROWS = [Row(f"{_LESS}{_BS_LABELS[f]}", key=f"fl_{f}", formula=f"={{BS:{f}}}") for f in FINANCIAL_LIABILITY_FIELDS]
_FA_SUM = "+".join("{%s}" % r.key for r in _FA_ROWS)
_FL_SUM = "+".join("{%s}" % r.key for r in _FL_ROWS)

REFORMULATED_ROWS = [
    header("Operating assets (reported total minus financial assets)"),
    Row("Total Assets", key="ta", formula="={BS:total_assets}"),
    *_FA_ROWS,
    Row("Operating Assets", key="oa", formula=f"={{ta}}-({_FA_SUM})", style="total"),
    BLANK,
    header("Operating liabilities (reported total minus financial liabilities)"),
    Row("Total Liabilities", key="tl", formula="={BS:total_liabilities}"),
    *_FL_ROWS,
    Row("Operating Liabilities", key="ol", formula=f"={{tl}}-({_FL_SUM})", style="total"),
    BLANK,
    Row("Net Operating Assets (NOA)", key="noa", formula="={oa}-{ol}", style="total"),
    Row("NOA stored in DB", "net_operating_assets", key="noa_db", data="bs", style="check"),
    Row("Difference (should be 0)", key="noa_diff", formula="={noa}-{noa_db}", style="check"),
    BLANK,
    header("Operating assets by line item (info)"),
    Row(f"{1 - FINANCIAL_CASH_SHARE:.0%} of Cash and Equivalents (operating)", key="oa_cash",
        formula=f"={round(1 - FINANCIAL_CASH_SHARE, 10)}*{{BS:cash_and_equiv}}"),
    Row("Accounts Receivable", key="oa_rec", formula="={BS:receivables}"),
    Row("Inventories", key="oa_inv", formula="={BS:inventories}"),
    Row("Other Current Assets", key="oa_oca", formula="={BS:other_current_assets}"),
    Row("Property, Plant, & Equipment, Net", key="oa_ppe", formula="={BS:ppe_net}"),
    Row("Goodwill", key="oa_gw", formula="={BS:goodwill}"),
    Row("Other Intangible Assets", key="oa_int", formula="={BS:intangible_assets}"),
    Row("Other Long-Term Assets", key="oa_olta", formula="={BS:other_lt_assets}"),
    Row("Unallocated (Operating Assets - line items)", key="oa_gap",
        formula="={oa}-({oa_cash}+{oa_rec}+{oa_inv}+{oa_oca}+{oa_ppe}+{oa_gw}+{oa_int}+{oa_olta})",
        style="check"),
    BLANK,
    header("Operating liabilities by line item (info)"),
    Row("Accounts Payable", key="ol_ap", formula="={BS:accounts_payable}"),
    Row("Tax Payable", key="ol_tax", formula="={BS:tax_payable}"),
    Row("Other Accrued Liabilities", key="ol_acc", formula="={BS:current_accrued_liabilities}"),
    Row("Deferred Revenue", key="ol_dr", formula="={BS:current_deferred_revenue}"),
    Row("Deferred Tax Liabilities", key="ol_dtl", formula="={BS:current_deferred_tax_liability}"),
    Row("Other Current Liabilities", key="ol_ocl", formula="={BS:other_current_liabilities}"),
    Row("Deferred Revenue (non-current)", key="ol_ncdr", formula="={BS:noncurrent_deferred_revenue}"),
    Row("Other Long-Term Liabilities", key="ol_oltl", formula="={BS:other_lt_liabilities}"),
    Row("Unallocated (Operating Liabilities - line items)", key="ol_gap",
        formula="={ol}-({ol_ap}+{ol_tax}+{ol_acc}+{ol_dr}+{ol_dtl}+{ol_ocl}+{ol_ncdr}+{ol_oltl})",
        style="check"),
    BLANK,
    header("Financing side"),
    Row("Financial Assets", key="fa", formula=f"={_FA_SUM}"),
    Row("Financial Liabilities (debt, leases, pension)", key="fl", formula=f"={_FL_SUM}"),
    Row("Preferred Stock (treated as debt)", key="pref", formula="={BS:preferred_stock}"),
    Row("Net Financial Debt", key="nd", formula="={fl}+{pref}-{fa}", style="total"),
    Row("Minority Interest", key="mi", formula="={BS:minority_interest_liability}"),
    Row("Common Shareholders' Equity (NOA - ND - MI)", key="cse", formula="={noa}-{nd}-{mi}", style="total"),
    BLANK,
    header("Checks"),
    Row("Total Shareholders' Equity (reported)", key="te", formula="={BS:total_equity}"),
    Row("Balance gap (Total Assets - Total Liabilities - Total Equity)", key="bs_gap",
        formula="={ta}-{tl}-{te}", style="check"),
]
