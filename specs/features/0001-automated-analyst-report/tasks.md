# TASKS 0001: Automated analyst report

| Status | Created | Spec | Plan |
| :--- | :--- | :--- | :--- |
| Draft | 2027-01-01 | [spec.md](spec.md) | [plan.md](plan.md) |

## How to work with this file

- Work from top to bottom. No task needs a task that comes after it.
- A task is done only when its "Done when" is met. Then change `[ ]` to `[x]`.
- **Before ticking a task, compare every part of its "Done when" with a proof** (a test, a file or the output of a command). Write the proof in a line "**Checked:**" below it. If one part has no proof, the task stays open.
- If a part can't be met as written, say so in the same line, with the reason and what was checked instead.
- **All earlier tests must still pass** before a task is ticked.
- Don't change `spec.md` or `plan.md` while building. If one of them is wrong, stop and ask.
- Write down surprises and decisions in `implementation_notes.md` in this folder.

**Short names**

| Name | Meaning |
| :--- | :--- |
| Package | `value-investing-backend/valueinvesting/penman_report/` |
| Tests | `value-investing-backend/tests/penman_report/` |
| Activate Python | In `value-investing-backend/`: `source tests/.venv/bin/activate`, once per terminal |
| Run the tests | In `value-investing-backend/`: `pytest tests/penman_report -p no:django` |
| Run a command | In `value-investing-backend/valueinvesting/`: `python -m penman_report <command>` |
| GDEV v3 | The approved reference report (data as of 28 December 2026) |

Tests never use the internet. They use saved answers from the SEC and EODHD. Tests that call the real services are marked `live` and run only on request.

---

## Preparation

- [x] **T01: Save the GDEV v3 reference files.** *(Patrick)* Put `GDEV report v3.pdf` and the unpacked `GDEV report v3 source.zip` into `value-investing-backend/tests/penman_report/fixtures/gdev_v3/`. The zip comes from the chat "Automated Penman value investing report" of 29 December 2026.
  - **Needs:** nothing
  - **Done when:** the folder contains the PDF (30 pages), the `.tex` file and every image that the `.tex` file uses.
  - **Checked:** PDF has 30 pages; the `.tex` file, `sources.tex` and all 11 images it uses are there.

## Stage A: Calculation core (no AI)

### A1. Foundation

- [x] **T02: Create the package.** Empty package with a command line, test folder, Pydantic in `requirements.txt`, and `runs/` in `.gitignore` and `.dockerignore`.
  - **Needs:** nothing
  - **Done when:** `python -m penman_report --help` ends without an error, a test proves that the package loads without Django, and `git check-ignore` confirms that a file in `runs/` is ignored.
  - **Checked:** `--help` ends with 0; `test_loads_without_django`, `test_runs_are_ignored_by_git`.

- [x] **T03: Define the evidence format.** Pydantic models for facts and claims: type, value, unit, period, publication date, source, location, reliability.
  - **Needs:** T02
  - **Done when:** `test_schemas_evidence.py` passes: a valid fact and a valid claim are accepted; a missing source, an unknown field and a wrong type are each rejected, and the message names the field.
  - **Checked:** `test_valid_entries`, `test_missing_source`, `test_unknown_field`, `test_wrong_type`; each message starts with the name of the field.

- [x] **T04: Define the case format.** Models for line types, decisions with the seven targets and `none`, drivers, scenarios, information risk, storyline, section links and deviations.
  - **Needs:** T03
  - **Done when:** `test_schemas_case.py` passes: one valid example per model is accepted; an unknown target (`debt`), a judgement without a reason, a decision to change the tax rate and a deviation without both values are rejected.
  - **Checked:** `test_valid_example` and `test_every_kind_has_an_example` (10 kinds), `test_other_targets_are_rejected` (also `debt`, `tax_rate`), `test_judgement_needs_a_reason`, `test_deviation_needs_both_values`.

