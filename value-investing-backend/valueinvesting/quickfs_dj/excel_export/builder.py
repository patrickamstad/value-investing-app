"""
Builds the per-company Excel workbook (template: "Copy of Travelzoo (TZOO_US).xlsx").

Pure Python + openpyxl: the input is an ExportData (raw DB rows as dicts), so the builder can be
unit-tested without a database. Loading from the DB happens in data.py.

Workflow: every sheet is first *planned* (row/column positions), so formulas can reference cells
in other sheets regardless of write order; then all sheets are written.
"""
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter, quote_sheetname

from . import layout as L
from .classification import FINANCIAL_CASH_SHARE
from .penman_sheet import write_penman
from .periods import annual_label, ttm_rows, ttm_value

XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

TITLE_ROW, SUBTITLE_ROW, HEADER_ROW, FIRST_DATA_ROW = 1, 2, 3, 5


@dataclass(frozen=True)
class CompanyInfo:
    qfs_symbol: str
    name: str
    currency: str | None            # trading currency
    last_close_price: float | None


@dataclass(frozen=True)
class ExportOptions:
    ttm: bool = True
    currency: str = "reporting"     # reporting | trading
    units: str = "millions"         # millions | raw
    include_sources: bool = True
    tax_rate: float = 0.25          # Assumptions sheet: NOPAT = Operating Profit * (1 - tax rate)
    wacc: float = 0.10              # Assumptions sheet: cost of capital r (Penman sheet)
    terminal_growth: float = 0.0    # Assumptions sheet: growth g of residual earnings (Penman sheet)
    # Penman cases edited on the Analysis page: {"approach": str, "revenue": [bear, base, bull],
    # "op_margin": [...], "noa": [...], "book_value": [...]}; money in trading currency, raw units.
    # None -> the sheet uses the app's default formulas.
    cases: dict | None = None


@dataclass
class ExportData:
    company: CompanyInfo
    reporting_currency: str | None
    fx_rate: float                  # trading-currency units per reporting-currency unit
    # alias (see layout.DB_TABLES) -> rows newest first, each a dict incl. period_end_date
    tables: dict[str, list[dict]] = field(default_factory=dict)
    # latest quickfs_dj_valuation row (penman_g, penman_g_ttm, valuation_date, ...), shown for comparison
    valuation: dict | None = None


# ----------------------------------------------------------------------------------------------
# Planning
# ----------------------------------------------------------------------------------------------
@dataclass
class Column:
    id: str                                   # period key, unique within a sheet
    header: object                            # str or date
    data: dict[str, dict | None]              # data alias -> raw DB row for this period
    refs: dict[str, tuple[str, str]]          # cross-sheet alias -> (sheet name, column id)
    interim: dict[str, list[dict]] | None = None  # TTM column: data alias -> interim rows


@dataclass
class SheetPlan:
    name: str
    title: str
    subtitle: str
    rows: list[L.Row]
    columns: list[Column]
    source_tables: dict[str, str]             # data alias -> table name shown in the Source column
    default_alias: str
    sources: bool
    row_of: dict[str, int] = field(default_factory=dict)
    col_of: dict[str, int] = field(default_factory=dict)

    def __post_init__(self):
        for i, row in enumerate(self.rows):
            if row.ref_key:
                self.row_of[row.ref_key] = FIRST_DATA_ROW + i
        first_col = 3 if self.sources else 2
        for j, col in enumerate(self.columns):
            self.col_of[col.id] = first_col + j

    def label_of(self, key):
        return next(r.label for r in self.rows if r.ref_key == key)


def _by_date(rows):
    return {r["period_end_date"]: r for r in rows}


def _year_before(d: date, candidates) -> date | None:
    """The candidate period end about one year before d (330-400 days), else None."""
    return next((c for c in candidates if 330 <= (d - c).days <= 400), None)


