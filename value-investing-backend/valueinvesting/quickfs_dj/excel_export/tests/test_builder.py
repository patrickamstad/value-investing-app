"""
Builder tests without DB / Django:
    cd value-investing-backend && python -m pytest valueinvesting/quickfs_dj/excel_export/tests -q -p no:django
"""
import re
from datetime import date
from io import BytesIO

import pytest
from openpyxl import load_workbook

from quickfs_dj.excel_export import layout as L
from quickfs_dj.excel_export.builder import CompanyInfo, ExportData, ExportOptions, build_workbook
from quickfs_dj.excel_export.periods import ttm_rows

M = 1e6


def bs_row(d, cash, **kw):
    row = dict(period_end_date=d, total_assets=1000 * M, cash_and_equiv=cash, st_investments=50 * M,
               equity_and_other_investments=20 * M, receivables=300 * M, ppe_net=400 * M,
               total_liabilities=600 * M, st_debt=10 * M, lt_debt=100 * M, current_capital_leases=5 * M,
               noncurrent_capital_leases=15 * M, pension_liabilities=None, accounts_payable=200 * M,
               other_lt_liabilities=270 * M, preferred_stock=30 * M, minority_interest_liability=5 * M,
               total_equity=400 * M, net_operating_assets=None)
    row.update(kw)
    return row


def is_row(d, revenue, **kw):
    row = dict(period_end_date=d, revenue=revenue, operating_income=revenue * 0.2,
               pretax_income=revenue * 0.2, income_tax=revenue * 0.05, eps_diluted=1.0,
               shares_diluted=10 * M, shares_eop=10 * M)
    row.update(kw)
    return row


def cf_row(d, **kw):
    row = dict(period_end_date=d, cf_cfo=150 * M, cfi_ppe_net=40 * M, cfo_da=25 * M)
    row.update(kw)
    return row


QUARTERS = [date(2026, 3, 31), date(2025, 12, 31), date(2025, 9, 30), date(2025, 6, 30)]
YEARS = [date(2025, 12, 31), date(2024, 12, 31)]


@pytest.fixture
def data():
    return ExportData(
        company=CompanyInfo("TEST.US", "Test Corp", "USD", 12.5),
        reporting_currency="EUR",
        fx_rate=1.1,
        tables={
            "is": [is_row(d, 1000 * M) for d in YEARS],
            "bs": [bs_row(d, 100 * M) for d in YEARS],
            "cf": [cf_row(d) for d in YEARS],
            "is_q": [is_row(d, 260 * M, shares_eop=9 * M) for d in QUARTERS],
            "bs_q": [bs_row(d, 200 * M) for d in QUARTERS],
            "cf_q": [cf_row(d, cf_cfo=40 * M) for d in QUARTERS],
        },
    )


def load(data, **opts):
    return load_workbook(BytesIO(build_workbook(data, ExportOptions(**opts))))


from quickfs_dj.excel_export.tests.xl_eval import XLError, evaluate  # noqa: E402


RNOA = "RNOA (NOPAT / average NOA; n/m if NOA <= 0)"


def find_row(ws, label, col=1):
    """Last row with this label (section headers like "EBITDA" share the label of their total row)."""
    rows = [r for r in range(1, ws.max_row + 1) if ws.cell(r, col).value == label]
    assert rows, f"{label!r} not found in {ws.title}"
    return rows[-1]


# --- tests --------------------------------------------------------------------------------------
def test_layout_keys_unique():
    for rows in (L.INCOME_ROWS, L.BALANCE_ROWS, L.CASH_FLOW_ROWS, L.REFORMULATED_ROWS):
        keys = [r.ref_key for r in rows if r.ref_key]
        assert len(keys) == len(set(keys))


def test_sheets(data):
    wb = load(data)
    assert wb.sheetnames == [L.OVERVIEW, L.ASSUMPTIONS, L.PENMAN, L.INCOME, L.BALANCE, L.REFORMULATED,
                             L.CASH_FLOW, L.BALANCE_Q]


def test_source_column_shows_db_field(data):
    ws = load(data)[L.BALANCE]
    r = find_row(ws, "Cash and Equivalents")
    assert ws.cell(r, 2).value == "quickfs_dj_balancesheetannual.cash_and_equiv"
    assert ws.cell(r, 3).value == pytest.approx(100.0)  # millions
    wsq = load(data)[L.BALANCE_Q]
    assert wsq.cell(find_row(wsq, "Cash and Equivalents"), 2).value == "quickfs_dj_balancesheetquarter.cash_and_equiv"