- [x] **T05: Define the formats of results, review and command answers.**
  - **Needs:** T04
  - **Done when:** `test_schemas_results.py` passes: a result without formula, inputs or unit is rejected, and every command answer has status, result, errors and next step.
  - **Checked:** `test_result_must_be_complete`, `test_result_needs_at_least_one_input`, `test_every_command_gives_the_same_kind_of_answer`.

- [x] **T06: Create and track runs.** Commands `new <ticker> --date <data date>` and `status`. Every command also writes one line to the run log `log.jsonl`: time, command, entry, result and error.
  - **Needs:** T05
  - **Done when:** `test_state.py` passes: two runs for the same ticker get separate folders; `status` names the next step; changing `case.json` makes all later checks invalid, but not the evidence check; a successful and a failed command each add exactly one line to the log, and the log never contains an API key.
  - **Checked:** `test_two_runs_get_separate_folders`, `test_status_names_the_next_step`, `test_a_new_decision_makes_later_checks_invalid`, `test_every_command_adds_one_line_to_the_log`, `test_no_api_key_in_the_log_or_the_answer`.

- [x] **T07: Add entries through commands.** `add evidence`, `add decision`, `add review`.
  - **Needs:** T06
  - **Done when:** `test_add.py` passes: a valid entry is saved; an invalid entry leaves the file unchanged byte for byte; a duplicate ID is rejected; a file that was broken by hand is reported by the next command; a rejected entry appears in the log with its reason.
  - **Checked:** `test_valid_entries_are_saved` (evidence, decision, review), `test_an_invalid_entry_changes_nothing`, `test_duplicate_id`, `test_a_file_broken_by_hand_is_reported`, `test_a_rejected_entry_is_in_the_log`.

### A2. Calculations

The worked example of the procedure, Bean & Co, is the common test case.

- [x] **T08: Compute the agent's own formulas.** `calculate/formula_calculator.py`.
  - **Needs:** T05
  - **Done when:** `test_formula_calculator.py` passes: `max_exposure * probability` with 50 and 0.40 gives 20. Each of these is rejected with its own message: unreadable formula, function call, missing input, unused input, typed number, units that don't fit, probability above 1, expected cost above the maximum.
  - **Checked:** `test_lawsuit`; `test_rejected_with_its_own_message` covers all eight cases and five more. By agreement, the number 1 may be typed.

- [x] **T09: Reformulate the balance sheet.** `calculate/reformulate.py`.
  - **Needs:** T05
  - **Done when:** `test_reformulate.py` passes: Bean & Co gives NOA 760, NFO 0, noncontrolling interest 60 and book value 700; cash of 100 is split into 80 and 20; stakes of 10%, 30% and 80% are treated by size; a line without a type, a line used twice and a total that doesn't match the reported book value are errors.
  - **Checked:** `test_bean_and_co`, `test_cash_is_split`, `test_stakes_by_size`, `test_line_used_twice`, `test_total_must_match_the_filing`. A line without a type is reported as open and stops the balance sheet (`test_line_without_a_type`), because the case is often unfinished at that point; in `check case` it is an error.

- [x] **T10: Calculate value and reverse-engineer ReOI.** `calculate/valuation.py`: in one direction from ReOI to value and margin of safety, in the other from the price to the required and the priced ReOI.
  - **Needs:** T09
  - **Done when:** `test_valuation.py` passes: Bean & Co gives ReOI 29 and value 990; a price of 6.215 with a 50% margin of safety needs a value of 12.43; putting the required ReOI back into the formula gives the target value.
  - **Checked:** `test_bean_and_co`, `test_gdev_needs_twice_its_price`, `test_required_reoi_gives_the_target_value`.

- [x] **T11: Apply corrections and calculate lasting profit.** `calculate/corrections.py`.
  - **Needs:** T08, T10
  - **Done when:** `test_corrections.py` passes for Bean & Co: lasting profit is 105; financial liabilities +20 give book value 680 and value 970; operating assets −20 leave the value at 990; operating assets −20 with lasting profit −2 give 970; target `none` changes nothing; values before and after the corrections are both stored.
  - **Checked:** `test_lasting_profit_of_bean_and_co`, `test_a_correction_of_20`, `test_one_finding_with_two_effects`, `test_target_none_changes_nothing`; the first version is compared in the same tests.

