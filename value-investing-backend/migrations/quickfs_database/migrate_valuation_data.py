import psycopg2, os
from datetime import datetime, date
from psycopg2.extras import execute_values
from dotenv import load_dotenv
load_dotenv()

WACC = 0.1        # required return r
TAX_RATE = 0.25   # fixed tax rate for all companies
MOS_HIGH = 0.5    # margin of safety for residual_earnings_50_mos
MOS_LOW = 0.3     # margin of safety for residual_earnings_30_mos


def get_fx_rates(conn):
    """
    {qfs_symbol: rate}, rate = units of trading currency per 1 unit of reporting currency.
    1.0 only if both currencies are known and equal. None if a currency or the FxRate row is missing:
    the valuation is then left empty instead of silently mixing two currencies.

    The data provider often leaves the currency empty on the newest quarter, so the newest statement that
    does have one is used (balance sheet first, then income statements).
    """
    query = """
    WITH reporting AS (
        SELECT DISTINCT ON (qfs_symbol_id) qfs_symbol_id, reporting_currency
        FROM (
            SELECT qfs_symbol_id, reporting_currency, period_end_date, 1 AS prio FROM quickfs_dj_balancesheetquarter
            UNION ALL
            SELECT qfs_symbol_id, reporting_currency, period_end_date, 2 FROM quickfs_dj_incomestatementquarter
            UNION ALL
            SELECT qfs_symbol_id, reporting_currency, period_end_date, 3 FROM quickfs_dj_incomestatementannual
        ) s
        WHERE reporting_currency IS NOT NULL AND reporting_currency <> ''
        ORDER BY qfs_symbol_id, prio, period_end_date DESC
    )
    SELECT tc.qfs_symbol,
           CASE WHEN r.reporting_currency = tc.currency THEN 1.0 ELSE fr.rate END AS rate
    FROM quickfs_dj_tradedcompanies tc
    LEFT JOIN reporting r ON r.qfs_symbol_id = tc.qfs_symbol
    LEFT JOIN quickfs_dj_fxrate fr ON fr.from_currency = r.reporting_currency AND fr.to_currency = tc.currency;
    """
    with conn.cursor() as cur:
        cur.execute(query)
        return {symbol: (float(rate) if rate is not None else None) for symbol, rate in cur.fetchall()}


def compute_epv(conn, qfs_symbol, fx_rate, nr_years_avg_rev=4, nr_years_avg_op_margin=4, wacc=WACC, tax_rate=TAX_RATE):
    """
    Compute EPV for a single symbol and update the valuation_data table.
    Returns epv_equity and epv_business.
    """
    

    query = """
    WITH params AS (
        SELECT
            %s::text AS qfs_symbol,
            %s::float AS tax_rate,
            %s::float AS wacc
    ),
    fx AS (
        SELECT %s::float AS rate  -- trading currency per 1 unit of reporting currency, see get_fx_rates()
    ),
    avg_vals AS (
        SELECT
            (SELECT AVG(revenue) * (SELECT rate FROM fx)
             FROM (
                 SELECT revenue
                 FROM quickfs_dj_incomestatementannual, params
                 WHERE qfs_symbol_id = params.qfs_symbol
                 ORDER BY period_end_date DESC
                 LIMIT %s
             ) t) AS avg_revenue,
            (SELECT AVG(operating_income / NULLIF(revenue, 0))
             FROM (
                 SELECT revenue, operating_income
                 FROM quickfs_dj_incomestatementannual, params
                 WHERE qfs_symbol_id = params.qfs_symbol
                 ORDER BY period_end_date DESC
                 LIMIT %s
             ) t) AS avg_op_margin
    ),
    calc_epv AS (
        SELECT (avg_revenue * avg_op_margin) AS sustainable_ebit
        FROM avg_vals
    ),
    cash_debt AS (
        SELECT
            (cash_and_equiv + st_investments) * (SELECT rate FROM fx) AS cash,
            (st_debt + lt_debt) * (SELECT rate FROM fx) AS debt
        FROM quickfs_dj_balancesheetquarter, params
        WHERE qfs_symbol_id = params.qfs_symbol
          AND (qfs_symbol_id, period_end_date) IN (
              SELECT qfs_symbol_id, MAX(period_end_date)
              FROM quickfs_dj_balancesheetquarter, params
              WHERE qfs_symbol_id = params.qfs_symbol
              GROUP BY qfs_symbol_id
          )
    ),
    shares AS (
        SELECT shares_diluted
        FROM quickfs_dj_incomestatementquarter, params
        WHERE qfs_symbol_id = params.qfs_symbol
          AND period_end_date = (
              SELECT MAX(period_end_date)
              FROM quickfs_dj_incomestatementquarter, params
              WHERE qfs_symbol_id = params.qfs_symbol
          )
    )
    SELECT
    CASE
        WHEN (SELECT shares_diluted FROM shares) > 0 THEN
                COALESCE((
                ((SELECT sustainable_ebit FROM calc_epv) * (1 - (SELECT tax_rate FROM params))) / (SELECT wacc FROM params)
                + (SELECT cash FROM cash_debt) - (SELECT debt FROM cash_debt)
            ) / (SELECT shares_diluted FROM shares), -1)
        ELSE -1
    END AS epv_equity,
    COALESCE(
    ((SELECT sustainable_ebit FROM calc_epv) * (1 - (SELECT tax_rate FROM params))) / (SELECT wacc FROM params)
    + (SELECT cash FROM cash_debt) - (SELECT debt FROM cash_debt), -1) AS epv_business;
    """
    

    with conn.cursor() as cur:
        cur.execute(query, (qfs_symbol, tax_rate, wacc, fx_rate, nr_years_avg_rev, nr_years_avg_op_margin))
        result = cur.fetchone()
        conn.commit()
        return result if result is not None else (-1, -1)