def test_without_sources_values_start_in_column_b(data):
    ws = load(data, include_sources=False)[L.BALANCE]
    assert ws.cell(find_row(ws, "Cash and Equivalents"), 2).value == pytest.approx(100.0)


def test_reformulated_noa(data):
    wb = load(data)
    ws = wb[L.REFORMULATED]
    assert ws.cell(3, 3).value.startswith("Latest Q")
    assert ws.cell(3, 4).value == "2025-12"

    def val(label, col):
        return evaluate(wb, L.REFORMULATED, f"{col}{find_row(ws, label)}")

    # annual: cash 100 -> OA = 1000 - 0.7*100 - 50 - 20 = 860; OL = 600 - 10 - 5 - 100 - 15 = 470
    assert val("Operating Assets", "D") == pytest.approx(860)
    assert val("Operating Liabilities", "D") == pytest.approx(470)
    assert val("Net Operating Assets (NOA)", "D") == pytest.approx(390)
    # latest quarter column comes from the quarterly sheet: cash 200 -> OA 790, NOA 320
    assert val("Net Operating Assets (NOA)", "C") == pytest.approx(320)
    # line-item breakdown always adds up to OA thanks to the "Unallocated" row
    gap = val("Unallocated (Operating Assets - line items)", "D")
    assert gap == pytest.approx(860 - (30 + 300 + 400))
    # financing side: ND = (10+5+100+15+0) + 30 pref - (70+50+20) = 20 ; CSE = 390 - 20 - 5
    assert val("Net Financial Debt", "D") == pytest.approx(20)
    assert val("Common Shareholders' Equity (NOA - ND - MI)", "D") == pytest.approx(365)


def test_reformulated_source_mentions_formula(data):
    ws = load(data)[L.REFORMULATED]
    src = ws.cell(find_row(ws, "Operating Assets"), 2).value
    assert "Total Assets" in src and "70% of Cash" in src


def test_source_text_is_never_a_formula(data):
    wb = load(data)
    for ws in wb.worksheets:
        if ws.title == L.PENMAN:   # column B holds values there, the description is in column E
            continue
        for (cell,) in ws.iter_rows(min_col=2, max_col=2):
            assert not (isinstance(cell.value, str) and cell.value.startswith("=")), (ws.title, cell.coordinate)


def test_ttm_and_cross_sheet_refs(data):
    wb = load(data)
    ws = wb[L.INCOME]
    assert ws["C3"].value == "TTM (2026-03-31)"
    assert ws.cell(find_row(ws, "Revenue"), 3).value == pytest.approx(4 * 260)
    # share counts: latest quarter, not summed
    assert ws.cell(find_row(ws, "Diluted Shares Outstanding"), 3).value == pytest.approx(10)
    # average NOA of the annual 2025 column: reformulated 2025 (D) and 2024 (E)
    avg = ws.cell(find_row(ws, "Average NOA (beginning and end of period)"), 4).value
    assert avg == f"=AVERAGE('{L.REFORMULATED}'!E21,'{L.REFORMULATED}'!D21)"
    # EBITDA D&A refers to the cash flow sheet, same period
    da = ws.cell(find_row(ws, "Plus: Depreciation & Amortization"), 4).value
    assert da.startswith(f"='{L.CASH_FLOW}'!D")
    assert evaluate(wb, L.INCOME, f"D{find_row(ws, 'EBITDA')}") == pytest.approx(200 + 25)


def test_fcf_subtracts_capex_regardless_of_sign(data):
    wb = load(data)
    ws = wb[L.CASH_FLOW]
    assert evaluate(wb, L.CASH_FLOW, f"D{find_row(ws, 'Free Cash Flow')}") == pytest.approx(150 - 40)


def test_trading_currency_and_raw_units(data):
    ws = load(data, currency="trading", units="raw")[L.BALANCE]
    assert ws.cell(find_row(ws, "Cash and Equivalents"), 3).value == pytest.approx(110 * M)
    # share counts are not currency converted
    assert ws.cell(find_row(ws, "Common Shares Outstanding (End of Period)"), 3).value == pytest.approx(10 * M)