- [x] **T12: Test the drivers and build the grid.** `calculate/drivers.py`.
  - **Needs:** T10
  - **Done when:** `test_drivers.py` passes: four Good is known; three Good and one Weak is partly known; two Good and two Weak is uncertain; one Good is uncertain; a driver with hardly any effect is known. Each cell of the grid equals the direct calculation for that combination.
  - **Checked:** `test_rating` (eight combinations), `test_hardly_any_effect_means_known`, `test_grid`.

- [x] **T13: Calculate scenarios and probability of loss.** `calculate/scenarios.py`.
  - **Needs:** T10
  - **Done when:** `test_scenarios.py` passes: the five GDEV v3 scenarios (values 0, 0.55, 8.70, 10.88, 19.07 with 10, 25, 25, 20, 20%) give a weighted value of 8.30 and a probability of loss of 35%; probabilities that don't add up to 100% are rejected; no value per share is below zero.
  - **Checked:** `test_gdev_v3_with_the_exact_values`, `test_probabilities_must_add_up`, `test_value_is_never_below_zero`.

- [x] **T14: Apply the decision rules.** `calculate/decision.py`: price, risk and information.
  - **Needs:** T11, T13
  - **Done when:** `test_decision.py` passes: a margin of exactly 50% and a loss probability of exactly 30% still allow "invest"; 49.9% or 31% don't; a scenario that threatens survival or high information risk blocks "invest"; if two treatments lead to different decisions, the more cautious one counts and both are stored.
  - **Checked:** `test_rules`, `test_survival_and_information_risk`, `test_the_more_cautious_treatment_counts`.

- [x] **T15: Connect everything in the command `calculate`.**
  - **Needs:** T07, T08–T14
  - **Done when:** `test_calculate.py` passes: a complete Bean & Co run creates `results.json`; running it twice gives identical files; every result can be followed back to evidence or a judgement; changing one judgement updates everything that depends on it; a half-finished case is calculated as far as possible.
  - **Checked:** `test_complete_run`, `test_twice_gives_the_same_file`, `test_every_result_leads_back_to_evidence_or_a_judgement`, `test_changing_a_judgement_updates_everything`, `test_half_finished_case`.

- [x] **T16: Compare with the stock screener.** Same inputs for our code and for `migrate_valuation_data.py`.
  - **Needs:** T10
  - **Done when:** `test_screener_match.py` passes: required ReOI, actual ReOI and value per share are equal for Bean & Co. Differences that come from the rules (such as the treatment of stakes) are listed in `implementation_notes.md`.
  - **Checked:** `test_same_results`, and `test_same_as_the_stock_screener` with Travelzoo; the differences are in the notes of block A2.

### A3. Proof with GDEV

- [x] **T17: Write the GDEV v3 evidence and case by hand.** Fixtures `gdev_v3/evidence.json` and `gdev_v3/case.json`, taken from the report and its source.
  - **Needs:** T01, T15
  - **Done when:** `test_gdev_v3.py` passes: USD 12.43 required, 35.81 as reported, 10.88 on lasting profit, 0.55 on the latest quarter, margin of safety 43%, probability of loss 35%, weighted value USD 8.30, decision "watch". No number is hard-coded in the package.
  - **Checked:** `test_values_per_share_in_the_spec`, `test_percentages_and_decision_in_the_spec`, `test_no_number_of_gdev_in_the_package`.

- [x] **T18: Check the evidence.** Command `check evidence`.
  - **Needs:** T07, T17
  - **Done when:** `test_check_evidence.py` passes: the GDEV evidence passes; removing one annual report names exactly that report; a company with half-year reports isn't asked for quarterly ones; two sources with different values are shown as a conflict.
  - **Checked:** `test_gdev_passes`, `test_a_missing_annual_report_is_named`, `test_half_year_reporters_are_not_asked_for_quarters`, `test_conflict_between_sources`.