def _plan(data: ExportData, opt: ExportOptions) -> list[SheetPlan]:
    t = data.tables
    is_a, bs_a, cf_a = t.get("is", []), t.get("bs", []), t.get("cf", [])
    is_q, bs_q, cf_q = t.get("is_q", []), t.get("bs_q", []), t.get("cf_q", [])
    is_a_by, is_q_by = _by_date(is_a), _by_date(is_q)

    latest_q = bs_q[0] if bs_q else None
    latest_id = latest_q["period_end_date"].isoformat() if latest_q else None
    is_ttm = ttm_rows(is_q) if opt.ttm else None
    cf_ttm = ttm_rows(cf_q) if opt.ttm else None
    show_latest_q = opt.ttm and latest_q is not None

    ccy = data.reporting_currency if opt.currency == "reporting" else data.company.currency
    unit = "millions" if opt.units == "millions" else "units"
    base_subtitle = f"{ccy or ''} {unit} ({opt.currency} currency)".strip()

    def ttm_header(rows):
        return f"TTM ({rows[0]['period_end_date'].isoformat()})"

    def ttm_note(rows, table):
        n = len(rows)
        return f" · TTM = sum of last {n} interim periods of {table} (share counts: latest)"

    # --- Income statement: [TTM] + annual
    # RBSP = NOA one year earlier (beginning of period) for RNOA on average NOA
    bs_a_dates = [r["period_end_date"] for r in bs_a]
    is_cols = []
    if is_ttm:
        refs = {"RBS": (L.REFORMULATED, "LATEST")} if show_latest_q else {}
        if cf_ttm:
            refs["CF"] = (L.CASH_FLOW, "TTM")
        if show_latest_q:
            latest_d = latest_q["period_end_date"]
            prior_q = _year_before(latest_d, [r["period_end_date"] for r in bs_q])
            prior_a = _year_before(latest_d, bs_a_dates)
            if prior_q:
                refs["RBSP"] = (L.BALANCE_Q, prior_q.isoformat())
            elif prior_a:
                refs["RBSP"] = (L.BALANCE, prior_a.isoformat())
        is_cols.append(Column("TTM", ttm_header(is_ttm), {}, refs, interim={"is": is_ttm}))
    for r in is_a:
        d = r["period_end_date"]
        refs = {"CF": (L.CASH_FLOW, d.isoformat()), "RBS": (L.REFORMULATED, d.isoformat())}
        prior = _year_before(d, bs_a_dates)
        if prior:
            refs["RBSP"] = (L.REFORMULATED, prior.isoformat())
        is_cols.append(Column(d.isoformat(), annual_label(d), {"is": r}, refs))

    # --- Cash flow: [TTM] + annual
    cf_cols = []
    if cf_ttm:
        cf_cols.append(Column("TTM", ttm_header(cf_ttm), {}, {}, interim={"cf": cf_ttm}))
    for r in cf_a:
        d = r["period_end_date"]
        cf_cols.append(Column(d.isoformat(), annual_label(d), {"cf": r}, {}))

    # --- Balance sheets
    bs_cols = [Column(r["period_end_date"].isoformat(), annual_label(r["period_end_date"]),
                      {"bs": r, "is": is_a_by.get(r["period_end_date"])}, {}) for r in bs_a]
    bsq_cols = [Column(r["period_end_date"].isoformat(), r["period_end_date"],
                       {"bs": r, "is": is_q_by.get(r["period_end_date"])}, {}) for r in bs_q]

    # --- Reformulated: [latest quarter] + annual, referencing the balance sheet sheets
    rbs_cols = []
    if show_latest_q:
        rbs_cols.append(Column("LATEST", f"Latest Q ({latest_id})", {"bs": latest_q},
                               {"BS": (L.BALANCE_Q, latest_id)}))
    for r in bs_a:
        d = r["period_end_date"].isoformat()
        rbs_cols.append(Column(d, annual_label(r["period_end_date"]), {"bs": r}, {"BS": (L.BALANCE, d)}))

    s = opt.include_sources
    T = L.DB_TABLES
    return [
        SheetPlan(L.INCOME, "Income Statement",
                  base_subtitle + (ttm_note(is_ttm, T["is_q"]) if is_ttm else ""),
                  L.INCOME_ROWS, is_cols, {"is": T["is"]}, "is", s),
        SheetPlan(L.BALANCE, "Balance Sheet", base_subtitle,
                  L.BALANCE_ROWS, bs_cols, {"bs": T["bs"], "is": T["is"]}, "bs", s),
        SheetPlan(L.REFORMULATED, "Reformulated Balance Sheet",
                  base_subtitle + f" · operating = reported totals minus financial items "
                                  f"({FINANCIAL_CASH_SHARE:.0%} of cash is financial)",
                  L.REFORMULATED_ROWS, rbs_cols,
                  {"bs": f"{T['bs']} (latest quarter: {T['bs_q']})" if show_latest_q else T["bs"]}, "bs", s),
        SheetPlan(L.CASH_FLOW, "Cash Flow Statement",
                  base_subtitle + (ttm_note(cf_ttm, T["cf_q"]) if cf_ttm else ""),
                  L.CASH_FLOW_ROWS, cf_cols, {"cf": T["cf"]}, "cf", s),
        SheetPlan(L.BALANCE_Q, "Balance Sheet (Quarterly)", base_subtitle,
                  L.BALANCE_ROWS, bsq_cols, {"bs": T["bs_q"], "is": T["is_q"]}, "bs", s),
    ]