def test_overview_enterprise_value(data):
    wb = load(data)
    ws = wb[L.OVERVIEW]
    # latest quarter: shares 9M, cash 200M EUR -> 220M USD, LT debt 100M EUR -> 110M USD
    assert evaluate(wb, L.OVERVIEW, "C5") == pytest.approx(9 * M)
    assert evaluate(wb, L.OVERVIEW, "C9") == pytest.approx(12.5 * 9 * M + 110 * M - 220 * M)


def test_no_ttm_option(data):
    wb = load(data, ttm=False)
    assert wb[L.INCOME]["C3"].value == "2025-12"
    assert wb[L.REFORMULATED]["C3"].value == "2025-12"


def test_ttm_semi_annual_and_gaps():
    half = [{"period_end_date": d} for d in (date(2025, 12, 31), date(2025, 6, 30), date(2024, 12, 31))]
    assert len(ttm_rows(half)) == 2
    gap = [{"period_end_date": d} for d in (date(2025, 12, 31), date(2025, 9, 30), date(2024, 12, 31))]
    assert ttm_rows(gap) is None   # 4th quarter missing -> no clean 12-month window
    assert ttm_rows([]) is None


def test_empty_company_does_not_crash():
    data = ExportData(CompanyInfo("X.US", "X", "USD", None), None, 1.0, {})
    wb = load(data)
    assert wb[L.INCOME].max_row >= 3


def test_nopat_uses_fixed_tax_rate_from_assumptions(data):
    wb = load(data, tax_rate=0.3)
    assert wb[L.ASSUMPTIONS]["B5"].value == pytest.approx(0.3)
    ws = wb[L.INCOME]
    r = find_row(ws, "NOPAT")
    assert ws.cell(r, 4).value.endswith(f"'{L.ASSUMPTIONS}'!$B$5)")
    assert "Assumptions: Tax Rate" in ws.cell(r, 2).value
    # annual 2025: operating income 200 -> NOPAT 140; NOA 390 -> RNOA 140/390
    assert evaluate(wb, L.INCOME, f"D{r}") == pytest.approx(140)
    rnoa_row = find_row(ws, RNOA)
    assert evaluate(wb, L.INCOME, f"D{rnoa_row}") == pytest.approx(140 / 390)
    # editing the assumption changes NOPAT in every column
    wb[L.ASSUMPTIONS]["B5"].value = 0.0
    assert evaluate(wb, L.INCOME, f"C{r}") == pytest.approx(4 * 260 * 0.2)


def test_rnoa_uses_average_noa_and_is_blank_without_prior_year(data):
    wb = load(data)
    ws = wb[L.INCOME]
    r = find_row(ws, RNOA)
    # 2024 is the oldest year: no beginning NOA -> blank, not NOPAT / ending NOA
    assert evaluate(wb, L.INCOME, f"E{r}") == ""
    # TTM (2026-03-31): no balance sheet one year earlier in the fixture -> blank
    assert evaluate(wb, L.INCOME, f"C{r}") == ""
    # with a balance sheet one year earlier (quarter 2025-03-31) the TTM column is filled
    data.tables["bs_q"].append(bs_row(date(2025, 3, 31), 100 * M))
    wb = load(data)
    ws = wb[L.INCOME]
    nopat_ttm = 4 * 260 * 0.2 * 0.75
    noa_latest, noa_year_ago = 320, 390     # cash 200 vs 100 (see test_reformulated_noa)
    assert evaluate(wb, L.INCOME, f"C{r}") == pytest.approx(nopat_ttm / ((noa_latest + noa_year_ago) / 2))


def test_rnoa_not_meaningful_when_noa_negative(data):
    for row in data.tables["bs"]:
        row["total_liabilities"] = 1200 * M     # OL > OA -> NOA < 0
    wb = load(data)
    r = find_row(wb[L.INCOME], RNOA)
    assert evaluate(wb, L.INCOME, f"D{r}") == "n/m"


def first_row(ws, label):
    """First row with this label (the valuation cases come before the historical implied-growth section)."""
    return next(r for r in range(1, ws.max_row + 1) if ws.cell(r, 1).value == label)


CASE_OF = {"B": "BEAR", "C": "BASE", "D": "BULL"}


def penman_col(ws, header):
    """Column letter of a header (BEAR / BASE / BULL / FY ... / TTM) in the valuation cases table."""
    r = first_row(ws, "Valuation cases")
    return next(c.column_letter for c in ws[r] if c.value == header)


def penman_value(wb, label, col):
    """col = B / C / D for the BEAR / BASE / BULL case, or a column header."""
    ws = wb[L.PENMAN]
    return evaluate(wb, L.PENMAN, f"{penman_col(ws, CASE_OF.get(col, col))}{first_row(ws, label)}")