- [x] **T19: Check the case.** Command `check case`.
  - **Needs:** T17
  - **Done when:** `test_check_case.py` passes: the GDEV case passes. Five broken copies each fail with the right message: a section without connections, an unanswered central question, a judgement without evidence, a line without a type, a missing scenario.
  - **Checked:** `test_gdev_passes`, `test_broken_copies_fail_with_the_right_message` (the five cases and five more).

**Result of Stage A:** the GDEV valuation can be reproduced from two files with one command.

## Stage B: Collect and render

### B1. Collect

- [x] **T20: Find out what the SEC provides.** Short investigation, no product code. It can start at any time.
  - **Needs:** nothing
  - **Done when:** `sec-findings.md` in this folder lists, for GDEV and one US company, the last five annual reports and the last four interim reports, each with its link and "figures as data: yes or no". For each way of reading, one figure is confirmed against the filing.
  - **Checked:** `sec-findings.md` lists nine reports per company, each with a direct link; one figure per way of reading is confirmed. *First ticked too early: the direct links were missing and two entries were only seen at EODHD. Completed on 2027-01-01.*

- [x] **T21: Read documents the user provides.** `collect/base.py`, `collect/user_file.py` and the command `add document`.
  - **Needs:** T07
  - **Done when:** `test_collect_user_file.py` passes: a PDF and an HTML filing are stored and can be searched; every piece of text has a page or a section; an unreadable file gives a clear error.
  - **Checked:** `test_pdf` (30 pages), `test_html`, `test_every_passage_has_a_place`, `test_unreadable_files`; a real HTML filing of 2 MB in `test_download_and_search`.

- [x] **T22: Find and download SEC filings.** `collect/sec.py`, first part.
  - **Needs:** T20, T21
  - **Done when:** `test_collect_sec.py` passes with saved answers: for GDEV (20-F, 6-K) and a US company (10-K, 10-Q), the last five annual and all later interim reports are found; filings after the data date are ignored. The `live` test downloads one filing.
  - **Checked:** `test_gdev`, `test_us_company`, `test_filings_after_the_data_date_are_ignored`; `test_live` ran against the SEC on 2027-01-01.

- [x] **T23: Turn SEC figures into evidence.** `collect/sec.py`, second part.
  - **Needs:** T17, T22
  - **Done when:** `test_sec_figures.py` passes: GDEV's yearly revenue, operating income and equity are equal to the figures in the v3 fixture; each fact names its filing, period and location; figures that exist only as text are listed for the agent and not guessed.
  - **Checked:** `test_gdev_years_match_the_report`, `test_gdev_equity_of_every_year`, `test_the_half_year_that_is_missing_in_the_collected_data_of_the_sec` (filing, period, location), `test_reports_without_data_are_listed_for_the_agent`. Report v3 shows no yearly equity, so equity is compared with EODHD; `test_five_years_of_noa_as_in_the_chart_of_the_report` compares NOA with the report. *First ticked too early: equity wasn't compared. Completed on 2027-01-01.* The test with 48 companies showed more mistakes, which are corrected (`test_other_companies.py`).

- [x] **T24: Get prices, shares and peers.** `collect/eodhd.py`, using the existing `EODHD_API_TOKEN`.
  - **Needs:** T07
  - **Done when:** `test_collect_eodhd.py` passes with saved answers: the GDEV price on the data date is 6.215; currency and date are stored; a value that differs from a filing is stored as a conflict, and the filing counts; the token never appears in a file or a message.
  - **Checked:** `test_price_of_gdev` (6.215, USD, 24 December), `test_a_difference_to_the_filing_is_a_conflict_and_the_filing_counts` (a real one: operating income 2022), `test_the_token_is_in_no_message`, `test_the_token_is_in_no_fact`, `test_the_token_is_nowhere` (all files and the log). "Price on the data date" means the last close **before** the data date, see the notes.