# ----------------------------------------------------------------------------------------------
# Values & formulas
# ----------------------------------------------------------------------------------------------
def _factor(kind: str, data: ExportData, opt: ExportOptions) -> float:
    fx = data.fx_rate if opt.currency == "trading" else 1.0
    unit = 1e-6 if opt.units == "millions" else 1.0
    return {"money": fx * unit, "per_share": fx, "shares": unit}.get(kind, 1.0)


def _value(row: L.Row, col: Column, plan: SheetPlan, data: ExportData, opt: ExportOptions):
    alias = row.data or plan.default_alias
    if col.interim is not None:
        rows = col.interim.get(alias)
        raw = ttm_value(rows, row.field, row.flow) if rows else None
    else:
        src = col.data.get(alias)
        raw = src.get(row.field) if src else None
    return None if raw is None else raw * _factor(row.kind, data, opt)


_PLACEHOLDER = re.compile(r"\{(?:([A-Z]+):)?([a-z_0-9]+)\}")


def _formula(row: L.Row, col: Column, plan: SheetPlan, plans: dict[str, SheetPlan]) -> str | None:
    """Resolve placeholders to cell references; None if a referenced cell does not exist."""
    missing = False

    def repl(m):
        nonlocal missing
        alias, key = m.group(1), m.group(2)
        if alias == "A":
            return f"{quote_sheetname(L.ASSUMPTIONS)}!{L.ASSUMPTION_CELLS[key][0]}"
        if alias is None:
            target, col_id, prefix = plan, col.id, ""
        else:
            if alias not in col.refs:
                missing = True
                return "0"
            sheet_name, col_id = col.refs[alias]
            target = plans.get(sheet_name)
            prefix = quote_sheetname(sheet_name) + "!" if target else ""
        if target is None or key not in target.row_of or col_id not in target.col_of:
            missing = True
            return "0"
        return f"{prefix}{get_column_letter(target.col_of[col_id])}{target.row_of[key]}"

    out = _PLACEHOLDER.sub(repl, row.formula)
    return None if missing else out


def _formula_in_words(row: L.Row, plan: SheetPlan, plans: dict[str, SheetPlan]) -> str:
    def repl(m):
        alias, key = m.group(1), m.group(2)
        if alias is None:
            return plan.label_of(key)
        if alias == "A":
            return f"{L.ASSUMPTIONS}: {L.ASSUMPTION_CELLS[key][1]}"
        sheet = {"BS": L.BALANCE, "CF": L.CASH_FLOW, "RBS": L.REFORMULATED, "RBSP": L.REFORMULATED}[alias]
        target = plans.get(sheet)
        label = target.label_of(key) if target else key
        if alias == "RBSP":
            return f"{label} one year earlier"
        if alias == "BS" and plan.name == L.REFORMULATED:
            return f"Balance Sheet: {label}"
        return f"{sheet}: {label}"

    # Never start with "=": Excel would parse the description itself as a formula.
    return "Formula: " + _PLACEHOLDER.sub(repl, row.formula).lstrip("=")


# ----------------------------------------------------------------------------------------------
# Writing
# ----------------------------------------------------------------------------------------------
_GREY = Font(italic=True, color="808080")
_BOLD = Font(bold=True)
_TOTAL_BORDER = Border(top=Side(style="thin"))
_CHECK_FONT = Font(italic=True, color="7F6000")
_HEADER_FILL = PatternFill("solid", fgColor="F2F2F2")


def _number_format(kind: str, opt: ExportOptions) -> str:
    if kind == "ratio":
        return "0.0%"
    if kind == "per_share":
        return "0.00"
    return "#,##0.0_);[Red](#,##0.0)" if opt.units == "millions" else "#,##0_);[Red](#,##0)"