def compute_epv_ttm(conn, qfs_symbol, fx_rate, wacc=WACC, tax_rate=TAX_RATE):
    query = """
    WITH params AS (
        SELECT
            %s::text AS qfs_symbol,
            %s::float AS tax_rate,
            %s::float AS wacc
    ),
    fx AS (
        SELECT %s::float AS rate  -- trading currency per 1 unit of reporting currency, see get_fx_rates()
    ),
    interim AS (
        SELECT revenue, operating_income, period_end_date,
               ROW_NUMBER() OVER (ORDER BY period_end_date DESC) AS rn
        FROM quickfs_dj_incomestatementquarter, params
        WHERE qfs_symbol_id = params.qfs_symbol
    ),
    freq AS (
        -- rows per year: 4 for quarterly reporters, 2 for semi-annual reporters (gap between the two latest periods)
        SELECT CASE
                 WHEN (MAX(period_end_date) FILTER (WHERE rn = 1) - MAX(period_end_date) FILTER (WHERE rn = 2))
                      BETWEEN 75 AND 105 THEN 4
                 WHEN (MAX(period_end_date) FILTER (WHERE rn = 1) - MAX(period_end_date) FILTER (WHERE rn = 2))
                      BETWEEN 165 AND 200 THEN 2
               END AS n
        FROM interim
    ),
    ttm_rows AS (
        -- the interim periods covering the last 12 months; empty if they don't span about one year
        SELECT i.*
        FROM interim i, freq
        WHERE i.rn <= freq.n
          AND ((SELECT period_end_date FROM interim WHERE rn = 1)
               - (SELECT period_end_date FROM interim WHERE rn = freq.n))
              BETWEEN CASE freq.n WHEN 4 THEN 250 ELSE 150 END
                  AND CASE freq.n WHEN 4 THEN 300 ELSE 200 END
    ),
    op_margin_data AS (
        SELECT
            COALESCE(SUM(operating_income) / NULLIF(SUM(revenue), 0), 0) AS avg_op_margin,
            -- NULL (→ epv -1, "not computable") if no clean 12-month period exists; otherwise as before
            CASE WHEN COUNT(*) = 0 THEN NULL ELSE COALESCE(SUM(revenue), 0) END * (SELECT rate FROM fx) AS revenue_ttm
        FROM ttm_rows
    ),
    cash_debt AS (
        SELECT
            COALESCE(cash_and_equiv + st_investments, 0) * (SELECT rate FROM fx) AS cash_and_equiv,
            COALESCE(st_debt + lt_debt, 0) * (SELECT rate FROM fx) AS debt
        FROM quickfs_dj_balancesheetquarter, params
        WHERE qfs_symbol_id = params.qfs_symbol
          AND (qfs_symbol_id, period_end_date) IN (
              SELECT qfs_symbol_id, MAX(period_end_date)
              FROM quickfs_dj_balancesheetquarter, params
              WHERE qfs_symbol_id = params.qfs_symbol
              GROUP BY qfs_symbol_id
          )
    ),
    shares_data AS (
        SELECT 
            COALESCE(shares_diluted, 0) AS shares_diluted
        FROM quickfs_dj_incomestatementquarter, params
        WHERE qfs_symbol_id = params.qfs_symbol
          AND period_end_date = (
              SELECT MAX(period_end_date)
              FROM quickfs_dj_incomestatementquarter, params
              WHERE qfs_symbol_id = params.qfs_symbol
          )
    )
    SELECT
    CASE
        WHEN (SELECT shares_diluted FROM shares_data) > 0 THEN
            COALESCE((
                ((SELECT revenue_ttm * avg_op_margin FROM op_margin_data) * (1 - (SELECT tax_rate FROM params))) / (SELECT wacc FROM params)
                + (SELECT cash_and_equiv FROM cash_debt) - (SELECT debt FROM cash_debt)
            ) / (SELECT shares_diluted FROM shares_data), -1)
        ELSE -1
    END AS epv_equity,
    COALESCE(
        ((SELECT revenue_ttm * avg_op_margin FROM op_margin_data) * (1 - (SELECT tax_rate FROM params))) / (SELECT wacc FROM params)
        + (SELECT cash_and_equiv FROM cash_debt) - (SELECT debt FROM cash_debt), -1
    ) AS epv_business
    FROM op_margin_data, cash_debt, shares_data;
    """
    with conn.cursor() as cur:
        cur.execute(query, (qfs_symbol, tax_rate, wacc, fx_rate))
        result = cur.fetchone()
        conn.commit()
        return result if result is not None else (-1, -1)