- [x] **T25: Connect everything in the command `collect`.**
  - **Needs:** T18, T22–T24
  - **Done when:** `test_collect.py` passes: running it twice creates no duplicates; if one source fails, the others are still saved and the failure is named. In a real run for GDEV, `check evidence` names no missing annual or interim report.
  - **Checked:** `test_twice`, `test_sec_fails`, `test_eodhd_fails`, `test_one_part_of_eodhd_fails`, `test_no_report_of_gdev_is_missing`; a real run for GDEV on 2027-01-01 (`test_live`) found all eight reports. The check still asks the agent to read the third quarter, which exists only as text. Also run with 47 other tickers, see the notes.

- [x] **T25b: Calculate operating income if a company doesn't report it.** New decision `operating_income`. *(Added on 2027-01-01, approved by Patrick.)*
  - **Needs:** T25
  - **Done when:** `test_operating_income.py` passes: with lines instead of a reported figure, Bean & Co has the same value as before; without the decision, `calculate` asks for it and lists the lines; a figure of EODHD alone isn't used; the decision is refused if the company reports an operating income. With real data, ExxonMobil, Realty Income and Deere get a figure for the last twelve months and for each year.
  - **Checked:** `test_same_result_as_reported`, `test_without_the_decision_the_agent_is_asked`, `test_a_data_provider_is_not_enough`, `test_not_allowed_if_the_company_reports_it`. Real data on 2027-01-01: ExxonMobil 56.5 billion, Realty Income 2.5 billion, Deere 9,246 million. EODHD isn't the proof, only a second opinion: for Deere it has the same figure, for ExxonMobil another one (`test_a_difference_to_eodhd_is_a_question_not_an_error`).

- [x] **T25c: Handle two currencies and receipts (ADS).** *(Added on 2027-01-01, as the procedure requires.)*
  - **Needs:** T25
  - **Done when:** `test_currencies.py` passes: if the price is in another currency, all results stay the same and the values per share are also given in the trading currency; a missing or reversed exchange rate stops the calculation; receipts are counted correctly, and their ratio counts only if two independent ways agree. With real data, the ratio is checked for at least 50 receipts.
  - **Checked:** `test_the_currency_changes_no_decision`, `test_both_currencies_are_shown`, `test_missing_or_turned_around`, `test_receipts_are_counted`, `test_ratio_in_words`, `test_two_ways_must_agree`, `test_receipt_that_the_numbers_contradict`. Real data on 2027-01-02 for 57 receipts: 54 settled by at least two ways, 3 left open for the agent (Mizuho, FEMSA, ING).

### B2. Render

- [x] **T26: Run LaTeX in Docker.** `render/Dockerfile`.
  - **Needs:** T01
  - **Done when:** one command turns the unchanged GDEV v3 source into a PDF on the Mac without LaTeX installed, and the PDF has the same number of pages and the same text as the reference PDF. If Tectonic fails, a full LaTeX image is used and noted.
  - **Checked:** `test_the_approved_report_comes_out_the_same` passed on Patrick's Mac on 2027-01-02: 30 pages, the same text on each page. Command: `python -m penman_report.render.latex <file>.tex --to <file>.pdf`. Tectonic gives 31 pages, so the image contains normal LaTeX, see the notes.

- [x] **T27: Create the template and the command `build`.** Markdown sections become LaTeX in the GDEV layout.
  - **Needs:** T19, T26
  - **Done when:** `test_build.py` passes: a short Bean & Co case becomes a PDF with the parameter table, the contents, seven sections and appendix A1 to A11 in the right order; special characters (`%`, `&`, `$`, `_`) are shown correctly; `build` refuses to run if `check case` hasn't passed.
  - **Checked:** `test_all_parts_in_the_right_order`, `test_first_page`, `test_build_refuses_before_the_case_is_checked`, `test_clear_messages` (12 cases), `test_real_pdf` (order, special characters, tables and formulas in the PDF) and `test_a_long_table_continues_on_the_next_page`. The two PDF tests ran on 2027-01-02 with the LaTeX version and the script of the Docker image; on the Mac they run with `-m docker`.

- [ ] **T28: Turn IDs into numbers and references.** `render/references.py`.
  - **Needs:** T27
  - **Done when:** `test_references.py` passes: `{{evidence:…}}` and `{{result:…}}` show the right number with unit and rounding; if the reports are in another currency than the price, every amount appears in both, the trading currency first; every reference in the PDF jumps to an existing place; the entry for a calculated value shows formula, inputs and reasons; the same source gets the same number everywhere.