def penman_note(ws, label):
    return next(c.value for c in reversed(ws[first_row(ws, label)]) if c.value is not None)


def test_penman_cases_match_app_defaults(data):
    wb = load(data)
    # revenue 1000 and margin 20% in both years; bear = 70% of the average, bull = max
    assert penman_value(wb, "Revenue", "B") == pytest.approx(700)
    assert penman_value(wb, "Operating margin", "B") == pytest.approx(0.14)
    assert penman_value(wb, "Revenue", "D") == pytest.approx(1000)
    # base: NOPAT = 200 * 0.75 = 150, NOA0 = 320 (latest quarter), B0 = 400, r = 10%, g = 0
    re = 150 - 0.1 * 320
    v0 = 400 + re / 1.1 + re / (1.1 * 0.1)
    assert penman_value(wb, "Residual earnings RE", "C") == pytest.approx(re)
    assert penman_value(wb, "Equity value V0", "C") == pytest.approx(v0)
    # per share in trading currency: statements in EUR millions, fx 1.1, 10m diluted shares
    assert penman_value(wb, "Value per share", "C") == pytest.approx(v0 * 1.1 / 10)
    assert penman_value(wb, "Upside / (downside)", "C") == pytest.approx(v0 * 1.1 / 10 / 12.5 - 1)


def test_penman_implied_growth_reproduces_market_cap(data):
    data.company = CompanyInfo("TEST.US", "Test Corp", "USD", 200.0)
    wb = load(data, wacc=0.09)
    ws = wb[L.PENMAN]
    g = penman_value(wb, "Market-implied growth g", "C")     # base case
    re = 150 - 0.09 * 320
    market_cap = 200 * 10 / 1.1
    assert 400 + re / 1.09 + re / (1.09 * (0.09 - g)) == pytest.approx(market_cap)
    # writing g back into the Assumptions sheet values the company at its market price
    wb[L.ASSUMPTIONS]["B7"].value = g
    assert penman_value(wb, "Value per share", "C") == pytest.approx(200)


def test_penman_hist_and_ttm_implied_growth(data):
    data.company = CompanyInfo("TEST.US", "Test Corp", "USD", 200.0)
    data.valuation = {"valuation_date": date(2026, 12, 8), "penman_g": 0.01, "penman_g_ttm": 0.02}
    wb = load(data)
    ws = wb[L.PENMAN]
    hist_ttm_g = find_row(ws, "Market-implied growth g")          # last match = historical section
    market_cap = 200 * 10 / 1.1
    for col, ebit in (("B", 1000 * 0.2), ("C", 4 * 260 * 0.2)):
        re = ebit * 0.75 - 0.1 * 320
        x = 1.1 * (market_cap - 400) - re
        assert evaluate(wb, L.PENMAN, f"{col}{hist_ttm_g}") == pytest.approx(0.1 - re / x)
    stored = find_row(ws, "Stored in app (quickfs_dj_valuation)")
    assert (ws[f"B{stored}"].value, ws[f"C{stored}"].value) == (0.01, 0.02)


def test_penman_implied_growth_undefined(data):
    # price far below book: positive RE but X < 0 -> no g reproduces the market cap
    wb = load(data)
    assert penman_value(wb, "Market-implied growth g", "C") == "n/a"


def test_penman_formula_images_embedded(data):
    ws = load(data)[L.PENMAN]
    assert len(ws._images) == 2


def test_penman_uses_cases_from_the_app(data):
    # app values: trading currency (USD), raw units; statements: EUR millions with fx 1.1 EUR -> USD
    cases = {"approach": "topDown", "revenue": [550e6, 1100e6, None], "op_margin": [0.1, 0.25, None],
             "noa": [330e6, 330e6, None], "book_value": [440e6, 440e6, None]}
    wb = load(data, cases=cases)
    assert penman_value(wb, "Revenue", "C") == pytest.approx(1000)            # 1100 USD m / 1.1
    assert penman_value(wb, "Operating margin", "C") == pytest.approx(0.25)
    assert penman_value(wb, "Revenue", "D") == pytest.approx(1000)            # None -> default formula (max)
    re = 1000 * 0.25 * 0.75 - 0.1 * 300                                       # NOA 330 USD m -> 300 EUR m
    assert penman_value(wb, "Residual earnings RE", "C") == pytest.approx(re)
    assert penman_value(wb, "Equity value V0", "C") == pytest.approx(400 + re / 1.1 + re / 0.11)
    ws = wb[L.PENMAN]
    assert "Analysis page (topDown); BEAR edited by hand" in penman_note(ws, "Revenue")


