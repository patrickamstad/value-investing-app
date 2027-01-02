# Implementation notes 0001

Surprises and decisions made while building. Newest block last.

## Block A1: Foundation (T02–T07), 2027-01-01

**Files that are not in the plan**

- `files.py`: reads and writes the JSON files of a run. `add` works here.
- `run_log.py`: writes `log.jsonl` and removes API keys.

**Decisions**

- `add … --replace` changes an existing entry, for example when the agent changes its mind about a line. Without it, a used ID is rejected.
- `add decision` rejects a reference to evidence that isn't saved yet. This enforces the rule "save first, then use".
- Every entry has a `kind` (such as `finding` or `scenario`), so the code knows which format applies. The examples in the plan don't show it.
- The facts about the company (currency, accounting standard, reporting frequency and so on) are an evidence entry of the kind `company`.
- Statements by analysts and short sellers can't be saved as facts, only as claims.
- A check becomes invalid as soon as a file it covers changes. The code compares fingerprints of the files.
- Pydantic is fixed at 2.11.10. Newer versions need a newer `typing_extensions` than the one in `requirements.txt`.

**Open for later**

- None.

## Block A2: Calculations (T08–T16), 2027-01-01

**Files that are not in the plan**

- `calculate/book.py`: collects the results. Each one is stored with its formula, its numbers and its inputs. It also holds the fixed parameters and finds the newest fact or the last twelve months.
- `calculate/run.py`: runs the calculations in the right order.

**Decisions**

- Our own formulas and the agent's formulas use the same calculator. So every result shows its formula, and units are checked everywhere.
- The agent may type only the number 1 into a formula (agreed with Patrick), as in `sales * (1 - cost_share)`.
- Limits are recognised by the name of an input: a name with `probability` must be between 0 and 1; a result can't be higher than an input that starts with `max`.
- Amounts for `lasting_profit` are after tax.
- Items next to operating income can be kept, removed or **added**. "Added" is for income that is not in operating income, such as the profit of a 20–50% stake.
- A correction that can't be calculated yet stops the valuation on lasting profit. Otherwise the value would look finished.
- `calculate` also shows value and decision **without each correction** and for each alternative treatment (names start with `without.` and `alternative.`).
- An alternative treatment can be marked as equally valid. If the decisions differ, the more cautious one counts.
- After an error, `results.json` holds only what could be calculated. Old numbers never stay behind.
- "Watch" or "pass": the code can't know whether a condition could still be met, so the agent states it in the verdict (`can_still_be_met`).

**Readings of the procedure**

- Medium information risk: the cautious scenarios are the latest pace and the stress case, not the severe one (agreed with Patrick and added to procedure v2.1).
- A stake of exactly 20% or 50% counts as a 20–50% stake.

**Names the code looks for in the evidence** (`concept`): `operating_income`, `sales`, `share_price`, `share_count`, `noncontrolling_interest`. The collectors and the method files have to use them.

**Comparison with the stock screener (T16):** required ReOI, actual ReOI, total value and value per share are equal for the same inputs. Differences that remain by design:

| | Stock screener | Report |
| :--- | :--- | :--- |
| Stakes in other companies | All financial | 20–50% belongs to the business, under 20% is financial |
| Corrections | None | Safe balance sheet and lasting profit |
| Source of the figures | Data provider | Filings first |

**Open for later**

- T24, T46: price and report in different currencies, and ADS ratios, aren't supported yet. The code stops with a message about units.
- T43: lenders need their own calculation.

## Block A3: Proof with GDEV (T01, T17–T19), 2027-01-01

**What the real data showed.** Bean & Co couldn't show these mistakes:

- "As reported" must leave out the partly owned studios. The code had included them.
- GDEV reports a half-year plus a single quarter. The code could only combine full years, nine months or four quarters. It now combines any mix of periods.
- Income from a stake can be an average, so a profit item may point to an own calculation.
- Rounded figures aren't enough. With figures rounded to 0.1M, values per share differ by one or two cents. The balance sheet and the half-year profit are therefore the exact figures of the 6-K, in thousands.

**About the GDEV fixture** (`fixtures/gdev_v3/evidence.json`, `case.json`)

