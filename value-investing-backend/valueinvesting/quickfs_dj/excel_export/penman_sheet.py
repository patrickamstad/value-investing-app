"""
"Penman" sheet: residual earnings valuation (Penman, Financial Statement Analysis) with live formulas.

    RE   = NOPAT - r * NOA_0
    V0   = B0 + RE / (1 + r) + RE / ((1 + r)(r - g))
    g*   = r - RE / X ,  X = (1 + r)(P0 - B0) - RE      (market-implied growth, defined only if RE / X > 0)

Mirrors the app:
  - BEAR / BASE / BULL cases = defaults of the Analysis page (screener/views.py, valuationDefaults):
    revenue and operating margin: bear = 70% x average, base = average, bull = max of the last
    CASE_YEARS fiscal years; NOA_0 and B0 = latest balance sheet.
  - Market-implied growth "Hist. (3y avg)" and "TTM" = the two variants stored in quickfs_dj_valuation
    (migrate_valuation_data.equity_val_penman / _ttm): EBIT = avg revenue x avg margin of HIST_YEARS
    fiscal years, or operating income of the last 12 months.
The cases table shows the historical actuals of the last CASE_YEARS fiscal years and TTM next to the cases
(revenue, margin, NOPAT, RNOA and RE on the NOA / book value at the beginning of each period), and its notes say
where each case value comes from (app default rule, or edited by hand on the Analysis page).
All inputs come from the Assumptions sheet (tax, r, g) and the statement sheets, so the sheet recalculates
when they change. Amounts are in statement units; per-share values and the price in trading currency.
"""
from pathlib import Path

from openpyxl.styles import Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter, quote_sheetname

from . import layout as L
from .classification import FINANCIAL_CASH_SHARE

CASE_YEARS = 5      # screener/views.py: years=5 for the valuation defaults
HIST_YEARS = 3      # migrate_valuation_data.equity_val_penman: nr_years_avg_rev / _op_margin = 3
BEAR_FACTOR = 0.7   # screener/views.py: bear_rev = 0.7 * base_rev, bear_op_margin = 0.7 * base_op_margin

ASSETS = Path(__file__).parent / "assets"
IMAGE_SCALE = 0.75

_BOLD = Font(bold=True)
_TITLE = Font(bold=True, size=14)
_GREY = Font(italic=True, color="808080")
_INPUT_FONT = Font(color="0000FF", bold=True)
_INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")
_HEADER_FILL = PatternFill("solid", fgColor="F2F2F2")
_TOTAL_BORDER = Border(top=Side(style="thin"))
_RESULT_FILL = PatternFill("solid", fgColor="E2EFDA")

MONEY = "#,##0.0_);[Red](#,##0.0)"
MONEY_RAW = "#,##0_);[Red](#,##0)"
PCT = "0.0%"
PRICE = "0.00"

CASES = ["BEAR", "BASE", "BULL"]
VALUE_COLS = ["B", "C", "D"]
_HIST_FILL = PatternFill("solid", fgColor="DDEBF7")
_CASE_BORDER = Border(left=Side(style="medium"))


def _ref(plan, key, col_id, absolute=True):
    """'Sheet'!$C$12 for row `key` / column `col_id` of a planned sheet, None if it does not exist."""
    if plan is None or key not in plan.row_of or col_id not in plan.col_of:
        return None
    col = get_column_letter(plan.col_of[col_id])
    row = plan.row_of[key]
    cell = f"${col}${row}" if absolute else f"{col}{row}"
    return f"{quote_sheetname(plan.name)}!{cell}"


def _range(plan, key, col_ids):
    """'Sheet'!$C$12:$G$12 over consecutive columns."""
    if not col_ids or key not in plan.row_of:
        return None
    cols = sorted(plan.col_of[c] for c in col_ids)
    row = plan.row_of[key]
    return (f"{quote_sheetname(plan.name)}!${get_column_letter(cols[0])}${row}"
            f":${get_column_letter(cols[-1])}${row}")


