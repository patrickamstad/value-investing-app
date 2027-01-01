# SPEC 0001: Automated analyst report

| Status | Created    | Last updated | Related ADRs |
| :----- | :--------- | :----------- | :----------- |
| Draft  | 2026-12-30 | 2027-01-01   | None yet     |

## Goal

Create an analyst report for any listed company from a single request: "Create an analyst report for company XYZ". The report follows Penman's approach to value investing and ends in a decision: invest, watch or pass.

Reports must be **reproducible**: every report has the same structure, and the same facts, analysed with Penman's approach, lead to the same decision. They must also stay **specific**: each report explains what decides this particular company, not only what a template asks for.

## Context

- The method already exists: [Step-by-Step Procedure v2.1](https://docs.google.com/document/d/10ULysMIijervzK_22bTSP2TKN0y7rJPMw9BY2ZE4GW0/edit). It defines the seven report sections, the calculations, the checks and the writing rules.
- The reference case is GDEV report v3 (data as of 28 December 2026).
- Earlier reports were good, but their structure, tables and level of detail changed from one to the next.
- Layout is not the only source of variation. In the GDEV report, dropping two judgements moves the value from USD 10.88 to USD 31.40 per share and could change the decision from "watch" to "invest". Judgements must therefore be visible and open to challenge.

### Terms

- **Evidence:** a reported fact or a statement from a source, before any interpretation. It stays true if our procedure changes.
- **Judgement:** a choice we make about the evidence, such as a correction, a scenario or a probability.
- **Storyline:** the central question of the case, the current answer and the open points. It runs through all sections.

### What a report run does

1. **Collect** evidence from filings, market data, peers, news and other relevant sources.
2. **Reason** through the procedure and record every judgement.
3. **Calculate** all values, tables and charts from the evidence and judgements.
4. **Write** the report from the completed analysis.
5. **Check** the report and deliver it.

The run is fully automated. No person reviews or approves anything in between; the user forms their own judgement from the finished report.

Steps 2 and 3 alternate. Any step may go back to collect missing evidence.

![Report workflow: a fixed plan leads to five steps, from collecting evidence to checking the finished report](report-workflow.png)

## Constraints

### Evidence

- Every piece of evidence records its type, unit, source and exact location, the period it describes, the date it was published, and how reliable the source is.
- Company filings take priority over data providers, and data providers over news and opinion. Conflicts between sources are recorded, not silently resolved.
- Statements by short sellers and other analysts (like from seeking alpha or other internet sources) are stored as claims, not as facts.
- Evidence contains reported figures only. These are the raw numbers as reported. Reformulated statements are the result of reasoning, not evidence.
- The agent may add any source it considers relevant, recorded in the same way.
- Filings, company websites, free news, freely available short-seller reports and the existing market data provider (EODHD) are collected automatically.
- Sites that need a personal login, such as Seeking Alpha, are never read automatically and never required. The user may add an article or transcript for personal use. It is stored as a claim, with a short summary and a link instead of the full text.
- The agent forms its own view first. It reads other analysts' valuations only afterwards, to challenge its result.

### Markets

- Companies that file with the SEC come first, both US and foreign ones. For these, the agent finds all required reports by itself.
- Other markets are prepared for from the start. Adding one only changes how documents are collected, not the reasoning, the calculation or the report.
- Nothing may assume US conventions: accounting standard, currency, language, fiscal year and reporting frequency (quarterly or half-yearly) are recorded for each company.

### Reasoning and calculation

- The AI decides what each figure means and which calculation a case needs; code does the arithmetic. The AI may add its own calculation if it records the formula, the inputs and the reason. The same inputs always give the same values.
- Every judgement states its reason, its evidence and its effect on value.
- The probability of loss counts as "low" if it is at most 30%. Above that, the decision cannot be "invest".
- A driver is "known" with four "Good" answers in the four predictability tests, "partly known" with two or three "Good" and at most one "Weak", and "uncertain" otherwise. A driver that hardly affects the value counts as known.
- The agent may deviate from a standard measure, but it records the default, the replacement, the reason and the value under both.
- Each section states which earlier results it uses, how it changes the answer to the central question, and what it passes on.

### Report

- The section order, standard tables and standard charts are fixed in style. The agent is allowed to add rows to a table for example but not to change the overall design of the table. One section is free, for whatever decides this case.
- Writing starts only after the analysis is complete. It adds no new facts or numbers.
- The report shows the judgements that move the value most, each with the value and decision under the reasonable alternative.
- What cannot be supported by evidence is marked as unsupported, never filled with a guess.
- The report states the version of the procedure it followed.

## Acceptance criteria

### Correct numbers

- [ ] With the inputs and judgements of GDEV report v3, the calculation reproduces these results at the rounding shown in the report: USD 12.43 per share required, 35.81 as reported, 10.88 on lasting profit, 0.55 on the latest quarter; margin of safety 43%; probability of loss 35%; probability-weighted value USD 8.30.
- [ ] Every number in a report traces back to a piece of evidence or a calculated result.
- [ ] The same figure has the same value everywhere in the report.

### Reproducible

- [ ] Three runs for GDEV with the same data date give the same section order, the same standard tables and charts, the same figures from filings, and the same decision.
- [ ] In these three runs, each value per share on lasting profit is within 10% of the middle value.
- [ ] If the decision differs between runs, the judgement that caused it can be identified from the recorded judgements.
- [ ] Reports for three further SEC filers of different types (a lender, an industrial company and a cyclical company) pass all checks without a rule written for a single company.

### Coherent and specific

- [ ] Every section uses at least one earlier result or passes one on. A section that does neither is flagged.
- [ ] The verdict answers the central question raised in Section 2.
- [ ] A second AI agent, which has not seen the analysis being made, challenges the key judgements and finds no contradiction between sections. This is part of the automated run.
- [ ] The free section names what decides the case, gives the strongest counter-argument and states the effect in value per share.

### When something goes wrong

- [ ] For one company outside the SEC, a report can be created from documents the user provides, without changes to the reasoning, the calculation or the report.
- [ ] If a required source is missing, the run names the gap and does not invent a value.
- [ ] If a check fails, the errors are listed and the report is not marked as final. After two failed rounds of revision, the affected items are marked as unsupported.
- [ ] An interrupted run continues from the last completed step.
- [ ] Two runs at the same time do not change each other's evidence or results.

## Non-goals

- Integration into the web application (start button, progress, document upload). This gets its own spec once reports are stable.
- Automatic collection of reports outside the SEC. Until then, the agent tries to find them and asks the user if it cannot.
- Buying or selling shares, or any other automatic action based on a decision.
- Monitoring companies or updating reports automatically after new filings.
- Valuation methods other than Penman's.

## When the agent asks the user

The agent asks in one case only: it cannot find or read an annual or quarterly report (or half-year report), and that report would clearly improve the analysis. This is most likely for companies that do not file with the SEC. The agent first tries all available sources. It then names the report, the period and why it matters, so the user can provide it.

If the user cannot provide the report, the run continues where possible and the report names the gap. If no valuation is possible without it, the run ends and says why.

In all other cases the agent decides by itself:

- **Two valid treatments lead to different decisions:** it uses the more cautious one and shows both results.
- **The procedure does not cover the case, or contradicts itself:** it applies the closest rule, chooses the more cautious reading, and records this as a deviation.

## Open questions

None at the moment.