- [ ] **T29: Create the standard tables.** `render/tables.py`.
  - **Needs:** T28
  - **Done when:** `test_tables.py` passes: every table the procedure requires is created from the GDEV fixture, each number equals `results.json` or `evidence.json`, and an extra row added by the agent doesn't change the design.

- [ ] **T30: Create the standard charts.** `render/charts.py`.
  - **Needs:** T28
  - **Done when:** `test_charts.py` passes: every chart the procedure requires is created from the GDEV fixture and from Bean & Co, the plotted values equal the results, and the same input gives the same image.

- [ ] **T31: Check the report.** Command `check report`.
  - **Needs:** T28
  - **Done when:** `test_check_report.py` passes: a correct report passes. Each broken copy fails and names the place: a number without an ID, an unknown ID, a missing section, a broken reference, an open point that isn't marked as unsupported.

- [ ] **T32: Rebuild the GDEV v3 report from its files.** The texts of v3 become section files with IDs instead of numbers.
  - **Needs:** T29–T31
  - **Done when:** the report is built from `evidence.json`, `case.json` and the section texts only; `check report` passes; a test finds all key numbers of v3 in the PDF; **Patrick** confirms the layout on a side-by-side comparison of the pages.

**Result of Stage B:** everything except the thinking works without AI.

## Stage C: Skill and full run

Each method file is tested with a real run in a **new** Claude session, so that only the skill guides the agent. The company is GDEV, with data date 28 December 2026. The agent must not see the v3 report or its fixtures.

- [ ] **T33: Generate the format descriptions for the skill.** New command `formats`, which writes them from the Pydantic models.
  - **Needs:** T07
  - **Done when:** `test_formats.py` passes: the files in the skill equal the output of the command, and every example in them is accepted by the models.