def _insert_image(ws, filename, anchor_row):
    """Formula image at column A; returns the number of rows it covers (0 if it could not be added)."""
    try:
        from openpyxl.drawing.image import Image  # needs Pillow
        img = Image(str(ASSETS / filename))
    except Exception:  # Pillow missing or file unreadable -> the text formulas below still explain the model
        return 0
    img.width, img.height = img.width * IMAGE_SCALE, img.height * IMAGE_SCALE
    ws.add_image(img, f"A{anchor_row}")
    return int(img.height / 20) + 2   # default row height = 20 px


def _span(plan, col_ids):
    """'2021-12 to 2025-12' for the headers of these columns."""
    heads = [c.header for c in plan.columns if c.id in col_ids]
    fmt = [h.isoformat() if hasattr(h, "isoformat") else str(h) for h in heads]
    return f"{fmt[-1]} to {fmt[0]}" if len(fmt) > 1 else (fmt[0] if fmt else "")


def _app_defaults(is_rows, bal_row, fx_rate):
    """The app's default cases (trading currency, raw units) to tell defaults from hand-edited app values.
    Mirrors screener/views.py: margins rounded to 3 decimals (0.1 pp) per year, then the average / max rounded,
    bear = round(0.7 x rounded base); NOA_0 and B0 = latest balance sheet (latest quarter if there is one)."""
    rev = [r["revenue"] for r in is_rows if r.get("revenue")]
    mrg = [round(r["operating_income"] / r["revenue"], 3) for r in is_rows
           if r.get("revenue") and r.get("operating_income") is not None]
    out = {}
    if rev and fx_rate:
        avg = sum(rev) / len(rev) * fx_rate
        out["revenue"] = [BEAR_FACTOR * avg, avg, max(rev) * fx_rate]
    if mrg:
        base = round(sum(mrg) / len(mrg), 3)
        out["op_margin"] = [round(BEAR_FACTOR * base, 3), base, round(max(mrg), 3)]
    for name, field in (("noa", "net_operating_assets"), ("book_value", "total_equity")):
        if bal_row and bal_row.get(field) is not None and fx_rate:
            out[name] = [bal_row[field] * fx_rate] * 3
    return out


def _matches_default(name, value, expected):
    if name == "op_margin":     # app margins are rounded to 0.1 pp (half-way cases may round either way)
        return abs(value - expected) <= 0.0011
    return abs(value - expected) <= 0.005 * max(abs(expected), 1e-9)


class _Writer:
    def __init__(self, ws, opt, note_col):
        self.ws, self.r, self.note_col = ws, 1, note_col
        self.money = MONEY if opt.units == "millions" else MONEY_RAW
        self.case_cols = VALUE_COLS

    def skip(self, n=1):
        self.r += n

    def section(self, title, headers=None, cols=VALUE_COLS, fills=None):
        c = self.ws.cell(self.r, 1, title)
        c.font = _BOLD
        for i, (col, h) in enumerate(zip(cols, headers or [])):
            hc = self.ws[f"{col}{self.r}"]
            hc.value, hc.font, hc.fill = h, _BOLD, (fills[i] if fills else _HEADER_FILL)
            if col == self.case_cols[0] and cols is not VALUE_COLS:
                hc.border = _CASE_BORDER
        self.r += 1

    def row(self, label, values, fmt, note=None, style=None, cols=VALUE_COLS, hist=()):
        """Writes label + values (in `cols`) + note; returns the absolute refs of the value cells.
        Columns in `hist` are historical actuals: plain style, never input-coloured."""
        self.ws.cell(self.r, 1, label)
        refs = []
        for col, value in zip(cols, values):
            c = self.ws[f"{col}{self.r}"]
            c.value, c.number_format = value, fmt
            if col in hist:
                if style in ("total", "result"):
                    c.font = _BOLD
            elif style == "input":
                c.font, c.fill = _INPUT_FONT, _INPUT_FILL
            elif style == "total":
                c.font, c.border = _BOLD, _TOTAL_BORDER
            elif style == "result":
                c.font, c.fill = _BOLD, _RESULT_FILL
            if col == self.case_cols[0] and cols is not VALUE_COLS:   # separates history from cases
                c.border = Border(left=_CASE_BORDER.left, top=c.border.top)
            refs.append(f"${col}${self.r}")
        if style in ("total", "result"):
            self.ws.cell(self.r, 1).font = _BOLD
        if note:
            self.ws.cell(self.r, self.note_col, note).font = _GREY
        self.r += 1
        return refs


