# What the SEC provides (T20)

Checked on 1 January 2027 with GDEV (foreign company, IFRS) and Travelzoo (US company, US GAAP). The SEC services are free and need no key, only a contact address in the request.

## Three ways to get figures

| Way | What it gives | Limits |
| :--- | :--- | :--- |
| **1. List of filings** `data.sec.gov/submissions/CIK….json` | Every filing with form, dates, file name and a mark whether it contains data | No figures |
| **2. Figures as data** `data.sec.gov/api/xbrl/…` | Each reported figure with period, amount, filing and date | Only filings that contain data. **A filing can be missing although it is marked** |
| **3. The filing itself** | Everything, also notes and text | Has to be read |

## GDEV (CIK 0001848739)

| Report | Form | Filed | Figures as data | Link |
| :--- | :--- | :--- | :--- | :--- |
| Year 2021 | 20-F | 2022-04-29 | Yes | [gdev-20211231x20f.htm](https://www.sec.gov/Archives/edgar/data/1848739/000110465922053233/gdev-20211231x20f.htm) |
| Year 2022 | 20-F | 2023-06-26 | Yes | [gdev-20221231x20f.htm](https://www.sec.gov/Archives/edgar/data/1848739/000110465923074568/gdev-20221231x20f.htm) |
| Year 2023 | 20-F | 2024-04-29 | Yes | [gdev-20231231x20f.htm](https://www.sec.gov/Archives/edgar/data/1848739/000110465924054192/gdev-20231231x20f.htm) |
| Year 2024 | 20-F | 2025-03-31 | Yes | [gdev-20241231x20f.htm](https://www.sec.gov/Archives/edgar/data/1848739/000110465925029853/gdev-20241231x20f.htm) |
| Year 2025 | 20-F | 2026-03-31 | Yes | [gdev-20251231x20f.htm](https://www.sec.gov/Archives/edgar/data/1848739/000110465926037847/gdev-20251231x20f.htm) |
| Third quarter 2025 | 6-K | 2025-11-24 | No | [gdev-20251124xex99d1.htm](https://www.sec.gov/Archives/edgar/data/1848739/000110465925115174/gdev-20251124xex99d1.htm) |
| First quarter 2026 | 6-K | 2026-05-19 | No | [gdev-20260519xex99d1.htm](https://www.sec.gov/Archives/edgar/data/1848739/000110465926063470/gdev-20260519xex99d1.htm) |
| First half 2026 | 6-K | 2026-08-21 | Yes, but missing in way 2 | [gdev-20260630xex99d2.htm](https://www.sec.gov/Archives/edgar/data/1848739/000110465926099366/gdev-20260630xex99d2.htm) |
| Third quarter 2026 | 6-K | 2026-11-19 | No | [gdev-ex99d1.htm](https://www.sec.gov/Archives/edgar/data/1848739/000110465926129945/gdev-ex99d1.htm) |

## Travelzoo (CIK 0001133311)

| Report | Form | Filed | Figures as data | Link |
| :--- | :--- | :--- | :--- | :--- |
| Year 2021 | 10-K | 2022-03-31 | Yes | [tzoo-20211231.htm](https://www.sec.gov/Archives/edgar/data/1133311/000113331122000012/tzoo-20211231.htm) |
| Year 2022 | 10-K | 2023-03-31 | Yes | [tzoo-20221231.htm](https://www.sec.gov/Archives/edgar/data/1133311/000113331123000010/tzoo-20221231.htm) |
| Year 2023 | 10-K | 2024-03-22 | Yes | [tzoo-20231231.htm](https://www.sec.gov/Archives/edgar/data/1133311/000113331124000008/tzoo-20231231.htm) |
| Year 2024 | 10-K | 2025-03-19 | Yes | [tzoo-20241231.htm](https://www.sec.gov/Archives/edgar/data/1133311/000113331125000007/tzoo-20241231.htm) |
| Year 2025 | 10-K | 2026-03-11 | Yes | [tzoo-20251231.htm](https://www.sec.gov/Archives/edgar/data/1133311/000113331126000005/tzoo-20251231.htm) |
| Third quarter 2025 | 10-Q | 2025-11-10 | Yes | [tzoo-20250930.htm](https://www.sec.gov/Archives/edgar/data/1133311/000113331125000020/tzoo-20250930.htm) |
| First quarter 2026 | 10-Q | 2026-05-14 | Yes | [tzoo-20260331.htm](https://www.sec.gov/Archives/edgar/data/1133311/000113331126000012/tzoo-20260331.htm) |
| Second quarter 2026 | 10-Q | 2026-08-13 | Yes | [tzoo-20260630.htm](https://www.sec.gov/Archives/edgar/data/1133311/000113331126000017/tzoo-20260630.htm) |
| Third quarter 2026 | 10-Q | 2026-11-12 | Yes | [tzoo-20260930.htm](https://www.sec.gov/Archives/edgar/data/1133311/000113331126000021/tzoo-20260930.htm) |

## Figures confirmed

| Way | Figure | Data | In the text of the filing |
| :--- | :--- | :--- | :--- |
| Collected data of the SEC (way 2) | GDEV, operating profit, first half 2025 | 32,545 | 32,545, 6-K of August 2026 |
| Data file inside the filing | GDEV, total liabilities, 30 June 2026 | 292,026 | 292,026, 6-K of August 2026 |
| Data file inside the filing | Travelzoo, total liabilities, 30 September 2026 | 56,463 | 56,463, 10-Q of November 2026 |
| Text only (way 3) | GDEV, selling and marketing, third quarter 2026 | None | 39 million, 6-K of November 2026 |

Amounts in USD thousands unless stated otherwise.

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
