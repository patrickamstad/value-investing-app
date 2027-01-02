# PLAN 0001: Automated analyst report

| Status | Created | Spec | Related ADRs |
| :--- | :--- | :--- | :--- |
| Draft | 2027-01-01 | [spec.md](spec.md) | None yet, see [Decisions to record](#decisions-to-record) |

## Approach

One Claude skill guides the run. A new Python package, written from scratch, does everything that must be exact. Files in one folder per run connect the steps.

| Building block | Task | Location |
| :--- | :--- | :--- |
| **Skill** | Order of the steps, method per section, writing rules | `.claude/skills/penman-report/` |
| **`penman_report`** | Calculations, collecting, file formats, checks, charts, PDF, commands | `value-investing-backend/valueinvesting/penman_report/` |
| **Run folder** | Evidence, judgements, results and documents of one run | `penman_report/runs/<ticker>/<run-id>/`, ignored by Git |

Until the web application follows in its own spec, the skill runs in Claude Code on the Mac. It needs internet access to the SEC and EODHD, and Docker for the PDF.

### How the skill runs the workflow

The image in the spec shows five steps. The skill is the written version of that image: `SKILL.md` tells the agent which step comes next, which method file to read and which command to run. The commands do the exact work and refuse to continue if something is missing.

The timeline below shows one run from top to bottom. Each column shows where something comes from: external sources, our skill, Claude (the agent), our code or the run folder. The pink text follows one example, a lawsuit, through the loop.

![Timeline of one report run: 13 steps across external sources, skill, Claude, code and run folder, with a loop for Sections 2 to 7](run-timeline.png)

The same flow as a table:

| Step in the image | What the agent does | What the code does | File that results |
| :--- | :--- | :--- | :--- |
| **Start** | Runs `new GDEV` | Creates the run folder | `state.json` |
| **1. Collect** | Runs `collect`, reads the notes of the filings, adds facts the code could not read | Fetches filings and prices; `check evidence` looks for gaps | `evidence.json` |
| **2. Reason** | Works through Sections 2 to 7 in order. For each: reads its method file, decides, writes the decision down | Checks that each entry is complete | `case.json` |
| **3. Calculate** | Runs `calculate` after each section and reads the result before going on | Computes all values; `check case` tests the whole case | `results.json` |
| **4. Write** | Writes the text of each section, with placeholders for numbers | `build` fills in numbers, tables and charts, and creates the PDF | `sections/`, `report.pdf` |
| **5. Check** | Starts the second AI agent, which questions the key judgements | `check report` tests numbers, structure and references | `review.json` |

Steps 2 and 3 form a loop: decide, calculate, look at the result, go on. If a fact is missing, the agent collects it and continues (see [New evidence during the analysis](#new-evidence-during-the-analysis)). If the second agent overturns a judgement, it goes back to step 2, at most twice. After that, the item is marked as unsupported.

### Who decides and who calculates

**The agent decides what a number means and what to do with it. The code does the arithmetic.**

| Kind of calculation | Example | Agent | Code |
| :--- | :--- | :--- | :--- |
| **Standard:** the same for every company | Value per share, required ReOI, totals | Supplies the inputs | Contains the formula and computes it |
| **Own:** needed only for this case | Expected cost of a lawsuit | Writes the formula, its inputs and the reason in `case.json` | Computes it and stores it in `results.json` |
| **Scratch:** to explore an idea | "Is this item large enough to matter?" | Calculates freely | Not involved. The number can't enter the report until it is recorded as an own calculation |

So the agent is free to calculate. It only can't put a number into the report that nobody can recompute.

**Example 1: sorting the balance sheet (Step 3.2).** The agent decides what each line is, because this needs reading the notes: "customer prepayments" is operating, "notes payable" is financial. The code never guesses from the name of a line.

1. Evidence holds the balance sheet as reported.
2. The agent gives every line a type in `case.json`: operating, financial, cash, stake in another company (with its percentage) or noncontrolling interest. Unclear lines get a reason and a source.
3. The code applies the fixed rules to these types (cash 80/20, stakes by size) and adds up NOA, NFO and CSE.
4. The code checks that every line is used exactly once and that NOA − NFO − NCI equals the reported book value.

**Example 2: challenging the book value (Step 4.1).** A note mentions a lawsuit with a maximum exposure of 50. The agent reads the case and expects 40% of it to be paid. It records:

```json
{
  "id": "lawsuit_x",
  "label": "Expected cost of the lawsuit",
  "question": "Is a liability missing from the balance sheet?",
  "formula": "max_exposure * probability",
  "inputs": {
    "max_exposure": "evidence:note_17_exposure",
    "probability": { "judgement": 0.40, "label": "Share we expect to be paid", "reason": "First court decided against the company" }
  },
  "effects": [{ "target": "financial_liabilities", "direction": "increase" }]
}
```

The code computes 20 and raises the financial liabilities by 20. Book value and value each fall by 20, because both are calculated from the parts of the balance sheet.

**Example 3: lasting profit (Step 4.2).** The agent marks each unusual item as "remove" or "keep", with a reason. The code adds and subtracts the items, applies the tax and shows the value with and without each one.

### Companies that report no operating income

Some companies, such as ExxonMobil, show only sales, costs and profit before tax. Then the agent chooses the lines that belong to the business, and the code adds them up:

```json
{
  "kind": "operating_income",
  "add": ["evidence:revenue_2025", "evidence:interest_expense_2025"],
  "subtract": ["evidence:costs_and_expenses_2025"],
  "left_out": { "evidence:equity_income_2025": "Income from stakes is added in Step 4.2.1" },
  "reason": "Interest is a cost of financing, so it is taken out of the costs"
}
```

- The code calculates the last twelve months and every full year, each with its formula and its lines.
- The choice is visible in the report, and the second AI agent can question it.
- If the company reports an operating income, this decision is refused. Corrections are then made with profit items.
- A figure of EODHD is never used instead, because nobody can see what it contains.

### Two currencies and receipts

The reports and the share price can be in different currencies. For Alibaba, the reports are in Chinese yuan (CNY) and the price is in US dollars.

| Question | Answer |
| :--- | :--- |
| Who gets the exchange rate? | The code, from EODHD, for the same day as the share price. The agent never looks it up or types it |
| In which currency do we calculate? | In the currency of the reports. Only the share price is converted, once |
| What does the report show? | Both, as the procedure requires: first the trading currency, then the reporting currency, with one exchange rate and its date on page 1 |
| What about earlier years? | The same single rate, so that growth and margins don't change through the currency |

**Receipts (ADS):** what trades in New York is often a receipt that stands for several shares. The code finds the ratio in up to three independent ways. It counts only if two of them agree; otherwise the agent has to find out.

| Way | Example: Alibaba |
| :--- | :--- |
| Words in the annual report | "each representing eight Ordinary Shares": 8 |
| Ordinary shares in the report ÷ receipts at EODHD | 0.75, because the data of the report contain a wrong number |
| Price of the receipt ÷ price of the share at home | 7.98 |

### No source is the truth

EODHD makes mistakes, and so do the data of filings. So no source is believed without a second look:

- **The filing counts first,** because we can open it and check. This is also true for the number of shares, even if EODHD has a newer one.
- **A difference is a question, not a correction.** The code shows both figures and never replaces ours by the one of EODHD.
- **The agent looks for the reason.** Examples: a write-down that EODHD leaves out, a line that we forgot, a split, a second class of shares. It saves what it found, with its source.
- **If something important contradicts,** such as the number of shares by more than 15%, the run stops until the agent has found out which one is right.

### What a decision can change

The agent isn't limited to a list of cases. It can find any problem, but each finding must say **which input of the valuation it changes**. There are only seven, because value per share is calculated from nothing else:

| Target | Example of a finding |
| :--- | :--- |
| `operating_assets` | Inventory can't be sold at its book value |
| `operating_liabilities` | Customer prepayments are too high |
| `financial_assets` | An unlisted stake is worth less than stated |
| `financial_liabilities` | A lawsuit, a guarantee, a pension deficit |
| `noncontrolling_interest` | Other owners hold a larger part of a subsidiary |
| `lasting_profit` | A gain that won't come back |
| `share_count` | Shares already issued but missing in the reported count (options count as a financial liability, as in the procedure) |

- **One finding can have several effects.** Overvalued inventory can lower operating assets and lasting profit. Each effect can have its own amount.
- **The agent never changes book value or value directly.** The code derives both, so the balance sheet always balances.
- **A finding without a number is allowed.** It goes into the storyline, the scenarios or the information risk.
- **If nothing fits,** the agent records the finding with the target `none` and explains why. It doesn't change the value, the report shows it as an open point, and we decide whether the code needs something new.
- **Drivers and scenarios** have their own format: sales, margin, asset turnover and probability.

Required return, growth, tax rate and margin of safety can't be changed by a finding. They are the same for every company.

### Formulas the agent may write

Allowed are plus, minus, times, divide, brackets and named inputs. Anything more complex becomes a tested function in the code. Before computing, the code checks:

- The formula can be read and uses only the allowed operations.
- Every name has an input, and every input is used.
- Every input has a source or a reason. A number typed into the formula is rejected.
- The units fit together.
- Typical limits hold: a probability is between 0 and 1, an expected cost is not above the maximum cost.

If a check fails, the agent gets a clear message and corrects the formula. Nothing is saved until it is valid. After three failed attempts, the item is marked as unsupported.

The code can't tell whether a valid formula makes sense. The second AI agent questions that.

The result repeats the formula and the labels of its inputs, so it can be understood without opening another file:

```json
{
  "id": "lawsuit_x",
  "label": "Expected cost of the lawsuit",
  "formula": "max_exposure * probability",
  "calculation": "50 * 0.40",
  "value": 20,
  "unit": "USD millions",
  "inputs": {
    "max_exposure": { "value": 50, "label": "Maximum cost of the lawsuit", "from": "evidence:note_17_exposure" },
    "probability": { "value": 0.40, "label": "Share we expect to be paid", "from": "judgement", "reason": "First court decided against the company" }
  }
}
```

### Structured input and output

Every exchange between agent and code follows a fixed format, defined once as Pydantic models in `schemas.py`.

- **Agent to code:** the agent doesn't edit the JSON files itself. It passes each entry to a command (`add evidence`, `add decision`, `add review`). The command validates it and saves it only if it is valid. Unknown fields, missing fields and wrong types are rejected.
- **Code to agent:** every command answers in the same structure: status, result, errors and the next allowed step.
- **Files:** each file is validated again whenever a command reads it, so a manual change can't slip through unnoticed.
- **Instructions:** the format descriptions in the skill are generated from the same models, so they can't drift apart.

The structure is strict, the content is free: question, reason and storyline are ordinary text. The report text in `sections/` stays Markdown, and only its IDs are checked.

### Where a number lives

Reported numbers are in `evidence.json`, computed ones in `results.json`. The reformulated balance sheet is computed, so it is a result:

| File | Example |
| :--- | :--- |
| `evidence.json` | Customer prepayments: 100, as reported |
| `case.json` | "Customer prepayments are operating, because..." |
| `results.json` | Operating assets, operating liabilities, NOA, NFO |

- **Section 3** sorts the balance sheet once. The code stores the result, for example `noa.reported`.
- **Section 4** adds the corrections. The code stores a second version next to the first, for example `noa.safe`.
- **Sections 5 to 7** only read these values.

If a decision changes, `calculate` computes everything again from the evidence and the decisions. No old number can stay behind.

### New evidence during the analysis

Step 1 collects the basics that every report needs. The agent can fetch more at any point in the loop, for example the margins of two more competitors in Section 5. Three rules apply:

1. **Save first, then use.** A new fact is in `evidence.json`, with its source and the question it answers, before a decision builds on it.
2. **Only search if it could change the answer.** Otherwise a run never ends, and several runs of one company drift apart.
3. **Look back.** If a new fact contradicts an earlier one, both stay recorded. The code lists every decision that used the old fact, and the agent reviews them.

### From the report back to the source

Every fact and every result has an ID. In the text, the agent writes the ID instead of the number, and `build` turns it into the number and a clickable reference:

- **Agent writes:** `The lawsuit could cost up to {{evidence:note_17_exposure}}. We expect {{result:lawsuit_x}}.`
- **Report shows:** "The lawsuit could cost up to USD 50M [12]. We expect USD 20M [C4]."

| Reference | Leads to | Shows |
| :--- | :--- | :--- |
| **[12]**, a reported fact | Sources (Appendix A11) | Document, note, page, date, a short quote, the evidence ID and a link to the original |
| **[C4]**, a calculated value | The calculation in the appendix | Formula, inputs with their own references, and the reason for each judgement |

- Every number can be followed back: report, calculation, evidence, original document.
- Our own judgements are marked as such, so reported facts and assumptions can't be confused.
- All references stay inside the PDF, so it works without the run folder. Only the original documents are external links. These open the document, not always the exact page.
- Tables show one reference per row, to stay readable.

### What exists already

| Code | Finding | What we do |
| :--- | :--- | :--- |
| `analyst_reports` app | Older pipeline: seven separate Gemini agents and a summary. They don't share results, and the AI receives no calculated values. | Leave unchanged. Its upload, text recognition, storage and status handling can serve the web application later |
| `migrations/quickfs_database/migrate_valuation_data.py` | Screener formulas with r = 10%, tax = 25%, cash split 80/20 | Use as a cross-check: same rules, same inputs, same result |
| Database | Holds standardised figures from the data provider, without the notes of the filings | Not used for the valuation. Filings come first; EODHD supplies prices and peers |

The calculations use the parameters of procedure v2.1: r = 10%, g = 0, tax 25%, margin of safety 50%, cash 80% financial and 20% operating. They are pure Python: no database, no internet, no AI.

### The files of one run

| File | Contains | Written by |
| :--- | :--- | :--- |
| `documents/` | Original filings and articles | Code, agent, user |
| `evidence.json` | Reported facts and claims, each with an ID | Code, then agent through `add evidence` |
| `case.json` | Type of each line item, judgements, own calculations, scenarios, storyline, deviations | Agent through `add decision` |
| `results.json` | Every calculated value, with its formula and inputs | Code only |
| `sections/` | Text of each section | Agent |
| `review.json` | Findings of the second AI agent | Second agent through `add review` |
| `state.json` | Which checks have passed, and for which version of the files | Code only |
| `log.jsonl` | One line per command: time, entry, result, error | Code only |
| `report.tex`, `report.pdf` | The report | Code |

### How the rules of the spec are enforced

- **No number that can't be recomputed.** In the section text, the agent writes IDs instead of numbers, such as `{{result:value_per_share.lasting}}`. `check report` fails if a number has no ID or if an ID doesn't exist.
- **No skipped steps.** Each command refuses to run until the check before it has passed. If a file changes, all later checks become invalid.
- **Connected sections.** Each section in `case.json` names what it uses, how it changes the answer and what it passes on. The check flags a section without connections.
- **Decision limits in code.** The code tests the margin of safety (at least 50%) and the probability of loss (at most 30%), and blocks "invest" if a condition is not met.
- **Resume and parallel runs.** Each run has its own folder. `state.json` shows where to continue.
- **Missing reports.** The evidence check lists annual, quarterly and half-year reports that could not be found. Only then does the skill ask the user. Without an answer, the run continues and the report names the gap.
- **Other markets.** Collectors share one interface (`find`, `fetch`, `extract`). The SEC is the first collector and a user-provided file the second. Nothing after `evidence.json` knows where a document came from.

### Seeing what the agent does

- **Run log:** every command adds one line to `log.jsonl` by itself, including rejected entries. It shows the order of events and what failed. It doesn't show actions outside our commands, such as a web search without a result.
- **LangSmith (optional):** a plugin for Claude Code records every message, tool call and token count. It sends the conversations to an outside service, so it stays optional and no part of the code depends on it.

### Commands

`new`, `collect`, `add document | evidence | decision | review`, `calculate`, `check evidence | case | report`, `build`, `status`, `formats` (writes the format descriptions for the skill) and `compare` (compares several runs of one company), all through `python -m penman_report`.

## Trade-offs

- **One skill or several:** one. The steps always run together and share their files. Several skills would leave it to the agent to pick the right one.
- **Reuse existing calculation code or start new:** new. The code follows procedure v2.1 from the first line, without adapting older rules. The cost is more work in stage A.
- **Claude Code or Temporal, LangGraph and similar:** Claude Code. Saved files already allow a run to continue. Reconsider if runs must wait for days or many run at once.
- **New pipeline or improve the old one:** new. In the old one, each agent reads documents on its own, so sections cannot build on each other.
- **Sort line items in code or by the agent:** by the agent. Names differ between companies, and the right answer is often in the notes. The risk is that two runs sort a line differently; the method file lists the standard type of common items, unclear lines need a reason, and `compare` shows the differences.
- **LaTeX on the Mac, LaTeX in Docker, or no LaTeX:** LaTeX in Docker. The app already runs in Docker, so nothing has to be installed on the Mac, every run uses the same version, and the same image can serve the web application. It contains Tectonic, a compact LaTeX program. WeasyPrint (already in the backend) would avoid LaTeX, but the approved GDEV layout would have to be rebuilt in HTML; it remains the fallback.
- **SEC data as tables or text:** both. Annual figures of SEC filers are available as structured data. Interim reports of foreign companies (Form 6-K) are often not, so the agent reads those from the document, and the code checks that the totals add up.
- **Second AI agent after writing:** the spec places it in the check step. If it overturns a judgement, the run goes back to step 2, which costs a rewrite. Move it before writing if this happens often.
- **Google Doc or repository as master of the procedure:** the Google Doc. The method files are derived from it and carry its version number. The cost is one manual step per new version.

## Files affected

Everything in this tree is new, except the folders marked "exists".

```text
value-investing-app/
├── .claude/skills/penman-report/        THE INSTRUCTIONS (read by the agent)
│   ├── SKILL.md                         the five steps and their commands, short
│   ├── method/
│   │   ├── 1-collect.md
│   │   ├── 2-business.md
│   │   ├── 3-reverse-engineer-reoi.md
│   │   ├── 4-accounting.md
│   │   ├── 5-drivers.md
│   │   ├── 6-risk.md
│   │   ├── 7-verdict.md
│   │   └── writing.md
│   └── reviewer.md                      questions for the second AI agent
│
├── specs/                               exists: spec, plan, decision records
│
└── value-investing-backend/             exists
    ├── valueinvesting/                  exists
    │   ├── analyst_reports/             exists, not changed
    │   └── penman_report/               THE CODE (run by the agent)
    │       ├── __main__.py              the commands
    │       ├── schemas.py               Pydantic models for all files and command answers
    │       ├── state.py                 what is done, what comes next
    │       ├── compare.py               compares several runs of one company
    │       ├── collect/
    │       │   ├── base.py              shared interface for all markets
    │       │   ├── sec.py
    │       │   ├── eodhd.py
    │       │   └── user_file.py
    │       ├── calculate/
    │       │   ├── reformulate.py       applies the fixed rules to the types set by the agent
    │       │   ├── formula_calculator.py  checks and computes the agent's own formulas
    │       │   ├── valuation.py         value from ReOI, and required ReOI from the price
    │       │   ├── corrections.py       safe balance sheet, lasting profit
    │       │   ├── drivers.py           driver test, grid of ReOI
    │       │   ├── scenarios.py         value per scenario, probability of loss
    │       │   └── decision.py          the three conditions
    │       ├── checks/
    │       │   ├── evidence.py
    │       │   ├── case.py
    │       │   └── report.py
    │       ├── render/
    │       │   ├── build.py
    │       │   ├── charts.py
    │       │   ├── tables.py
    │       │   ├── references.py        turns IDs into clickable references
    │       │   ├── template/            empty report in the GDEV layout
    │       │   └── Dockerfile           LaTeX
    │       └── runs/                    THE RESULTS (not in Git)
    │           └── GDEV/2026-12-28-a/   one folder per run
    │               ├── documents/
    │               ├── evidence.json
    │               ├── case.json
    │               ├── results.json
    │               ├── sections/
    │               ├── review.json
    │               ├── state.json
    │               ├── log.jsonl
    │               ├── report.tex
    │               └── report.pdf
    └── tests/penman_report/             tests, with the GDEV v3 case as fixture
```

**Changed:** `value-investing-backend/valueinvesting/requirements.txt` (Pydantic, chart library), `.gitignore` (run folders, `.claude/settings.local.json`).

**Not changed:** `analyst_reports`, the frontend, the nightly jobs, the database.

## Sequencing

Each stage ends with a result that can be used or tested on its own. [tasks.md](tasks.md) breaks the steps into tasks.

**Stage A: Calculation core** (no AI)

1. Create the package and define all formats as Pydantic models. *Done when valid examples pass and broken ones are rejected with a clear message.*
2. Write the calculations, including the check of the agent's own formulas, each with tests based on the worked examples in the procedure (such as Bean & Co).
3. Fill in the evidence and case files for GDEV by hand. *Done when the code reproduces the seven GDEV results in the spec.*
4. Add the evidence and case checks. *Done when a deliberately broken case file fails.*

**Stage B: Collect and render**

5. Check early what the SEC provides for GDEV: which figures are structured and which only text. This is the largest technical unknown.
6. Build the collectors for SEC, EODHD and user files.
7. Set up LaTeX in Docker. *Done when the existing GDEV source compiles and looks the same.*
8. Turn that source into an empty template, and generate the standard tables, charts and references. Add the report check. *Done when the GDEV report is rebuilt from its files and passes the check.*

**Stage C: Skill and full run**

9. Write `SKILL.md` and the method files from procedure v2.1.
10. Add the second AI agent.
11. Run GDEV three times. *Done when the decision is the same and each value per share is within 10% of the middle value.*

**Stage D: Other companies**

12. Run an industrial company and a cyclical company that file with the SEC. Add variants by company type, never rules for one company.
13. Run one company outside the SEC from documents provided by the user.
14. Last, with low priority: banks, other lenders and insurers. They need their own calculation.

Steps 2, 6 and 7 can run in parallel once step 1 is done.

## Risks

| Risk | What we do |
| :--- | :--- |
| Interim figures of foreign companies are only in text | Step 5 comes before the collectors are built; the code checks the totals |
| Extra evidence differs between runs | The agent only searches if it could change the answer; `compare` lists facts that appear in one run only |
| The decision changes between runs | `compare` names the judgement that caused it; that rule in the procedure becomes clearer |
| A finding fits none of the seven targets | It is recorded with the target `none` and shown as an open point; we extend the code if it happens again |
| The method fits GDEV too closely | Stage D; no rule may name a company |
| The GDEV source does not compile with Tectonic | Use a full LaTeX image instead; larger, otherwise the same |
| Long filings exceed what the agent can handle at once | Evidence first, full document only when needed; separate agents read long filings |
| The procedure and the method files drift apart | Both carry the version; the check compares them |

## Stop and ask while building

- A GDEV result cannot be reproduced without changing a formula of the procedure.
- A step needs a change to the database, the nightly jobs or `analyst_reports`.
- A check still fails after three attempts.
- A new paid service or API key is needed.

## Decisions to record

These decisions limit later choices. Each should get an ADR that links back to this feature:

1. One skill plus a Python package, without an agent framework
2. Evidence, judgements and results in separate files; the AI never writes results
3. A new pipeline instead of extending `analyst_reports`

## Open points

None at the moment.