def equity_val_penman(conn, qfs_symbol, fx_rate, nr_years_avg_rev=3, nr_years_avg_op_margin=3, wacc=WACC, tax_rate=TAX_RATE):
    """
    Computes the equity value of a company according to Stephan Penman's book
    Returns equity_val_per_share, equity_val_total, implied_growth, rnoa.
    """

    # this query computes the equity value, implied growth and return on net operating assets
    # the valuation uses net operating assets (noa0) and book value (b0) of the same, newest balance sheet;
    # the average of today and one year ago (avg_noa) is only used for the return on net operating assets
    query = """
    WITH params AS (
        SELECT
            %s::text AS qfs_symbol,
            %s::float AS tax_rate,
            %s::float AS wacc
    ),
    fx AS (
        SELECT %s::float AS rate  -- trading currency per 1 unit of reporting currency, see get_fx_rates()
    ),
    avg_vals AS (
        SELECT
            (SELECT AVG(revenue) * (SELECT rate FROM fx)
             FROM (
                 SELECT revenue
                 FROM quickfs_dj_incomestatementannual, params
                 WHERE qfs_symbol_id = params.qfs_symbol
                 ORDER BY period_end_date DESC
                 LIMIT %s
             ) t) AS avg_revenue,
            (SELECT AVG(operating_income / NULLIF(revenue, 0))
             FROM (
                 SELECT revenue, operating_income
                 FROM quickfs_dj_incomestatementannual, params
                 WHERE qfs_symbol_id = params.qfs_symbol
                 ORDER BY period_end_date DESC
                 LIMIT %s
             ) t) AS avg_op_margin
    ),
    calc_vals AS (
        SELECT
            (avg_revenue * avg_op_margin) AS sustainable_ebit
        FROM avg_vals
    ),
    noa_b0 AS (
        WITH ranked AS (
            -- NOA is only meaningful if both totals are reported (missing totals count as 0 in the stored value)
            SELECT CASE WHEN total_assets IS NOT NULL AND total_liabilities IS NOT NULL
                        THEN net_operating_assets END AS net_operating_assets,
                   total_equity, period_end_date,
                   ROW_NUMBER() OVER (ORDER BY period_end_date DESC) AS rn
            FROM quickfs_dj_balancesheetquarter, params
            WHERE qfs_symbol_id = params.qfs_symbol
        ),
        bs_freq AS (
            -- rows per year from the gap between the two latest balance sheets; unknown → 4
            SELECT COALESCE(CASE
                     WHEN (MAX(period_end_date) FILTER (WHERE rn = 1) - MAX(period_end_date) FILTER (WHERE rn = 2))
                          BETWEEN 165 AND 200 THEN 2
                   END, 4) AS n
            FROM ranked
        )
        SELECT
            -- noa0: newest balance sheet, same date as b0 -> used for the valuation
            MAX(CASE WHEN rn = 1 THEN net_operating_assets END) * (SELECT rate FROM fx) AS noa0,
            -- avg_noa: average of today and one year ago -> used for RNOA only.
            -- Only today's value if the balance sheet of one year ago is missing.
            CASE WHEN MAX(CASE WHEN rn = 1 THEN net_operating_assets END) IS NOT NULL
                 THEN AVG(CASE WHEN rn IN (1, 1 + (SELECT n FROM bs_freq)) THEN net_operating_assets END)
            END * (SELECT rate FROM fx) AS avg_noa,
            MAX(CASE WHEN rn = 1 THEN total_equity END) * (SELECT rate FROM fx) AS b0
        FROM ranked
    ),
    shares AS (
        SELECT shares_diluted
        FROM quickfs_dj_incomestatementquarter, params
        WHERE qfs_symbol_id = params.qfs_symbol
          AND period_end_date = (
              SELECT MAX(period_end_date)
              FROM quickfs_dj_incomestatementquarter, params
              WHERE qfs_symbol_id = params.qfs_symbol
          )
    ),
    market_cap AS (
        SELECT tc.last_close_price * isq.shares_diluted AS market_cap
        FROM quickfs_dj_tradedcompanies tc
        JOIN (
            SELECT qfs_symbol_id, shares_diluted
            FROM quickfs_dj_incomestatementquarter
            WHERE qfs_symbol_id = (SELECT qfs_symbol FROM params)
            ORDER BY period_end_date DESC
            LIMIT 1
        ) isq ON tc.qfs_symbol = isq.qfs_symbol_id
        WHERE tc.qfs_symbol = (SELECT qfs_symbol FROM params)
          AND tc.last_close_price IS NOT NULL
    ),
    equity_calc AS (
        SELECT
            b0
            + ((sustainable_ebit * (1 - tax_rate) - wacc * noa0) / (1 + wacc))
            + ((sustainable_ebit * (1 - tax_rate) - wacc * noa0) / ((1 + wacc) * wacc))
            AS equity_val_total,
            sustainable_ebit * (1 - tax_rate) - wacc * noa0 AS residual_earnings,
            sustainable_ebit * (1 - tax_rate) AS net_operating_profit,
            avg_noa, b0
        FROM calc_vals, noa_b0, params
    ),
    implied AS (
        -- Solve market_cap = b0 + RE/(1+wacc) + RE/((1+wacc)(wacc - g)) for g:
        --   X = (1+wacc)(market_cap - b0) - RE ,  g = wacc - RE / X
        -- A solution with g < wacc exists only if RE and X have the same sign (negative g shrinks the continuing
        -- value towards 0 but never changes its sign). Otherwise implied growth is undefined → NULL
        -- (previously -0.01 or a value above wacc). See penman_core/SPEC.md §6.
        SELECT
            CASE
                WHEN residual_earnings / NULLIF((1+wacc) * (mc.market_cap - b0) - residual_earnings, 0) > 0
                THEN wacc - residual_earnings / ((1+wacc) * (mc.market_cap - b0) - residual_earnings)
            END AS implied_growth
        FROM equity_calc, market_cap mc, params
    ),
    rnoa AS (
        SELECT CASE WHEN avg_noa > 0 THEN net_operating_profit / avg_noa ELSE NULL END AS rnoa
        FROM equity_calc
    )
    SELECT
        CASE 
            WHEN (SELECT shares_diluted FROM shares) > 0
            THEN equity_val_total / (SELECT shares_diluted FROM shares)
            ELSE -1
        END AS equity_val_per_share,
        ec.equity_val_total,
        i.implied_growth,
        r.rnoa
    FROM equity_calc ec
    CROSS JOIN rnoa r
    LEFT JOIN implied i ON true;
    """
    with conn.cursor() as cur:
        cur.execute(query, (qfs_symbol, tax_rate, wacc, fx_rate, nr_years_avg_rev, nr_years_avg_op_margin))
        result = cur.fetchone()
        conn.commit()

         # if equity val could not be computed we return dummy values
        if result is None:
            return (-1, -1, 1000, 0)
        else:
            return result