- Balance sheet and half-year profit were read from the filing and add up to its totals. All other figures come from report v3.
- The publication date of the tender offer's final result is approximate. Some names of sections are ours, not those of the filing. Don't use the fixture as a source for a new report.
- "Latest quarter" depends on the last digit: USD 0.02M of profit moves the value by one cent. Old prepayments at the pace of the third quarter (USD 41.1M) are taken from the report as they are.
- Third-quarter operating profit isn't a line in the release. Report v3 adds it up from rounded lines. T23 has to decide how such sums are recorded.

**Second real company:** Travelzoo, with its figures from the SEC filings. It has a loss, negative book value, other owners in a subsidiary and quarterly reports.

**Decisions**

- `check evidence` asks for the annual reports of the last five years and the latest interim report, but only if they are due: annual and half-year reports after 120 days, quarterly reports after 75 days.
- A report that can't be found is recorded as an entry of the kind `gap`. The run then continues.
- If two sources differ by more than 0.5%, the check shows it as a conflict. This isn't an error; the filing counts.
- `calculate` needs a passed evidence check. `check case` also fails if `results.json` is older than the decisions.
- `check case` needs at least the scenarios latest pace, stress and upside, and at most five in total.

## T20: What the SEC provides, 2027-01-01

See [sec-findings.md](sec-findings.md). The dates of GDEV's annual reports and its operating profit for 2025 (71,131 thousand) in the fixture are now those of the SEC.

## T21: Documents provided by the user, 2027-01-01

- `add document` saves the file and its text in passages. A PDF has pages, a web page has sections. Filings rarely use real headings, so bold lines such as "Note 17" start a new section.
- **New command `search`**, which isn't in the plan: it finds a text in all documents and names page or section. Without it, the agent would have to read whole filings.
- PDF, HTML and text files can be read. A scan without text and a PDF with a password are rejected with a clear message. Text recognition exists in the `analyst_reports` app and can be connected later.
- The contact address for the SEC comes from the setting `SEC_CONTACT` in `valueinvesting/.env`. It is never in the code.

## T22 and T23: SEC filings and their figures, 2027-01-01

**Files that are not in the plan:** `collect/web.py` (downloads with pauses and a second try), `collect/sec_figures.py` (figures as evidence), `settings.py` (keys and contact address).

**How a 6-K is recognised as a report.** Neither its form nor its file names help: TSMC files board decisions as `boardx…`, Canadian National its results as `a2026q3mda`. So the text decides: it must name a period and contain several words such as revenue or net income. If several filings report on the same period, those with the fullest text count.

Checked with the live SEC, besides GDEV and Travelzoo: Lexin, Apple, Berkshire Hathaway, Canadian National and TSMC. Lexin showed a mistake: its third quarter was overlooked at first. It is now a test.

**Balance sheet lines.** The code starts at the total and goes down as long as the parts add up. If a part is missing in the data, the sum itself is the line.

**Corrected figures.** The same figure appears in several filings. The newest filing counts. If an important figure was changed (revenue, operating income, net income, operating cash flow), the older version stays as "as first reported".

**Known limits**

- Canadian companies (40-F) publish their yearly figures in a 6-K. Only the newest year is found there.
- Amended annual reports (10-K/A, 20-F/A) are ignored.
- A company without a line for operating income (for example some banks and insurers) gets no `operating_income`. `check evidence` then reports it.
- The 1,251 thousand in GDEV's balance sheet that the fixture called "mainly tax" is an indemnification asset. The name is corrected; the value and its treatment stay the same.

**Saved answers.** `tests/penman_report/fixtures/sec/` holds real answers (2.6 MB). `saved_answers.py` explains how to refresh them. Tests with the real SEC run with `-m live`.

## Check of all finished tasks, 2027-01-01

Every part of every "Done when" of T01 to T23 was compared with a proof. The proofs are in `tasks.md` under "Checked". Two tasks had been ticked too early and are complete now:

- **T20:** the direct links to the filings were missing, and two entries were only seen at EODHD.
- **T23:** GDEV's equity wasn't compared. Report v3 shows no yearly equity, so the five years are compared with EODHD. Net operating assets of the five years are compared with the report.

## T24 and T25: EODHD and the command collect, 2027-01-01

**Files that are not in the plan:** `collect/run.py` (calls all sources, writes the entry about the company).

**Decisions**