def _write_sheet(ws, plan: SheetPlan, plans, data: ExportData, opt: ExportOptions):
    ws["A1"] = plan.title
    ws["A1"].font = Font(bold=True, size=14)
    ws.cell(SUBTITLE_ROW, 1, plan.subtitle).font = _GREY
    if plan.sources:
        ws.cell(HEADER_ROW, 2, "Source (DB field / formula)").font = _GREY
    for col in plan.columns:
        c = ws.cell(HEADER_ROW, plan.col_of[col.id], col.header)
        c.font, c.fill = _BOLD, _HEADER_FILL
        if isinstance(col.header, date):
            c.number_format = "yyyy-mm-dd"

    for i, row in enumerate(plan.rows):
        if row.style == "blank":
            continue
        r = FIRST_DATA_ROW + i   # same position rule as SheetPlan.row_of
        label = ws.cell(r, 1, row.label)
        if row.style in ("header", "total"):
            label.font = _BOLD
        elif row.style == "check":
            label.font = _CHECK_FONT
        if row.style == "header":
            continue

        if plan.sources:
            if row.formula:
                src = _formula_in_words(row, plan, plans)
            else:
                src = f"{plan.source_tables.get(row.data or plan.default_alias, '')}.{row.field}"
            ws.cell(r, 2, src).font = _GREY

        fmt = _number_format(row.kind, opt)
        for col in plan.columns:
            value = _formula(row, col, plan, plans) if row.formula else _value(row, col, plan, data, opt)
            cell = ws.cell(r, plan.col_of[col.id], value)
            cell.number_format = fmt
            if row.style == "total":
                cell.font, cell.border = _BOLD, _TOTAL_BORDER
            elif row.style == "check":
                cell.font = _CHECK_FONT
        if row.style == "total":
            label.border = _TOTAL_BORDER

    ws.column_dimensions["A"].width = 48
    if plan.sources:
        ws.column_dimensions["B"].width = 60
    for col in plan.columns:
        ws.column_dimensions[get_column_letter(plan.col_of[col.id])].width = 14
    first_value_col = 3 if plan.sources else 2
    ws.freeze_panes = ws.cell(HEADER_ROW + 1, first_value_col)