def equity_val_penman_ttm(conn, qfs_symbol, fx_rate, wacc=WACC, tax_rate=TAX_RATE):
    """
    Compute equity value according to penman (based on sustainable ebit of TTM)
    """
    query = """
    WITH params AS (
        SELECT
            %s::text AS qfs_symbol,
            %s::float AS tax_rate,
            %s::float AS wacc
    ),
    fx AS (
        SELECT %s::float AS rate  -- trading currency per 1 unit of reporting currency, see get_fx_rates()
    ),
    interim AS (
        SELECT operating_income, period_end_date,
               ROW_NUMBER() OVER (ORDER BY period_end_date DESC) AS rn
        FROM quickfs_dj_incomestatementquarter, params
        WHERE qfs_symbol_id = params.qfs_symbol
    ),
    freq AS (
        -- rows per year: 4 for quarterly reporters, 2 for semi-annual reporters (gap between the two latest periods)
        SELECT CASE
                 WHEN (MAX(period_end_date) FILTER (WHERE rn = 1) - MAX(period_end_date) FILTER (WHERE rn = 2))
                      BETWEEN 75 AND 105 THEN 4
                 WHEN (MAX(period_end_date) FILTER (WHERE rn = 1) - MAX(period_end_date) FILTER (WHERE rn = 2))
                      BETWEEN 165 AND 200 THEN 2
               END AS n
        FROM interim
    ),
    ttm_rows AS (
        -- the interim periods covering the last 12 months; empty if they don't span about one year
        SELECT i.*
        FROM interim i, freq
        WHERE i.rn <= freq.n
          AND ((SELECT period_end_date FROM interim WHERE rn = 1)
               - (SELECT period_end_date FROM interim WHERE rn = freq.n))
              BETWEEN CASE freq.n WHEN 4 THEN 250 ELSE 150 END
                  AND CASE freq.n WHEN 4 THEN 300 ELSE 200 END
    ),
    calc_vals AS (
        -- SUM(operating_income) is a raw absolute amount (unlike the annual version's
        -- avg_revenue * avg_op_margin), so it needs direct conversion here.
        -- Sums the last 12 months only: 4 quarters, or 2 half-years for semi-annual reporters.
        SELECT
            -- NULL if the operating income of one of these periods is missing (a partial sum is not a year).
            CASE WHEN COUNT(operating_income) = COUNT(*) THEN SUM(operating_income) END
                * (SELECT rate FROM fx) AS sustainable_ebit
        FROM ttm_rows
    ),
    noa_b0 AS (
        WITH ranked AS (
            -- NOA is only meaningful if both totals are reported (missing totals count as 0 in the stored value)
            SELECT CASE WHEN total_assets IS NOT NULL AND total_liabilities IS NOT NULL
                        THEN net_operating_assets END AS net_operating_assets,
                   total_equity, period_end_date,
                   ROW_NUMBER() OVER (ORDER BY period_end_date DESC) AS rn
            FROM quickfs_dj_balancesheetquarter, params
            WHERE qfs_symbol_id = params.qfs_symbol
        ),
        bs_freq AS (
            -- rows per year from the gap between the two latest balance sheets; unknown → 4
            SELECT COALESCE(CASE
                     WHEN (MAX(period_end_date) FILTER (WHERE rn = 1) - MAX(period_end_date) FILTER (WHERE rn = 2))
                          BETWEEN 165 AND 200 THEN 2
                   END, 4) AS n
            FROM ranked
        )
        SELECT
            -- noa0: newest balance sheet, same date as b0 -> used for the valuation
            MAX(CASE WHEN rn = 1 THEN net_operating_assets END) * (SELECT rate FROM fx) AS noa0,
            -- avg_noa: average of today and one year ago -> used for RNOA only.
            -- Only today's value if the balance sheet of one year ago is missing.
            CASE WHEN MAX(CASE WHEN rn = 1 THEN net_operating_assets END) IS NOT NULL
                 THEN AVG(CASE WHEN rn IN (1, 1 + (SELECT n FROM bs_freq)) THEN net_operating_assets END)
            END * (SELECT rate FROM fx) AS avg_noa,
            MAX(CASE WHEN rn = 1 THEN total_equity END) * (SELECT rate FROM fx) AS b0
        FROM ranked
    ),
    shares AS (
        SELECT shares_diluted
        FROM quickfs_dj_incomestatementquarter, params
        WHERE qfs_symbol_id = params.qfs_symbol
          AND period_end_date = (
              SELECT MAX(period_end_date)
              FROM quickfs_dj_incomestatementquarter, params
              WHERE qfs_symbol_id = params.qfs_symbol
          )
    ),
    market_cap AS (
        SELECT tc.last_close_price * isq.shares_diluted AS market_cap
        FROM quickfs_dj_tradedcompanies tc
        JOIN (
            SELECT qfs_symbol_id, shares_diluted
            FROM quickfs_dj_incomestatementquarter
            WHERE qfs_symbol_id = (SELECT qfs_symbol FROM params)
            ORDER BY period_end_date DESC
            LIMIT 1
        ) isq ON tc.qfs_symbol = isq.qfs_symbol_id
        WHERE tc.qfs_symbol = (SELECT qfs_symbol FROM params)
          AND tc.last_close_price IS NOT NULL
    ),
    equity_calc AS (
        SELECT
            b0
            + ((sustainable_ebit * (1 - tax_rate) - wacc * noa0) / (1 + wacc))
            + ((sustainable_ebit * (1 - tax_rate) - wacc * noa0) / ((1 + wacc) * wacc))
            AS equity_val_total,
            sustainable_ebit * (1 - tax_rate) - wacc * noa0 AS residual_earnings,
            sustainable_ebit * (1 - tax_rate) AS net_operating_profit,
            avg_noa, b0
        FROM calc_vals, noa_b0, params
    ),
    implied AS (
        -- Solve market_cap = b0 + RE/(1+wacc) + RE/((1+wacc)(wacc - g)) for g:
        --   X = (1+wacc)(market_cap - b0) - RE ,  g = wacc - RE / X
        -- A solution with g < wacc exists only if RE and X have the same sign (negative g shrinks the continuing
        -- value towards 0 but never changes its sign). Otherwise implied growth is undefined → NULL
        -- (previously -0.01 or a value above wacc). See penman_core/SPEC.md §6.
        SELECT
            CASE
                WHEN residual_earnings / NULLIF((1+wacc) * (mc.market_cap - b0) - residual_earnings, 0) > 0
                THEN wacc - residual_earnings / ((1+wacc) * (mc.market_cap - b0) - residual_earnings)
            END AS implied_growth
        FROM equity_calc, market_cap mc, params
    ),
    rnoa AS (
        SELECT CASE WHEN avg_noa > 0 THEN net_operating_profit / avg_noa ELSE NULL END AS rnoa
        FROM equity_calc
    )
    SELECT
        CASE 
            WHEN (SELECT shares_diluted FROM shares) > 0
            THEN equity_val_total / (SELECT shares_diluted FROM shares)
            ELSE -1
        END AS equity_val_per_share,
        ec.equity_val_total,
        i.implied_growth,
        r.rnoa
    FROM equity_calc ec
    CROSS JOIN rnoa r
    LEFT JOIN implied i ON true;
    """
    with conn.cursor() as cur:
        cur.execute(query, (qfs_symbol, tax_rate, wacc, fx_rate))
        result = cur.fetchone()
        conn.commit()

        #print('')

        # if equity val could not be computed we return dummy values
        if result is None:
            return (-1, -1, 1000, 0)
        else:
            return result