def write_penman(ws, data, opt, plans):
    is_plan, rbs_plan = plans[L.INCOME], plans[L.REFORMULATED]
    annual_ids = [c.id for c in is_plan.columns if c.id != "TTM"]
    # valuation cases table: historical actuals (oldest -> newest, then TTM) | BEAR BASE BULL | note
    hist_ids = list(reversed(annual_ids[:CASE_YEARS])) + (["TTM"] if "TTM" in is_plan.col_of else [])
    hist_cols = [get_column_letter(2 + i) for i in range(len(hist_ids))]
    case_cols = [get_column_letter(2 + len(hist_ids) + i) for i in range(3)]
    w = _Writer(ws, opt, note_col=3 + len(hist_ids) + 2)
    w.case_cols = case_cols
    bsq_plan, bs_plan = plans[L.BALANCE_Q], plans[L.BALANCE]
    company = data.company
    ccy = data.reporting_currency if opt.currency == "reporting" else company.currency
    unit = "millions" if opt.units == "millions" else "units"

    ws.cell(1, 1, f"Penman Residual Earnings Valuation · {company.name} ({company.qfs_symbol})").font = _TITLE
    ws.cell(2, 1, f"Amounts in {ccy or ''} {unit} (statement currency); share price and value per share in "
                  f"{company.currency or 'trading currency'}. Inputs: Assumptions sheet and the yellow cells "
                  f"below (app cases or default formulas, overwrite to change a case).").font = _GREY
    w.r = 4

    if not annual_ids:
        ws.cell(w.r, 1, "No annual income statements available: valuation not possible.").font = _GREY
        return

    # --- model
    w.section("Model")
    w.skip(_insert_image(ws, "penman_valuation.png", w.r))
    w.row("Residual earnings", [], None,
          note="RE = NOPAT − r · NOA_0 = (RNOA − r) · NOA_0: profit above the required return on net operating assets")
    w.row("Value", [], None,
          note="V0 = B0 + RE / (1 + r) + RE / ((1 + r)(r − g)): book value + PV of RE in year 1 + PV of the "
               "continuing value (RE growing at g)")
    w.skip()

    # --- inputs
    a = {k: f"{quote_sheetname(L.ASSUMPTIONS)}!{v[0]}" for k, v in L.ASSUMPTION_CELLS.items()}
    ov = {k: f"{quote_sheetname(L.OVERVIEW)}!{v}" for k, v in L.OVERVIEW_CELLS.items()}
    latest_rbs = rbs_plan.columns[0] if rbs_plan.columns else None
    bal_plan = bsq_plan if bsq_plan.columns else bs_plan
    latest_bal = bal_plan.columns[0] if bal_plan.columns else None
    shares_col = "TTM" if "TTM" in is_plan.col_of else annual_ids[0]

    def hdr(col):
        h = col.header if col else None
        return h.isoformat() if hasattr(h, "isoformat") else h

    w.section("Inputs")
    r_, = w.row("WACC (r)", [f"={a['wacc']}"], PCT, note="Assumptions sheet")
    g_, = w.row("Terminal growth (g)", [f"={a['terminal_growth']}"], PCT, note="Assumptions sheet")
    t_, = w.row("Tax rate", [f"={a['tax_rate']}"], PCT, note="Assumptions sheet")
    noa_ref = _ref(rbs_plan, "noa", latest_rbs.id) if latest_rbs else None
    noa_, = w.row("NOA_0 (latest)", [f"={noa_ref}" if noa_ref else None], w.money,
                  note=f"Reformulated Balance Sheet, {hdr(latest_rbs)}: Net Operating Assets")
    b0_ref = _ref(bal_plan, "total_equity", latest_bal.id) if latest_bal else None
    b0_, = w.row("B0 book value of equity (latest)", [f"={b0_ref}" if b0_ref else None], w.money,
                 note=f"{bal_plan.name} {hdr(latest_bal)}: Total Shareholders' Equity")
    sh_ref = _ref(is_plan, "shares_diluted", shares_col)
    sh_, = w.row("Diluted shares (latest)", [f"={sh_ref}" if sh_ref else None],
                 "#,##0.00" if opt.units == "millions" else "#,##0",
                 note=f"Income Statement {shares_col}: Diluted Shares Outstanding")
    px_, = w.row("Share price", [f"={ov['price']}"], PRICE, note="Overview: Stock Price (trading currency)")
    fx = ov["fx"]
    mc_, = w.row("P0 market cap (statement currency)", [f'=IFERROR({px_}*{sh_}/{fx},"")'], w.money,
                 note="Share price × diluted shares, converted with the Overview FX rate")
    w.skip()

    def implied_g_rows(re_refs, note_suffix="", b0_refs=None):
        b0_refs = b0_refs or [b0_] * len(re_refs)
        x = w.row("X = (1 + r)(P0 − B0) − RE",
                  [f'=IFERROR((1+{r_})*({mc_}-{b0})-{re},"")' for re, b0 in zip(re_refs, b0_refs)], w.money)
        return w.row("Market-implied growth g", [
            f'=IFERROR(IF({re}/{xx}>0,{r_}-{re}/{xx},"n/a"),"n/a")' for re, xx in zip(re_refs, x)],
            PCT, style="result",
            note="g = r − RE / X; n/a if RE / X ≤ 0 (no growth rate reproduces the market cap)" + note_suffix)

    # --- valuation cases: the app's edited cases if sent, else the app's default formulas
    last_n = annual_ids[:CASE_YEARS]
    rev_rng, mrg_rng = _range(is_plan, "revenue", last_n), _range(is_plan, "op_margin", last_n)
    n_years = len(last_n)
    rule = {
        "revenue": f"bear = {BEAR_FACTOR:.0%} × average, base = average, bull = maximum of the annual revenue of "
                   f"the last {n_years} fiscal years ({_span(is_plan, last_n)}); TTM is not used",
        "op_margin": f"bear = {BEAR_FACTOR:.0%} × average, base = average, bull = maximum of the annual operating "
                     f"margin (operating income / revenue) of the same {n_years} fiscal years",
    }
    defaults = {
        "revenue": [f"={BEAR_FACTOR}*AVERAGE({rev_rng})", f"=AVERAGE({rev_rng})", f"=MAX({rev_rng})"],
        "op_margin": [f"={BEAR_FACTOR}*AVERAGE({mrg_rng})", f"=AVERAGE({mrg_rng})", f"=MAX({mrg_rng})"],
        "noa": [f"={noa_}"] * 3,
        "book_value": [f"={b0_}"] * 3,
    }
    cases = opt.cases or {}
    # app values are in trading currency, raw units -> statement currency and units of this workbook
    fx_to_trading = data.fx_rate if opt.currency == "reporting" else 1.0
    unit_mult = 1e6 if opt.units == "millions" else 1.0
    bal_rows = data.tables.get("bs_q") or data.tables.get("bs") or []
    app_defaults = _app_defaults(data.tables.get("is", [])[:CASE_YEARS], bal_rows[0] if bal_rows else None,
                                 data.fx_rate)

    def case_values(name, money):
        sent = cases.get(name) or [None] * 3
        out = []
        expected = app_defaults.get(name) or [None] * 3
        for default, value, exp in zip(defaults[name], sent, expected):
            # unchanged app default -> the default formula, so the cell shows how it is derived
            if value is None or (exp is not None and _matches_default(name, value, exp)):
                out.append(default)
            else:
                out.append(value / (fx_to_trading * unit_mult) if money and fx_to_trading else value)
        return out, sent

    approach = f" ({cases['approach']})" if cases.get("approach") else ""

    def source_note(name, sent, fallback):
        """Where the BEAR/BASE/BULL values come from: app default rule, or edited on the Analysis page."""
        if not any(v is not None for v in sent):
            return f"Cases: {rule.get(name, fallback)} (same defaults as the app)"
        expected = app_defaults.get(name)
        text = rule.get(name, fallback)
        if expected and all(v is None or _matches_default(name, v, e) for v, e in zip(sent, expected)):
            return f"Cases from the Analysis page{approach}, unchanged app defaults: {text}"
        if expected:
            edited = ", ".join(c for c, v, e in zip(CASES, sent, expected)
                               if v is not None and not _matches_default(name, v, e))
            return (f"Cases from the Analysis page{approach}; {edited} edited by hand there. "
                    f"App default would be: {text}")
        return f"Cases from the Analysis page{approach}"

    # historical columns: actuals of each period; NOA_0 / B0 = beginning of the period (one year earlier)
    def hist_ref(key, col_id):
        r = _ref(is_plan, key, col_id)
        return f"={r}" if r else None

    def hist_begin(col_id, key_by_sheet):
        col = next(c for c in is_plan.columns if c.id == col_id)
        sheet, prior_id = col.refs.get("RBSP", (None, None))
        if sheet is None:
            return None
        r = _ref(plans[sheet], key_by_sheet[sheet == L.REFORMULATED], prior_id)
        return f"={r}" if r else None

    def hdr_short(col_id):
        if col_id == "TTM":
            return "TTM"
        h = next(c.header for c in is_plan.columns if c.id == col_id)
        return f"FY {h.isoformat() if hasattr(h, 'isoformat') else h}"

    cols = hist_cols + case_cols
    hist = set(hist_cols)
    n_hist = len(hist_cols)

    def crow(label, hist_values, case_vals, fmt, note=None, style=None):
        hist_values = hist_values if isinstance(hist_values, list) else [hist_values] * n_hist
        refs = w.row(label, hist_values + list(case_vals), fmt, note=note, style=style, cols=cols, hist=hist)
        return refs[:n_hist], refs[n_hist:]

    if hist_cols:
        ws.cell(w.r, 2, "Historical (actual)").font = _GREY
    ws[f"{case_cols[0]}{w.r}"].value = "Cases (next year)"
    ws[f"{case_cols[0]}{w.r}"].font = _GREY
    w.r += 1
    w.section("Valuation cases", [hdr_short(i) for i in hist_ids] + CASES, cols=cols,
              fills=[_HIST_FILL] * n_hist + [_HEADER_FILL] * 3)

    values, sent = case_values("revenue", True)
    h_rev, rev = crow("Revenue", [hist_ref("revenue", i) for i in hist_ids], values, w.money, style="input",
                      note="History: Income Statement. " + source_note("revenue", sent, None))
    values, sent = case_values("op_margin", False)
    h_mrg, mrg = crow("Operating margin", [hist_ref("op_margin", i) for i in hist_ids], values, PCT, style="input",
                      note="History: operating income / revenue. " + source_note("op_margin", sent, None))
    h_ebit, ebit = crow("EBIT (operating profit)", [f"={rv}*{m}" for rv, m in zip(h_rev, h_mrg)],
                        [f"={rv}*{m}" for rv, m in zip(rev, mrg)], w.money, note="Revenue × operating margin")
    h_nopat, nopat = crow("NOPAT", [f"={e}*(1-{t_})" for e in h_ebit], [f"={e}*(1-{t_})" for e in ebit], w.money,
                          note="EBIT × (1 − tax rate)")
    values, sent = case_values("noa", True)
    h_noa, noa = crow("NOA_0", [hist_begin(i, ("noa", "noa")) for i in hist_ids], values, w.money, style="input",
                      note="History: NOA at the beginning of the period (one year earlier). "
                           + source_note("noa", sent, "latest NOA (Inputs above)"))
    rnoa_f = '=IF({n0}="","",IF({n0}>0,{n}/{n0},"n/m"))'
    crow("RNOA", [rnoa_f.format(n=n, n0=n0) for n, n0 in zip(h_nopat, h_noa)],
         [rnoa_f.format(n=n, n0=n0) for n, n0 in zip(nopat, noa)], PCT,
         note="NOPAT / NOA_0; not meaningful (n/m) if NOA_0 ≤ 0, the valuation still works via RE")
    re_f = '=IF({n0}="","",{n}-{r}*{n0})'
    _, re = crow("Residual earnings RE", [re_f.format(n=n, n0=n0, r=r_) for n, n0 in zip(h_nopat, h_noa)],
                 [re_f.format(n=n, n0=n0, r=r_) for n, n0 in zip(nopat, noa)], w.money, style="total",
                 note="NOPAT − r · NOA_0")
    _, pv1 = crow("PV of RE year 1", None, [f"={x}/(1+{r_})" for x in re], w.money,
                  note="RE / (1 + r); valuation rows only for the cases")
    _, cv = crow("PV of continuing value", None, [f'=IF({r_}>{g_},{x}/((1+{r_})*({r_}-{g_})),"")' for x in re],
                 w.money, note="RE / ((1 + r)(r − g)); empty if g ≥ r")
    values, sent = case_values("book_value", True)
    _, b0 = crow("B0 book value of equity", [hist_begin(i, ("total_equity", "te")) for i in hist_ids], values,
                 w.money, style="input",
                 note="History: book value at the beginning of the period. "
                      + source_note("book_value", sent, "latest book value (Inputs above)"))
    _, val = crow("Equity value V0", None, [f'=IF({c}="","",{b}+{p}+{c})' for b, p, c in zip(b0, pv1, cv)],
                  w.money, style="total", note="B0 + PV of RE year 1 + PV of continuing value")
    _, vps = crow("Value per share", None, [f'=IFERROR({v}*{fx}/{sh_},"")' for v in val], PRICE, style="result",
                  note="V0 / diluted shares, in trading currency")
    crow("Share price", None, [f"={px_}"] * 3, PRICE)
    crow("Upside / (downside)", None, [f'=IFERROR({v}/{px_}-1,"")' for v in vps], PCT,
         note="Value per share / price − 1")
    _, x = crow("X = (1 + r)(P0 − B0) − RE", None,
                [f'=IFERROR((1+{r_})*({mc_}-{b})-{e},"")' for e, b in zip(re, b0)], w.money)
    crow("Market-implied growth g", None,
         [f'=IFERROR(IF({e}/{xx}>0,{r_}-{e}/{xx},"n/a"),"n/a")' for e, xx in zip(re, x)], PCT, style="result",
         note="g = r − RE / X; n/a if RE / X ≤ 0 (no growth rate reproduces the market cap) at the current "
              "market cap, with this case's NOPAT")
    w.skip()

    # --- how the cases are set (spelled out, the notes column only has room for one line)
    span = _span(is_plan, last_n)
    years = f"{CASE_YEARS} full fiscal years" + (
        f" (only {n_years} available here: {span})" if n_years < CASE_YEARS else f" ({span})")
    w.section("How the BEAR / BASE / BULL cases are set")
    for text in [
        f"App defaults: revenue and operating margin come only from the last {years}. TTM is not used.",
        f"    Bear = {BEAR_FACTOR:.0%} of the average.",
        "    Base = the average.",
        "    Bull = the highest year.",
        "The operating margin is worked out per year (operating income ÷ revenue), and the same rule is applied "
        "to those yearly margins.",
        "The app rounds the margins to 0.1 percentage point; the formulas here use the exact values, so a case "
        "margin can differ from the app by up to 0.1 pp (e.g. 14.66% here vs. 14.6% in the app).",
        "NOA_0 and B0 = the latest balance sheet (latest quarter if available), see 'NOA_0 (latest)' and "
        "'B0 book value of equity (latest)' in the Inputs above:",
        "    NOA_0 = operating assets − operating liabilities (Reformulated Balance Sheet, first column).",
        f"    Operating assets = total assets − {FINANCIAL_CASH_SHARE:.0%} of cash − short-term investments − equity & other investments.",
        "    Operating liabilities = total liabilities − short-term debt − capital leases − long-term debt − pension.",
        "    Negative NOA_0 means operating liabilities (payables, deferred revenue, accruals) exceed operating assets.",
        "Cases that match the app defaults are written as formulas (AVERAGE / MAX over the Income Statement); "
        "values edited by hand on the Analysis page are written as numbers, and the note on the row says which.",
        "Yellow cells are inputs: overwrite any of them (e.g. the BASE operating margin) and EBIT, NOPAT, RE, "
        "equity value, value per share, upside and implied g of that case recalculate.",
    ]:
        ws.cell(w.r, 1, text).font = _GREY
        w.r += 1
    w.skip()

    # --- market-implied growth from historical earnings (the two variants stored in the app)
    w.section("Market-implied growth from historical earnings")
    w.skip(_insert_image(ws, "penman_implied_growth.png", w.r))
    w.section("", ["Hist. (3y avg)", "TTM"])
    hist_n = annual_ids[:HIST_YEARS]
    rev3, mrg3 = _range(is_plan, "revenue", hist_n), _range(is_plan, "op_margin", hist_n)
    ttm_ebit = _ref(is_plan, "operating_income", "TTM")
    ebit_h = w.row("EBIT", [f"=AVERAGE({rev3})*AVERAGE({mrg3})", f"={ttm_ebit}" if ttm_ebit else None], w.money,
                   note=f"Hist.: avg. revenue × avg. operating margin of the last {len(hist_n)} fiscal years; "
                        f"TTM: operating income of the last 12 months")
    nopat_h = w.row("NOPAT", [f'=IF({e}="","",{e}*(1-{t_}))' for e in ebit_h], w.money, note="EBIT × (1 − tax rate)")
    re_h = w.row("Residual earnings RE", [f'=IF({n}="","",{n}-{r_}*{noa_})' for n in nopat_h], w.money,
                 style="total", note="NOPAT − r · NOA_0")
    implied_g_rows(re_h)

    v = data.valuation or {}
    if v:
        w.row("Stored in app (quickfs_dj_valuation)", [v.get("penman_g"), v.get("penman_g_ttm")], PCT,
              note=f"penman_g / penman_g_ttm as of {v.get('valuation_date')}: WACC 10 %, tax 30 %, "
                   f"NOA = average of the NOA 1 and 2 years back, so it can differ from the row above")
    w.skip()

    w.section("Notes")
    for text in [
        "RNOA is not meaningful when NOA ≤ 0 (operations financed by customer prepayments and payables): "
        "the residual earnings formula still works, RE = NOPAT − r · NOA_0 then exceeds NOPAT.",
        "Positive RE with a market cap at or below the no-growth value (X ≤ 0) or negative RE with X > 0 has no "
        "solution for g: shown as n/a.",
        "Change r, g or the tax rate on the Assumptions sheet; overwrite the yellow case cells to model a scenario.",
    ]:
        ws.cell(w.r, 1, text).font = _GREY
        w.r += 1

    ws.column_dimensions["A"].width = 40
    for col in sorted(set(VALUE_COLS) | set(cols)):
        ws.column_dimensions[col].width = 14
    ws.column_dimensions[get_column_letter(w.note_col)].width = 110
