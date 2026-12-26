# Iowa Spirits Reorder Analytics: who to call first, and when to worry

[![tests](https://github.com/DhruvShah-Dev/iowa-spirits-reorder-analytics/actions/workflows/tests.yml/badge.svg)](https://github.com/DhruvShah-Dev/iowa-spirits-reorder-analytics/actions/workflows/tests.yml)
[![Python 3.11](https://img.shields.io/badge/python-3.11-blue.svg)](requirements.txt)
[![DuckDB](https://img.shields.io/badge/database-DuckDB-yellow.svg)](https://duckdb.org)
[![Power BI](https://img.shields.io/badge/dashboard-Power%20BI-F2C811.svg)](powerbi)
[![Excel](https://img.shields.io/badge/workbook-Excel-217346.svg)](excel/reorder_call_list.xlsx)
[![Streamlit](https://img.shields.io/badge/app-Streamlit-FF4B4B.svg)](app/streamlit_app.py)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Which stores drive a small spirits brand's sales, how long a silence means the store is probably lost, and who should the brand call first?**

Small spirits brands often notice a lost store only after the revenue is gone. This project turns Iowa's public store purchase records (9.96 million rows, January 2023 to November 2026) into a ranked call list for 52 independent brands.

**[Read the report](https://dhruvshah-dev.github.io/iowa-spirits-reorder-analytics/)** | [Findings](#findings) | [Method](#method) | [Limits](#limits) | [Run it](#run-it) | [Definitions](#definitions)

![Power BI overview for all 52 brands: $30.3 million in 12-month sales, 14,738 active accounts and 2,623 overdue accounts, with monthly sales, sales by account status, a call list and top cities.](docs/images/power-bi.png)

## Findings

An **account** is one store buying one brand. Figures are as of November 30, 2026.

| Question | Answer |
|---|---|
| How concentrated are sales? | At the typical brand, the top 10% of accounts bring in **55%** of sales. The range is 36% to 86%. |
| When does silence mean trouble? | After **17 to 31 weeks**, depending on how often the account orders, a return is less likely than not. |
| Does the second order matter? | **69%** of new accounts that reordered within four weeks were still buying 6 to 12 months later, against **23%** of those with no second order in 26 weeks. |
| Who needs a call now? | **2,623** overdue accounts, which bought **$2.7 million** in the year up to their last order. |

### How long is too long

![Line chart of the chance that a silent account orders again within 26 weeks, falling fastest for weekly buyers, beside a table of warning points from 13 to 31 weeks.](docs/images/silence.png)

Frequent buyers reach their warning point sooner. The 13-week point is for accounts with only two or three orders, which have no reliable pace yet.

### Win the second order

![Bar chart of new accounts still buying 6 to 12 months later: 69% with a second order within 4 weeks, 70% in 5 to 8 weeks, 60% in 9 to 26 weeks and 23% with none in 26 weeks.](docs/images/second-order.png)

### What to do

1. Call overdue accounts, largest first. The top 10 at each brand hold 55% of all overdue sales.
2. Contact every new account that has not placed a second order within eight weeks.
3. Leave accounts past their warning point until last, unless they were large.

## Deliverables

| Deliverable | What it does |
|---|---|
| [Report](https://dhruvshah-dev.github.io/iowa-spirits-reorder-analytics/) | Findings, actions and limits on one page |
| [Power BI project](powerbi) | Five pages: overview, call list, store lookup, brand comparison and warning points |
| [Excel workbook](excel/reorder_call_list.xlsx) | Dashboard, call list, account lookup, PivotTables and slicers. Paste in your own orders to update it |
| [Streamlit app](app/streamlit_app.py) | Pick one of 52 brands or upload a CSV of your own orders |

**Excel workbook**, with one brand as the example:

![Excel dashboard for the Cody Road brand with five headline figures, monthly sales, sales by account status, a call list and top cities.](docs/images/excel.png)

**Streamlit app:**

![Streamlit app showing account health for the Cedar Ridge brand, with tabs for the call list, account lookup, warning points and all accounts.](docs/images/app.png)

## Method

1. **Collect.** Download every store purchase for 2023 to 2026 and check dates, keys and row counts.
2. **Define brands.** The data has no brand column, so products are mapped to brands by hand. Brands had $100,000 to $5 million of Iowa sales in 2025, and those owned by large global groups were removed. See [vendors.csv](config/vendors.csv) and [brands.csv](config/brands.csv).
3. **Measure pace.** Each account is compared with its own usual gap between orders, not one fixed rule.
4. **Set warning points.** For each pace, find the week of silence at which fewer than half of accounts order again within 26 weeks. Silences without 26 weeks of follow-up are left out, not counted as lost.
5. **Rank the calls.** Sort overdue accounts by their sales in the year up to the last order.

### Does it hold up?

- **Tested on later data.** Warning points were set on data to May 2025 and checked on the following year. Predicted and actual return rates differed by 4 percentage points on average. Weekly buyers were the least steady group, with only 150 cases.
- **The simple ranking is enough.** Weighting sales by the chance of return captured only 0.7% more returning sales than ranking by sales alone, so the list uses sales.
- **The numbers agree.** Power BI matched the Python tables for all 52 brands, and the Excel formulas matched them for the two brands tested.

## Limits

- **No proof that calling works.** The data does not record who was contacted. In past months, 73% of the top-ranked overdue accounts ordered again within 26 weeks, so many would return anyway.
- **The second-order finding is a pattern, not a cause.** Stores that like a brand may simply reorder sooner.
- **Sales are what stores paid the state**, not what the brand earned.
- **Iowa is a state-run wholesale market.** Other states may behave differently.
- **Brand ownership.** A source names an independent owner for 39 of the 52 brands. The other 13 appear independent, but this could not be confirmed.
- **Special listings.** Products prefixed HA, SOOH, BP, CM or SO are left out, on the assumption that they are allocated or special-order items.
- **Your own orders show less.** The Excel workbook and app uploads can't tell when a store has stopped buying spirits altogether.

## Run it

Needs Python 3.11 or later. The processed tables are included, so the app runs without downloading the raw data.

```
git clone https://github.com/DhruvShah-Dev/iowa-spirits-reorder-analytics.git
cd iowa-spirits-reorder-analytics
python -m venv .venv
.venv\Scripts\activate            # macOS or Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app/streamlit_app.py
```

**Power BI:** run `python src/build_powerbi.py` once to point the project at your folder. Then open `powerbi/Reorder_Call_List.pbip` in Power BI Desktop and click **Refresh**.

**Excel:** open the workbook in Excel 2021 or Microsoft 365.

<details>
<summary>Rebuild everything from the raw data</summary>

```
python src/download.py         # about 2 GB downloaded, 150 MB kept
python src/make_config.py      # vendor and brand lists
python src/build.py            # orders, stores and brands
python src/analyze.py          # answers and tables
python src/build_excel.py      # needs Excel on Windows; add a brand name to use another example
python src/build_powerbi.py
python src/build_report.py
python -m pytest
```

</details>

<details>
<summary>Project structure</summary>

```
app/        Streamlit app
config/     Vendor and brand lists, with ownership sources
data/       Processed tables and a record of the downloaded files
docs/       Report website and README images
excel/      Excel workbook
powerbi/    Power BI project: model, measures and report pages
reports/    Report as a single HTML file
src/        Download, analysis and build scripts
tests/      Tests for the rules, the tables and the app
```

</details>

## Definitions

| Term | Meaning |
|---|---|
| Account | One store buying one brand |
| Yearly sales | Sales in the 365 days up to the account's last order |
| Usual pace | Median of the last six gaps between orders; needs four orders |
| Overdue | Silent for more than twice the usual pace and at least four weeks, but not yet at the warning point |
| Lapsed | Silent past the warning point, where a return within 26 weeks is less likely than not |
| One-time buyer | One order, more than four weeks ago |
| Store stopped buying | No spirits of any kind for 13 weeks |

## Data and license

Data: [Iowa Liquor Sales](https://data.iowa.gov/catalog/dataset/1263), State of Iowa, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The tables in `data/processed` are cleaned and summarized from it.

Code: [MIT License](LICENSE).

This is an independent project. It is not affiliated with or endorsed by the State of Iowa or any brand or store named here.