def is_financial_industry(industry):
    """
    True for banks, insurers, asset managers and other balance-sheet financials. Their deposits, policy
    reserves and client funds land in operating liabilities, so NOA (often strongly negative) does not
    measure operating capital and the Penman residual operating income model does not apply.
    Insurance brokers, exchanges/financial data, fintech and equity REITs have real operating assets
    and keep their Penman valuation. Industry names come with inconsistent spacing ("Banks-Regional",
    " Banks - Regional"), hence the substring match.
    """
    if not industry:
        return False
    name = industry.strip().lower()
    if 'insurance broker' in name:
        return False
    return any(key in name for key in (
        'bank',              # Banks - Regional/Diversified, Banking Services, Investment Banking & ...
        'insurance',         # Life, P&C, Reinsurance, Specialty, Diversified
        'capital markets',
        'asset management',
        'credit services',
        'mortgage',          # Mortgage Finance, REIT - Mortgage
        'financial conglomerates',
    ))


def valuation_basis(industry):
    """
    How residual earnings are measured. Fixed by the industry label, never by which method looks better:
      "operating"  RE from operating income and net operating assets: the normal case
      "equity"     RE from net income and book value: Credit Services. Borrowing is part of a lender's
                   product, so operations and financing cannot be separated.
      None         banks, insurers and other financials: no residual earnings
    """
    if industry and 'credit services' in industry.lower():
        return 'equity'
    if is_financial_industry(industry):
        return None
    return 'operating'


