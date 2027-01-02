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