- **Share price:** the last close **before** the data date. The close of the data date doesn't exist before the evening, so a run in the morning would give another result than one in the evening. For GDEV and 28 December 2026 this is 6.215 (24 December), as in report v3. The close of 28 December was 6.7301.
- **Nothing from the future:** EODHD always sends its newest figures. Everything that wasn't public on the data date is left out. If EODHD has no usable filing date, 120 days are assumed for a year and 75 for a quarter. One exception: peers are chosen by today's market value.
- **Figures to compare:** revenue, operating income and operating cash flow of five years. If they differ from the filing, `check evidence` shows a conflict and the filing counts. GDEV 2022 is a real example: 117.2 million at EODHD, 18.8 million in the filing.
- **Operating income only from EODHD:** allowed, but `check evidence` names it under `only_from_data_provider`.
- **Peers:** the ten companies of the same industry and market with the closest market value; the five with the closest sales are taken. This is only a suggestion. For Travelzoo, for example, it isn't very good. The agent can choose its own with `--peers DDI.US,PLTK.US`.
- **Found, but not read:** some reports exist only as text. `check evidence` now says "is there, but its figures aren't in the evidence yet" instead of "is missing". The agent has to read them before the run goes on.
- **Repeating `collect`** never changes what is there, also not corrections by the agent. It only adds what was missing, for example after a source failed.

**Known limits**

- The number of shares at EODHD is usually an average of the quarter. For GDEV it is 18,176,000; report v3 used 18,119,494 after the buyback. The agent should look for recent buybacks and share issues.
- Receipts (ADS) and a price in another currency than the reports are recognised and named under `attention`. They still can't be calculated.
- Companies that don't file with the SEC, such as 11 bit studios, get price, shares and peers automatically. Their reports have to come from `add document`.
- `calculate` reports a line without a type as open, not as an error (T09), because the case is often unfinished at that point. In `check case` it is an error.

## Test with 48 companies, 2027-01-01

Patrick asked not to fit the code only to GDEV. `collect` and `check evidence` ran for 48 tickers: large and small, US and foreign, banks, insurers, property companies, different fiscal years and currencies, a recent IPO, and four companies that don't file with the SEC.

**Result for the 44 companies at the SEC:** no report is missing, and every newest balance sheet adds up.

| Result of `check evidence` | Number | Companies |
| :--- | :--- | :--- |
| Passes at once | 25 | AAPL, ARM, BTI, CAKE, CAT, COST, CROX, DE, DNUT, DUK, F, GOOGL, KO, MELI, MO, MSFT, NVDA, PLD, RDDT, SHOP, SNOW, T, TZOO, UL, WMT |
| The newest report exists only as text; the agent has to read it | 13 | ASML, BABA, CNI, GDEV, HMC, LX, NIO, NVO, SAP, SHEL, SPOT, TM, TSM |
| The reports show no operating income | 6 | BRK.B, JPM, O, PGR, SYF, XOM (and SHEL, which is in the row above) |

Companies outside the SEC: for NESN.SW, VOD.LSE and 11B.WAR, price, shares and peers are found, and the check names every report that has to be added. EODHD doesn't cover Tokyo (7203.TSE).

**Mistakes that only other companies showed, all corrected:**

| Mistake | Seen at |
| :--- | :--- |
| Deductions such as depreciation were added instead of subtracted | JPMorgan, Realty Income |
| One of two minority interests was lost | Walmart, Krispy Kreme |
| Revenue without other income such as membership fees | Walmart, Berkshire |
| Sums weren't found, because newer filings have them inside the schema file | Microsoft, Alibaba, Toyota |
| Assets and liabilities in two tables weren't found | Toyota, Honda, TSMC |
| Lines that are only given by business area were missing | Berkshire, Deere, Caterpillar, AT&T |
| Two legal entities in one filing | Prologis |
| British layout without a total of liabilities and equity (found on 2027-01-02) | Rio Tinto |
| No history after a new holding company | ExxonMobil |
| Wrong end of the fiscal year at the SEC | Alibaba |
| Figures of Canadian companies are in another form | Canadian National |
| Half-year and quarterly reports weren't recognised | Novo Nordisk, Shell, Unilever |
| A quarter was called missing although a newer annual report is there | Apple, Costco |
| Years before the first annual report were called missing | Reddit |
| Other share classes and foreign listings were suggested as peers | Berkshire, Vodafone, Nestlé |

Each has a small test in `test_other_companies.py`. Fourteen of the real companies can be checked again with `-m live`.