# Required residual earnings (Penman)
#
# Full model:
#   V = B0 + RE_1/(1+r) + RE_2/((1+r)*(r-g))
#
# Assume no growth (g = 0) and constant residual earnings (RE_1 = RE_2 = RE):
#   V = B0 + RE/(1+r) + RE/((1+r)*r)
#
# Combine the two terms:
#   RE/(1+r) * (1 + 1/r)  =  RE/(1+r) * (1+r)/r  =  RE/r
#
#   V = B0 + RE/r
#
# Set V to the value needed for the margin of safety and solve for RE:
#   V_target    = market_cap / (1 - MoS)
#   RE_required = r * (V_target - B0)
#
# In words: whatever the target value exceeds book value by must be earned every year as profit above
# the required return r. RE_required can be negative: the price is then so far below book value that
# the company may earn less than r and still be worth V_target.
#
# Actual residual earnings (see valuation_basis):
#   operating:  RE = operating_income * (1 - tax) - r * NOA0
#   equity:     RE = net_income - r * B0
#
# Company passes if RE_actual >= RE_required.
#
# B0 and NOA0: newest balance sheet. All amounts in trading currency; missing FX rate -> NULL.

def required_residual_earnings(market_cap, b0, mos, r=WACC):
    if market_cap is None or b0 is None:
        return None
    return r * (market_cap / (1 - mos) - b0)


def actual_residual_earnings_operating(operating_income, noa0, r=WACC, tax_rate=TAX_RATE):
    if operating_income is None or noa0 is None:
        return None
    return operating_income * (1 - tax_rate) - r * noa0


def actual_residual_earnings_equity(net_income, b0, r=WACC):
    if net_income is None or b0 is None:
        return None
    return net_income - r * b0


RESIDUAL_EARNINGS_COLUMNS = (
    'valuation_basis',
    'residual_earnings_50_mos',
    'residual_earnings_30_mos',
    'residual_earnings_ttm',
    'residual_earnings_3y_avg',
    'residual_earnings_ttm_operating',
    'residual_earnings_ttm_equity',
    're_method_diff',
    're_methods_disagree',
)


