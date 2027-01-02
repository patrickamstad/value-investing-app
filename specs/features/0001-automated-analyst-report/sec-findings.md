# What the SEC provides (T20)

Checked on 1 January 2027 with GDEV (foreign company, IFRS) and Travelzoo (US company, US GAAP). The SEC services are free and need no key, only a contact address in the request.

## Three ways to get figures

| Way | What it gives | Limits |
| :--- | :--- | :--- |
| **1. List of filings** `data.sec.gov/submissions/CIK….json` | Every filing with form, dates, file name and a mark whether it contains data | No figures |
| **2. Figures as data** `data.sec.gov/api/xbrl/…` | Each reported figure with period, amount, filing and date | Only filings that contain data. **A filing can be missing although it is marked** |
| **3. The filing itself** | Everything, also notes and text | Has to be read |

## GDEV (CIK 0001848739)

Folder of each filing: `https://www.sec.gov/Archives/edgar/data/1848739/<number without dashes>/`

| Report | Form | Filed | Number | Figures as data |
| :--- | :--- | :--- | :--- | :--- |
| Year 2021 | 20-F | 2022-04-29 | 0001104659-22-053233 | Yes |
| Year 2022 | 20-F | 2023-06-26 | 0001104659-23-074568 | Yes |
| Year 2023 | 20-F | 2024-04-29 | 0001104659-24-054192 | Yes |
| Year 2024 | 20-F | 2025-03-31 | 0001104659-25-029853 | Yes |
| Year 2025 | 20-F | 2026-03-31 | 0001104659-26-037847 | Yes |
| Third quarter 2025 | 6-K | 2025-11-24 | 0001104659-25-115174 | No |
| First quarter 2026 | 6-K | 2026-05-19 | 0001104659-26-063470 | No |
| First half 2026 | 6-K | 2026-08-21 | 0001104659-26-099366 | **Marked as data, but missing in way 2** |
| Third quarter 2026 | 6-K | 2026-11-19 | 0001104659-26-129945 | No |

## Travelzoo (CIK 0001133311)

Folder of each filing: `https://www.sec.gov/Archives/edgar/data/1133311/<number without dashes>/`

| Report | Form | Filed | Number | Figures as data |
| :--- | :--- | :--- | :--- | :--- |
| Year 2021 | 10-K | 2022-03-31 | 0001133311-22-000012 | Yes, seen at EODHD only |
| Year 2022 | 10-K | 2023-03-31 | 0001133311-23-000010 | Yes, seen at EODHD only |
| Year 2023 | 10-K | 2024-03-22 | 0001133311-24-000008 | Yes, seen at EODHD only |
| Year 2024 | 10-K | 2025-03-19 | 0001133311-25-000007 | Yes |
| Year 2025 | 10-K | 2026-03-11 | 0001133311-26-000005 | Yes |
| Third quarter 2025 | 10-Q | 2025-11-10 | 0001133311-25-000020 | Yes |
| First quarter 2026 | 10-Q | 2026-05-14 | 0001133311-26-000012 | Yes |
| Second quarter 2026 | 10-Q | 2026-08-13 | 0001133311-26-000017 | Yes |
| Third quarter 2026 | 10-Q | 2026-11-12 | 0001133311-26-000021 | Yes, seen at EODHD only |

EODHD offers the same SEC figures. "Seen at EODHD only" means that we didn't look at the SEC page for this filing.

## Figures confirmed

| Way | Figure | Data | Filing |
| :--- | :--- | :--- | :--- |
| Data, foreign company | GDEV, operating profit, first half 2025 | 32,545 thousand | 32,545 thousand (comparison column in the 6-K of August 2026) |
| Data, US company | Travelzoo, operating income, second quarter 2026 | -2,762 thousand | -2,762 thousand (10-Q, through EODHD's copy of SEC filings) |
| Reading the filing | GDEV, total liabilities, 30 June 2026 | Not available | 292,026 thousand, equal to the sum of its lines |

## What this means for the collectors

1. **Annual and half-year reports** of foreign companies can be read as data. The first- and third-quarter releases have to be read by the agent, often in whole millions.
2. **Never trust the data alone.** The collector compares the list of filings with the data. If a marked filing is missing, it reads the data inside the filing itself, and if that fails, the agent reads it.
3. **The newest filing counts.** GDEV's operating profit for the first half of 2024 was first 13,113 and later 15,188 thousand. The collector keeps both and uses the newer one.
4. **Names differ.** Operating profit is `OperatingIncomeLoss` under US GAAP and `ProfitLossFromOperatingActivities` under IFRS. The collector needs a small list of such names.
5. **Data providers differ slightly.** GDEV's operating profit for 2024 is 40,497 thousand in the filing and 40,519 at EODHD.

The gap for the first half of 2026 was confirmed with the live service on 1 January 2027: the filing is marked as data, but the service has no figure from it.

**Who is asking:** `data.sec.gov` answers without a contact address. `www.sec.gov` (list of tickers, filings) refuses programs that don't name one.

## The gap is closed

Every filing with data contains its own data files: the figures (`…_htm.xml`), the sums (`…_cal.xml`) and the names of the lines (`…_lab.xml`). The collector reads these and not the SEC's collected data. It therefore gets the first half of 2026 as well (operating profit 39,885 thousand).

The sums also say which lines make up assets, liabilities and equity. For all ten year-end balance sheets of GDEV and Travelzoo and for the latest interim ones, the lines can be read from the filing.