**New checks, so that such mistakes can't stay hidden:** the newest balance sheet has to add up; liabilities must not be there only as a total; profit must not be older than the newest report. Older balance sheets that don't add up are listed (Berkshire 2021 is the only one).

**Open**

- Banks and insurers need their own calculation (T43, moved to the end). `collect` warns about them.
- If a company has several share classes, the number of shares comes from EODHD. The check says so.

## T25b and T25c: Operating income, currencies and receipts, 2027-01-01

- **Operating income:** `plan.md` describes the decision. A figure only counts as reported if it is in the report of the last full year. Deere, for example, uses the name only for its segments in some years.
- **Income statements** are now also recognised if they have no line for operating income.
- **Exchange rate:** unit such as `CNY per USD`. The calculator works with units, so a reversed rate is noticed.
- **Calculation in the currency of the reports.** Results that start with `trading.` are the same values per share in the currency of the price.
- **Procedure:** it says "USD first". The code uses "the trading currency first", which is the same for US shares. For a share in Warsaw, it is the zloty.
- **Receipts:** Patrick doubted that the text of the annual report is reliable, and he was right. In a test with 60 foreign companies, the text alone was wrong or contradicted for three: Baidu (the text also describes old ratios), DoubleDown ("twenty ADSs representing one share") and Mizuho (the report says 2, the numbers of shares give 0.2). Now two of three ways must agree, see `plan.md`. EODHD has no field for the ratio, but its number of receipts and the price on the home exchange give two independent ways.
- **Ordinary shares that EODHD calls a receipt,** such as ASML, are recognised.
- **Number of shares:** the newest report counts, no longer the newer average of EODHD. If both differ by more than 15%, the run stops. Example: Rio Tinto's report counts only one of its two listed companies.
- **Entries of the agent with the field `answers`** mean that it examined the question. The check then accepts them.
- **Calculated operating income:** `calculate` shows years that differ from EODHD by more than 5% under `look_into`.
- **A strange number in a filing:** the data of Alibaba's annual report 2026 give 1.86 billion ordinary shares, the year before 18.47 billion. A digit seems to be missing. The new check notices it, and the agent has to look it up in the text.

## T26: LaTeX in Docker, 2027-01-01

- **Not Tectonic, but pdfTeX.** The approved report was made with pdfTeX 1.40.25. Compiled with it, all 30 pages are identical. Tectonic works with XeTeX, which gives 31 pages with other line breaks. So the image uses Ubuntu 24.04 with TeX Live 2023, the same version as the original.
- **Size:** the image needs about 500 MB of space, and the first build takes a few minutes. Later runs take a few seconds.
- **Safety:** the files go in and the PDF comes out through a pipe. The container sees no folder of the computer, has no internet and can't start other programs.
- **Files:** `render/Dockerfile`, `render/compile.sh`, `render/latex.py`.

## Outage of the SEC, 2027-01-02

Mass tests with six downloads at the same time led to a pause by the SEC (status 429). A normal run stays well below the limit. Two things were corrected: the message now says to wait ten minutes and repeat the command, and facts that need the annual report (receipts, number of shares) aren't saved half-finished.

## Receipts: what the agent does if the ratio isn't clear, 2027-01-02

`check evidence` stops and tells the agent what each source says and where to look: Item 12 of the 20-F, the investor pages of the company, the depositary bank. The agent adds the ratio with its source and the field `answers`. If nobody knows it, the agent adds the entry with a text instead of a value. The run then uses the number of receipts of EODHD, and the check names it under `only_from_data_provider`.

## T27: Template and build, 2027-01-02

- **One file per part:** `sections/1.md` to `7.md` and `A1.md` to `A10.md`. A11 (sources) is written by the code.
- **Titles are fixed** in `render/structure.py`. In the text, the agent writes only `## 2.1`; the code adds the title and checks that no sub-section is missing. This keeps every report in the same structure.
- **The decision in the executive summary** comes from the results, not from the text. So the text can't say something else than the calculation.
- **Markdown:** only what a report needs, see the top of `render/markdown.py`. We wrote the small converter ourselves, because ready-made ones produce HTML, and a wrong entry has to give a clear message with file and line.
- **Version in the title:** run `-a` is v1, `-b` is v2 and so on. Runs of another date start at v1 again.
- **The first page** follows the order of the procedure and shows the procedure version. Report v3 didn't have this row yet.