def residual_earnings_from_inputs(basis, market_cap, b0, noa0, op_income_ttm, op_income_3y, net_income_ttm, net_income_3y):
    """
    Dict with RESIDUAL_EARNINGS_COLUMNS. All inputs in trading currency, None = missing.
    residual_earnings_ttm / _3y_avg use the method of `basis`. The last four entries compare both methods
    on the last 12 months; they are for information only and never change which method is used.
    """
    result = dict.fromkeys(RESIDUAL_EARNINGS_COLUMNS)
    result['valuation_basis'] = basis
    if basis is None:
        return result

    required_50 = required_residual_earnings(market_cap, b0, MOS_HIGH)
    ttm_operating = actual_residual_earnings_operating(op_income_ttm, noa0)
    ttm_equity = actual_residual_earnings_equity(net_income_ttm, b0)

    result['residual_earnings_50_mos'] = required_50
    result['residual_earnings_30_mos'] = required_residual_earnings(market_cap, b0, MOS_LOW)
    if basis == 'equity':
        result['residual_earnings_ttm'] = ttm_equity
        result['residual_earnings_3y_avg'] = actual_residual_earnings_equity(net_income_3y, b0)
    else:
        result['residual_earnings_ttm'] = ttm_operating
        result['residual_earnings_3y_avg'] = actual_residual_earnings_operating(op_income_3y, noa0)

    result['residual_earnings_ttm_operating'] = ttm_operating
    result['residual_earnings_ttm_equity'] = ttm_equity
    if ttm_operating is not None and ttm_equity is not None and market_cap:
        # share of the market cap; divided by r it is the gap between the two valuations
        result['re_method_diff'] = (ttm_equity - ttm_operating) / market_cap
        # 1/0 instead of a boolean: the screener filter only compares numbers
        result['re_methods_disagree'] = int((ttm_equity >= required_50) != (ttm_operating >= required_50))
    return result


def compute_residual_earnings(conn, qfs_symbol, industry, fx_rate):
    """Reads the inputs of one company, converts them to trading currency and applies the formulas above."""
    basis = valuation_basis(industry)
    if basis is None or fx_rate is None:
        return residual_earnings_from_inputs(basis, *[None] * 7)

    query = """
    WITH params AS (
        SELECT %s::text AS qfs_symbol
    ),
    interim AS (
        SELECT operating_income, net_income_available_to_shareholders AS net_income, shares_diluted, period_end_date,
               ROW_NUMBER() OVER (ORDER BY period_end_date DESC) AS rn
        FROM quickfs_dj_incomestatementquarter, params
        WHERE qfs_symbol_id = params.qfs_symbol
    ),
    freq AS (
        -- rows per year, same rule as in equity_val_penman_ttm
        SELECT CASE
                 WHEN (MAX(period_end_date) FILTER (WHERE rn = 1) - MAX(period_end_date) FILTER (WHERE rn = 2))
                      BETWEEN 75 AND 105 THEN 4
                 WHEN (MAX(period_end_date) FILTER (WHERE rn = 1) - MAX(period_end_date) FILTER (WHERE rn = 2))
                      BETWEEN 165 AND 200 THEN 2
               END AS n
        FROM interim
    ),
    ttm_rows AS (
        -- the interim periods covering the last 12 months; empty if they don't span about one year
        SELECT i.*
        FROM interim i, freq
        WHERE i.rn <= freq.n
          AND ((SELECT period_end_date FROM interim WHERE rn = 1)
               - (SELECT period_end_date FROM interim WHERE rn = freq.n))
              BETWEEN CASE freq.n WHEN 4 THEN 250 ELSE 150 END
                  AND CASE freq.n WHEN 4 THEN 300 ELSE 200 END
    ),
    ttm AS (
        -- NULL if one of the periods is missing: a partial sum is not a year
        SELECT CASE WHEN COUNT(operating_income) = COUNT(*) THEN SUM(operating_income) END AS operating_income,
               CASE WHEN COUNT(net_income) = COUNT(*) THEN SUM(net_income) END AS net_income
        FROM ttm_rows
    ),
    annual AS (
        -- NULL unless all three years are there
        SELECT CASE WHEN COUNT(operating_income) = 3 THEN AVG(operating_income) END AS operating_income,
               CASE WHEN COUNT(net_income) = 3 THEN AVG(net_income) END AS net_income
        FROM (
            SELECT operating_income, net_income_available_to_shareholders AS net_income
            FROM quickfs_dj_incomestatementannual, params
            WHERE qfs_symbol_id = params.qfs_symbol
            ORDER BY period_end_date DESC
            LIMIT 3
        ) y
    ),
    balance AS (
        SELECT total_equity AS b0,
               CASE WHEN total_assets IS NOT NULL AND total_liabilities IS NOT NULL
                    THEN net_operating_assets END AS noa0
        FROM quickfs_dj_balancesheetquarter, params
        WHERE qfs_symbol_id = params.qfs_symbol
        ORDER BY period_end_date DESC
        LIMIT 1
    )
    SELECT
        (SELECT tc.last_close_price FROM quickfs_dj_tradedcompanies tc, params WHERE tc.qfs_symbol = params.qfs_symbol)
            * (SELECT shares_diluted FROM interim WHERE rn = 1) AS market_cap,
        (SELECT b0 FROM balance),
        (SELECT noa0 FROM balance),
        (SELECT operating_income FROM ttm),
        (SELECT operating_income FROM annual),
        (SELECT net_income FROM ttm),
        (SELECT net_income FROM annual);
    """
    with conn.cursor() as cur:
        cur.execute(query, (qfs_symbol,))
        market_cap, *reported = cur.fetchone()
    conn.commit()

    # shares must be known, as for penman_per_share. The price is already in trading currency.
    market_cap = market_cap or None
    return residual_earnings_from_inputs(
        basis, market_cap, *[v * fx_rate if v is not None else None for v in reported])