def _write_overview(ws, data: ExportData, opt: ExportOptions, plans: dict[str, SheetPlan]):
    """Enterprise value in trading currency, raw units, built from the latest balance sheet cells."""
    c = data.company
    ws["B1"] = f"{c.name} ({c.qfs_symbol})"
    ws["B1"].font = Font(bold=True, size=14)
    src_col = 4
    if opt.include_sources:
        ws.cell(2, src_col, "Source").font = _GREY

    # Latest balance sheet column: quarterly if available, otherwise latest annual.
    bs_plan = plans[L.BALANCE_Q] if plans[L.BALANCE_Q].columns else plans[L.BALANCE]
    bs_col = bs_plan.columns[0] if bs_plan.columns else None

    def bs_ref(key):
        if bs_col is None:
            return None
        return f"{quote_sheetname(bs_plan.name)}!{get_column_letter(bs_plan.col_of[bs_col.id])}{bs_plan.row_of[key]}"

    unit_mult = 1e6 if opt.units == "millions" else 1
    fx_to_trading = data.fx_rate if opt.currency == "reporting" else 1.0
    period = bs_col.header if bs_col else None
    period_txt = period.isoformat() if isinstance(period, date) else period

    def ref_or_none(key, factor_cells):
        ref = bs_ref(key)
        return f"={ref}*{factor_cells}" if ref else None

    rows = [  # (label, value, source, number format, bold)
        ("Enterprise Value", None, None, None, True),
        ("Stock Price", c.last_close_price, "quickfs_dj_tradedcompanies.last_close_price", "0.00", False),
        ("Shares Outstanding (End of Period)", ref_or_none("shares_eop", "$C$15"),
         f"{bs_plan.name} {period_txt}: Common Shares Outstanding", "#,##0", False),
        ("Market Capitalization", "=C4*C5", "Stock Price × Shares Outstanding", "#,##0", False),
        ("Plus: Total LT Debt", ref_or_none("lt_debt", "$C$15*$C$16"),
         f"{bs_plan.name} {period_txt}: Long-term Debt", "#,##0", False),
        ("Less: Cash & Equivalents", ref_or_none("cash_and_equiv", "$C$15*$C$16"),
         f"{bs_plan.name} {period_txt}: Cash and Equivalents", "#,##0", False),
        ("Enterprise Value", "=C6+C7-C8", "Market Cap + LT Debt - Cash", "#,##0", True),
        ("EV Per Share", '=IFERROR(C9/C5,"")', "Enterprise Value / Shares Outstanding", "0.00", False),
        (None, None, None, None, False),
        ("Info", None, None, None, True),
        ("Trading Currency", c.currency, "quickfs_dj_tradedcompanies.currency", None, False),
        ("Reporting Currency", data.reporting_currency, "quickfs_dj_incomestatementannual.reporting_currency",
         None, False),
        ("Statement unit multiplier (to raw units)", unit_mult, f"statements are in {opt.units}", "#,##0", False),
        (f"FX rate statements → trading currency ({opt.currency} → {c.currency})", fx_to_trading,
         "quickfs_dj_fxrate.rate" if opt.currency == "reporting" else "statements already in trading currency",
         "0.0000", False),
        ("Exported at (UTC)", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"), None, None, False),
    ]
    # the Penman sheet references these cells (layout.OVERVIEW_CELLS)
    assert rows[1][0] == "Stock Price" and rows[12][0].startswith("Statement unit") and rows[13][0].startswith("FX")
    for i, (label, value, source, fmt, bold) in enumerate(rows, start=3):
        if label is None:
            continue
        lc = ws.cell(i, 2, label)
        if bold:
            lc.font = _BOLD
        vc = ws.cell(i, 3, value)
        if fmt:
            vc.number_format = fmt
        if opt.include_sources and source:
            ws.cell(i, src_col, source).font = _GREY
    ws.column_dimensions["B"].width = 52
    ws.column_dimensions["C"].width = 18
    ws.column_dimensions["D"].width = 60


_INPUT_FONT = Font(color="0000FF", bold=True)          # blue = editable input (banking convention)
_INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")


def _write_assumptions(ws, opt: ExportOptions):
    ws["A1"] = "Assumptions"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = "Blue cells are inputs: change them and all formulas in the workbook update."
    ws["A2"].font = _GREY

    ws["A4"] = "Inputs"
    ws["A4"].font = _BOLD
    inputs = [
        ("tax_rate", opt.tax_rate, "NOPAT = Operating Profit × (1 − Tax Rate): Income Statement (NOPAT, RNOA) and Penman"),
        ("wacc", opt.wacc, "Cost of capital r: Penman valuation and implied growth"),
        ("terminal_growth", opt.terminal_growth, "Growth g of residual earnings after year 1: Penman valuation"),
    ]
    for key, value, note in inputs:
        cell_ref, label = L.ASSUMPTION_CELLS[key]
        row = int(cell_ref.split("$")[-1])
        ws.cell(row, 1, label)
        c = ws.cell(row, 2, value)
        c.number_format, c.font, c.fill = "0.0%", _INPUT_FONT, _INPUT_FILL
        ws.cell(row, 3, note).font = _GREY

    ws["A9"] = "Fixed (DB classification, for information only)"
    ws["A9"].font = _BOLD
    ws["A10"] = "Financial share of cash"
    ws["B10"] = FINANCIAL_CASH_SHARE
    ws["B10"].number_format = "0%"
    ws["C10"] = ("Reformulated Balance Sheet / NOA stored in DB: "
                 "migrations/quickfs_database/migrate_op_assets_and_liabilities.py")
    ws["C10"].font = _GREY

    ws.column_dimensions["A"].width = 40
    ws.column_dimensions["B"].width = 12
    ws.column_dimensions["C"].width = 90


def build_workbook(data: ExportData, opt: ExportOptions | None = None) -> bytes:
    opt = opt or ExportOptions()
    plans_list = _plan(data, opt)
    plans = {p.name: p for p in plans_list}

    wb = Workbook()
    _write_overview(wb.active, data, opt, plans)
    wb.active.title = L.OVERVIEW
    _write_assumptions(wb.create_sheet(L.ASSUMPTIONS), opt)
    write_penman(wb.create_sheet(L.PENMAN), data, opt, plans)
    for plan in plans_list:
        _write_sheet(wb.create_sheet(plan.name), plan, plans, data, opt)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_filename(company: CompanyInfo) -> str:
    # Strip characters that are invalid in filenames; header encoding is done by the view.
    safe_name = "".join(ch for ch in company.name if ch not in '"\\/:*?<>|').strip()
    return f"{safe_name} ({company.qfs_symbol}).xlsx"