def test_penman_case_source_notes(data):
    ws = load(data)[L.PENMAN]
    note = penman_note(ws, "Revenue")
    assert "bear = 70% × average, base = average, bull = maximum" in note and "TTM is not used" in note
    # app values equal to the defaults (revenue 1000 EUR m -> 1100 USD) are reported as unchanged defaults
    cases = {"approach": "topDown", "revenue": [770e6, 1100e6, 1100e6], "op_margin": [0.14, 0.2, 0.2]}
    ws = load(data, cases=cases)[L.PENMAN]
    assert "unchanged app defaults" in penman_note(ws, "Revenue")
    assert "unchanged app defaults" in penman_note(ws, "Operating margin")
    # ... and written as the default formulas, edited values as numbers
    r, c = first_row(ws, "Revenue"), penman_col(ws, "BASE")
    assert ws[f"{c}{r}"].value.startswith("=AVERAGE(")


def test_penman_edited_case_drives_the_valuation(data):
    wb = load(data)
    ws = wb[L.PENMAN]
    before = penman_value(wb, "Equity value V0", "C")
    ws[f"{penman_col(ws, 'BASE')}{first_row(ws, 'Operating margin')}"].value = 0.3
    re = 1000 * 0.3 * 0.75 - 0.1 * 320
    assert penman_value(wb, "Equity value V0", "C") == pytest.approx(400 + re / 1.1 + re / 0.11)
    assert penman_value(wb, "Equity value V0", "C") > before
    assert first_row(ws, "How the BEAR / BASE / BULL cases are set")


def test_penman_historical_columns(data):
    wb = load(data)
    ws = wb[L.PENMAN]
    headers = [c.value for c in ws[first_row(ws, "Valuation cases")] if c.value][1:]
    assert headers[-4:] == ["TTM", "BEAR", "BASE", "BULL"]
    assert all(h.startswith("FY ") for h in headers[:-4])
    newest = headers[-5]
    assert penman_value(wb, "Revenue", newest) == pytest.approx(1000)
    assert penman_value(wb, "Operating margin", newest) == pytest.approx(0.2)
    assert penman_value(wb, "NOPAT", newest) == pytest.approx(150)
    assert penman_value(wb, "Revenue", "TTM") == pytest.approx(4 * 260)
    # NOA0 = beginning of the period; the oldest year has none -> RE blank
    oldest = headers[0]
    assert penman_value(wb, "Residual earnings RE", oldest) == ""
    noa0 = penman_value(wb, "NOA_0", newest)
    assert penman_value(wb, "Residual earnings RE", newest) == pytest.approx(150 - 0.1 * noa0)
    # valuation rows are only filled for the cases
    assert penman_value(wb, "Equity value V0", newest) is None


def test_rounded_app_margins_count_as_defaults():
    from quickfs_dj.excel_export.penman_sheet import _app_defaults, _matches_default
    # TZOO: yearly margins 10.7 / 18.4 / 22.0 / 7.53 % -> app sends bear 10.2 %, base 14.6 %, bull 22.0 %
    rows = [{"revenue": 100.0, "operating_income": m} for m in (7.53, 22.04, 18.43, 10.71)]
    exp = _app_defaults(rows, {"net_operating_assets": -1.8157e6, "total_equity": -8.269e6}, 1.0)
    assert all(_matches_default("op_margin", v, e) for v, e in zip((0.102, 0.146, 0.22), exp["op_margin"]))
    assert not _matches_default("op_margin", 0.16, exp["op_margin"][1])
    assert _matches_default("noa", -1.8157e6, exp["noa"][0])
    assert _matches_default("book_value", -8.269e6, exp["book_value"][0])


def test_app_case_equal_to_latest_balance_sheet_is_a_formula(data):
    ws = load(data, cases={"book_value": [440e6, 440e6, 500e6]})[L.PENMAN]   # 400 EUR m = latest equity
    r = first_row(ws, "B0 book value of equity")
    assert ws[f"{penman_col(ws, 'BASE')}{r}"].value.startswith("=")
    assert isinstance(ws[f"{penman_col(ws, 'BULL')}{r}"].value, float)