def update_prices(conn, qfs_symbols, valuation_date):
    query = """
    UPDATE quickfs_dj_valuation v
    SET price = tc.last_close_price
    FROM quickfs_dj_tradedcompanies tc
    WHERE v.qfs_symbol_id = tc.qfs_symbol
        AND v.valuation_date = %s
        AND v.price IS NULL
        AND tc.qfs_symbol = ANY(%s);
    """
    with conn.cursor() as cur:
        # psycopg2 expects a tuple for parameters
        cur.execute(query, (valuation_date, qfs_symbols))
    
    conn.commit()

VALUATION_COLUMNS = (
    'qfs_symbol_id',
    'valuation_date',
    'epv_business',
    'epv_per_share',
    'epv_business_ttm',
    'epv_per_share_ttm',
    'penman_equity',
    'penman_g',
    'penman_per_share',
    'penman_equity_ttm',
    'penman_g_ttm',
    'penman_per_share_ttm',
    'rnoa',
    'rnoa_ttm',
) + RESIDUAL_EARNINGS_COLUMNS


def value_company(conn, qfs_symbol, industry, fx_rate):
    """All values of one company in the order of VALUATION_COLUMNS, without symbol and date."""
    epv_business = epv_equity = epv_business_ttm = epv_equity_ttm = None
    equity_val_per_share = equity_val_total = implied_growth = rnoa = None
    equity_val_per_share_ttm = equity_val_total_ttm = implied_growth_ttm = rnoa_ttm = None

    # Without an exchange rate nothing can be compared with the price - everything stays NULL
    if fx_rate is not None:
        epv_equity, epv_business = compute_epv(conn, qfs_symbol, fx_rate)
        epv_equity_ttm, epv_business_ttm = compute_epv_ttm(conn, qfs_symbol, fx_rate)
        # Penman (and RNOA) not meaningful for financials - store NULL rather than a misleading value
        if not is_financial_industry(industry):
            equity_val_per_share, equity_val_total, implied_growth, rnoa = equity_val_penman(conn, qfs_symbol, fx_rate)
            equity_val_per_share_ttm, equity_val_total_ttm, implied_growth_ttm, rnoa_ttm = equity_val_penman_ttm(conn, qfs_symbol, fx_rate)

    residual_earnings = compute_residual_earnings(conn, qfs_symbol, industry, fx_rate)

    return (
        epv_business,
        epv_equity,
        epv_business_ttm,
        epv_equity_ttm,
        equity_val_total,
        implied_growth,
        equity_val_per_share,
        equity_val_total_ttm,
        implied_growth_ttm,
        equity_val_per_share_ttm,
        rnoa,
        rnoa_ttm,
        *[residual_earnings[column] for column in RESIDUAL_EARNINGS_COLUMNS],
    )


def save_valuations(conn, rows):
    """A second run on the same day replaces the values of the first one (price is refilled by update_prices)."""
    updates = ', '.join(f'{c} = EXCLUDED.{c}' for c in VALUATION_COLUMNS[2:])
    query = f"""
        INSERT INTO quickfs_dj_valuation ({', '.join(VALUATION_COLUMNS)})
        VALUES %s
        ON CONFLICT (qfs_symbol_id, valuation_date)
        DO UPDATE SET {updates}, price = NULL
    """
    with conn.cursor() as cur:
        execute_values(cur, query, rows)
    conn.commit()


def main():
    conn = psycopg2.connect(host=os.environ['DB_HOST'], database=os.environ['POSTGRES_DB'], user=os.environ['POSTGRES_USER'], password=os.environ['POSTGRES_PASSWORD'], port=os.environ['DB_PORT'])

    print('START MIGRATE_VALUATION_DATA')
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT qfs_symbol, industry FROM quickfs_dj_tradedcompanies WHERE has_new_financials = true;")
            industries = dict(cur.fetchall())
        qfs_symbols = list(industries)
        fx_rates = get_fx_rates(conn)

        missing_fx = [s for s in qfs_symbols if fx_rates.get(s) is None]
        print(f'[FX] {len(missing_fx)} of {len(qfs_symbols)} companies without currency or exchange rate, '
              f'valuation left empty. First ones: {missing_fx[:20]}')

        today = datetime.today().strftime('%Y-%m-%d')
        valuation_data = [
            (qfs_symbol, today) + value_company(conn, qfs_symbol, industries[qfs_symbol], fx_rates.get(qfs_symbol))
            for qfs_symbol in qfs_symbols
        ]

        print('start insert query: ')
        if valuation_data:
            save_valuations(conn, valuation_data)

        #update price in valuation model
        print('start update prices')
        update_prices(conn, qfs_symbols, today)
    finally:
        conn.close()


if __name__ == '__main__':
    main()
