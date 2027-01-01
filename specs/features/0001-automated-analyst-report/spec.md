# SPEC 0001: Automated analyst report

| Status | Created | Last updated | Related ADRs |
| :--- | :--- | :--- | :--- |
| Draft | 2026-12-30 | 2026-12-30 | None yet |

## Goal

Create an analyst report for any listed company from a single request: "Create an analyst report for company XYZ". The report follows Penman's approach to value investing and ends in a decision: invest, watch or pass.

Reports must be **reproducible**: every report has the same structure, and the thinking approach (Penman's investment approach) lead to the same. They must also stay **specific**: each report explains what decides this particular company, not only what a template asks for.

## Context

- The method already exists: [Step-by-Step Procedure v2.0](https://docs.google.com/document/d/10ULysMIijervzK_22bTSP2TKN0y7rJPMw9BY2ZE4GW0/edit). It defines the seven report sections, the calculations, the checks and the writing rules.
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
4. **Approve:** the user reviews the judgements that move the value most.
5. **Write** the report from the approved results.
6. **Check** the report and deliver it.

Steps 2 and 3 alternate. Any step may go back to collect missing evidence.

## Constraints

### Evidence

- Every piece of evidence records its type, unit, source and exact location, the period it describes, the date it was published, and how reliable the source is.
- Company filings take priority over data providers, and data providers over news and opinion. Conflicts between sources are recorded, not silently resolved.
- Statements by short sellers and other analysts are stored as claims, not as facts.
- Evidence contains reported figures only. Reformulated statements are the result of reasoning, not evidence.
- The agent may add any source it considers relevant, recorded in the same way.

### Reasoning and calculation

- The AI never produces a calculated number itself. The same inputs always give the same values.
- Every judgement states its reason, its evidence and its effect on value.
- The agent may deviate from a standard measure, but it records the default, the replacement, the reason and the value under both.
- Each section states which earlier results it uses, how it changes the answer to the central question, and what it passes on.

### Report

- The section order, standard tables and standard charts are fixed. One section is free, for whatever decides this case.
- Writing starts only after the analysis is complete and approved. It adds no new facts or numbers.
- What cannot be supported by evidence is marked as unsupported, never filled with a guess.
- The report states the version of the procedure it followed.

## Acceptance criteria

### Correct numbers

- [ ] With the inputs and judgements of GDEV report v3, the calculation reproduces these results at the rounding shown in the report: USD 12.43 per share required, 35.81 as reported, 10.88 on lasting profit, 0.55 on the latest quarter; margin of safety 43%; probability of loss 35%; probability-weighted value USD 8.30.
- [ ] Every number in a report traces back to a piece of evidence or a calculated result.
- [ ] The same figure has the same value everywhere in the report.

### Reproducible

- [ ] Five runs for GDEV with the same data date give the same section order, the same standard tables and charts, the same figures from filings, and the same decision.
- [ ] If the decision differs between runs, the judgement that caused it can be identified from the recorded judgements.
- [ ] Reports for three further company types (a lender, an industrial company and a cyclical company) pass all checks without a rule written for a single company.

### Coherent and specific

- [ ] Every section uses at least one earlier result or passes one on. A section that does neither is flagged.
- [ ] The verdict answers the central question raised in Section 2.
- [ ] An independent review of the whole report finds no contradiction between sections.
- [ ] The free section names what decides the case, gives the strongest counter-argument and states the effect in value per share.

### When something goes wrong

- [ ] If a required source is missing, the run names the gap and does not invent a value.
- [ ] If a check fails, the errors are listed and the report is not marked as final. After two failed rounds of revision, the affected items are marked as unsupported.
- [ ] An interrupted run continues from the last completed step.
- [ ] Two runs at the same time do not change each other's evidence or results.

## Non-goals

- Integration into the web application (start button, progress, approval screen). This gets its own spec once reports are stable.
- Buying or selling shares, or any other automatic action based on a decision.
- Monitoring companies or updating reports automatically after new filings.
- Valuation methods other than Penman's.

## Stop and ask

The agent stops and asks the user when:

- the judgements are ready for approval (step 4);
- two valid treatments lead to different decisions;
- the procedure does not cover the case, or contradicts itself;
- a filing needed for the valuation cannot be found or read.

## Open questions

1. Which probability of loss counts as "low"? The procedure requires it for an investment but gives no number. Proposal: at most 20%.
2. When is a driver "partly known" and when "uncertain"? The two definitions in Step 5.3 of the procedure overlap.
3. How far may the value per share differ between runs with the same data?
4. Which markets must work first: only companies that file with the SEC, or others too?
5. Which paid sources, such as Seeking Alpha, may be used, and how is access provided?