- [ ] **T33b (optional): Trace the agent with LangSmith.** Install the [LangSmith plugin for Claude Code](https://docs.langchain.com/langsmith/trace-claude-code). *(Patrick creates the account and enters the API key.)*
  - **Needs:** nothing. No other task depends on it
  - **Done when:** a short test session appears in LangSmith with its tool calls and token numbers, and `git check-ignore .claude/settings.local.json` confirms that the key can't be committed.

- [ ] **T34: Write `SKILL.md` and `method/1-collect.md`.**
  - **Needs:** T25, T33
  - **Done when:** the request "Create an analyst report for GDEV" starts the skill, and the session passes `check evidence` without further help. Every fact added by the agent has a source and a location. With Mizuho (MFG), whose receipt ratio the code can't settle, a second session finds it or records where it looked.

- [ ] **T35: Write `2-business.md` and `3-reverse-engineer-reoi.md`.**
  - **Needs:** T34
  - **Done when:** a new session completes Sections 2 and 3: the central question is recorded, every line of the balance sheet has a type and the total matches the reported book value. Every line sorted differently from v3 is listed with the agent's reason.

- [ ] **T36: Write `4-accounting.md`.**
  - **Needs:** T35
  - **Done when:** a new session completes Section 4: every check of Steps 4.1 and 4.2 has a recorded answer, every correction has evidence, a reason and an effect, and the run finds the two judgements that move GDEV most (old prepayments and advertising). The value without each correction is shown.

- [ ] **T37: Write `5-drivers.md`, `6-risk.md` and `7-verdict.md`.**
  - **Needs:** T36
  - **Done when:** a new session goes from Section 2 to Section 7 and passes `check case`. At least one later section uses a result from each earlier one, and the verdict answers the central question.

- [ ] **T38: Write `writing.md`.** Also measure the first complete run.
  - **Needs:** T32, T37
  - **Done when:** the analysis from T37 becomes a PDF that passes `check report`; the executive summary has at most two pages; the free section names what decides the case, the strongest counter-argument and the effect in value per share. Tokens (from LangSmith or Claude Code) and the duration of each step (from the run log) are recorded in `implementation_notes.md`.

- [ ] **T39: Add the second AI agent.** `reviewer.md` and the way back into the loop.
  - **Needs:** T38
  - **Done when:** in three copies of a finished case, each with one planted error (a liability counted twice, a contradiction between two sections, a formula that divides instead of multiplies), the second agent finds all three. An overturned judgement leads back to the loop, and after two rounds the item is marked as unsupported.

- [ ] **T40: Handle interruptions and missing reports.**
  - **Needs:** T38
  - **Done when:** a session stopped after Section 4 continues with Section 5 in a new session; two runs at the same time don't change each other's files; with one annual report removed, the agent asks for exactly that report, and without an answer it continues and the report names the gap.

- [ ] **T41: Compare runs.** Command `compare`.
  - **Needs:** T32
  - **Done when:** `test_compare.py` passes: for two GDEV cases that differ in one judgement, the command names that judgement and its effect on value and decision. It also lists lines sorted differently and facts that appear in only one run, and uses the run logs to name the first step where the runs differ.

- [ ] **T42: Run GDEV three times.** Three new sessions with the same data date.
  - **Needs:** T39–T41
  - **Done when:** `compare` shows for all three runs: the same decision, the same figures from filings, the same sections, standard tables and charts, and each value per share on lasting profit within 10% of the middle value. If not, clarify the rule that caused the difference, raise the procedure version and repeat.

**Result of Stage C:** one request creates a complete, repeatable GDEV report.

## Stage D: Other companies

- [ ] **T44: Industrial company that files with the SEC.** *(Patrick chooses the company.)*
  - **Needs:** T42
  - **Done when:** the run passes all checks; anything new in the code or the skill applies to the company type, and all earlier tests still pass. The NOA charts are correct for a company with positive NOA.

- [ ] **T45: Cyclical company that files with the SEC.** *(Patrick chooses the company.)*
  - **Needs:** T42
  - **Done when:** the run passes all checks; anything new in the code or the skill applies to the company type, and all earlier tests still pass. The report states whether the latest profit is above or below the average of the cycle.

- [ ] **T46: Company outside the SEC.** Suggestion: 11 bit studios (Warsaw). The user provides the reports.
  - **Needs:** T42
  - **Done when:** the run passes all checks, and the code in `calculate/`, `checks/` and `render/` is unchanged. Currency and accounting standard are shown correctly.

- [ ] **T43: Lender that files with the SEC.** *(Moved to the end: low priority.)* Suggestion: LexinFintech (LX).
  - **Needs:** T42
  - **Done when:** the run passes all checks. Anything new in the code or the skill applies to the company type, and all GDEV and Bean & Co tests still pass.

- [ ] **T47: Final check against the spec.**
  - **Needs:** T43–T46
  - **Done when:** every acceptance criterion in `spec.md` is ticked with a link to its test or report, and a test confirms that no company name or ticker appears in the package or the skill.

---

## What can run in parallel

| After | At the same time |
| :--- | :--- |
| Start | T01, T02 and T20 |
| T05 | T08 and T09 |
| T10 | T12, T13 and T16 |
| T07 | T21, T24 and T33 |
| T28 | T29, T30 and T31 |
| T42 | T44, T45 and T46; T43 comes last |

## Where each acceptance criterion is tested

| Criterion in the spec | Task |
| :--- | :--- |
| GDEV results are reproduced | T17 |
| Every number traces back to its source | T15, T28, T31 |
| The same figure is the same everywhere | T28, T31 |
| Three runs, same decision, within 10% | T42 |
| The cause of a different decision can be found | T41 |
| Lender, industrial and cyclical company | T43–T45 |
| Every section is connected | T19 |
| The verdict answers the central question | T19, T37 |
| Second AI agent challenges the judgements | T39 |
| Free section | T38 |
| Company outside the SEC | T46 |
| A missing source is named, nothing is invented | T18, T40 |
| Failed checks are listed, unsupported after two rounds | T31, T39 |
| An interrupted run continues | T40 |
| Two runs at the same time | T06, T40 |
