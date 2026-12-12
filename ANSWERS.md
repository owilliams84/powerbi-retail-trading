# Step 0 answers

Answered 2026-11-19 by the project owner, in chat.

## Assumptions

| # | Assumption | Answer | Design change |
|---|---|---|---|
| 1 | Prior-year comparisons use calendar months via SAMEPERIODLASTYEAR, not a 4-4-5 or 52/53-week retail calendar. | Confirmed | None |
| 2 | UnitPrice excludes VAT and Discount is a line-level £ amount, not a percentage. | Confirmed | None |
| 3 | The £5M sales target is a monthly whole-estate figure, and FactSalesTarget at store × month sums to it. | Confirmed | None |
| 4 | Store targets cannot be split by product, channel or customer; Sales Target is blank when those dimensions slice. | Confirmed | None |
| 5 | Click & Collect orders are attributed to the WEB virtual store, not the collecting store. | Confirmed | None |
| 6 | Cost uses the ERP standard cost at order date, not weighted average or landed cost. | Confirmed | None |
| 7 | The RLS region mapping is maintained by HR in Entra ID groups, and product hierarchy changes are restated (SCD1). | Confirmed | None |

## Other confirmations

| Topic | Answer | Effect on the build |
|---|---|---|
| Data source connections and credentials | No real data in this test build. | Keep the empty `#table` placeholder partitions; no credentials. Step 2 is skipped. |
| Storage mode | Keep Import placeholders for now; do not switch to Direct Lake. | Partitions stay Import. Direct Lake conversion is deferred to when a Fabric Lakehouse exists. |
| Security mapping | No real Entra ID groups yet. | Create one RLS role per region, each filtering `DimStore[Region]`, with no members, so each can be tested with View as role. |

## Regions used for the RLS roles

From the design (`blueprint.json`, Sales vs Target by Region): London, South East, Midlands, North West, Scotland, Online.

## Changes made to the design after Step 0

| Date | Change | Why |
|---|---|---|
| 2026-11-26 | `Sales PY`, `Gross Margin % PY` and `Average Basket Value PY` now stop at the same day last year as the latest sale (`DimDate[Date] <= EDATE(last sale date, -12)` alongside `SAMEPERIODLASTYEAR`). Descriptions updated to match, in the model and in `blueprint.json`. | With `SAMEPERIODLASTYEAR` alone, a part-month or year to date was compared with the whole of the same period last year. On the synthetic data, November 2026 (to the 25th) showed −8.8% against all of November 2025. It now shows +14.7% against 1–25 November 2025. Full months and full years are unchanged. This still uses calendar months, as assumption 1 requires. |

### Report build (Step 7), 2026-11-27, decided by the project owner after reviewing the mockup

| Change | Why |
|---|---|
| New measure `Sales vs Target RAG` (RAG folder): green ≥ 100%, amber ≥ 95%, red < 95%. Also added to `blueprint.json`. | The design colours the target bars by it, but it did not exist. Same 95% ratio as the Sales KPI bands. Acceptance check 1 now has 26 measures. |
| Visuals reference `Gross Margin RAG` where the design says `[Gross Margin % RAG]`. | Same measure; the design used two names for it. |
| Page 3 "Region by Channel" is built as **Store Format by Channel**, plus a separate **Region** table (sales, baskets, basket value). | Under assumption 5 every Online and Click & Collect sale sits on the WEB store in the Online region, so a region × channel matrix is almost empty. |
| Nine hidden helper measures in the `Report visuals` folder: three SVG KPI cards, `Sales vs Target Status`, `Product Name`, `Product Category`, `Store Region`, `Store LFL`, `Store Behind Target Rank`. | KPI cards with icon + word + change vs PY; one-field tables (generated `tableEx` drops measures, so tables are `pivotTable` with one row field); Bottom 10 by a ratio needs a rank. They hold no business logic of their own. |
| Theme stays Corporate Clean Indigo; theme file `name` corrected to `corporate-clean-indigo-theme.json`. | It must equal the file name or Desktop does not load the theme (validator error). |
| Pages are 1440 × 900 (were 1280 × 720 blanks). | The approved mockup's canvas. |
| Month slicers default to the latest complete month at build time (Nov 2026 since the data was rolled forward on 2026-12-11), synced across pages; regenerate to move it on. | Power BI has no "latest complete month" slicer default. The 13-month trends use a relative date filter and need no update. |
| Two pages added in front, 2026-12-11: **About** (what the report answers, a card per page with a button to it, the data, how it was built) and **How to use** (getting around, filtering, each page's interactions, the colour key, a glossary). One more hidden helper, `About Data Coverage`, gives the data's date range and latest complete month. | A pilot of an About page and user guide for every portfolio report. The colour key and glossary are read from the measure descriptions at build time, the page contents from the visual titles, and the coverage line is a measure, so none of it is typed twice. Built by `etl/report_help.py`. |
| Line-chart data labels on the last point only are not built. | Power BI cannot label only the last point of a series from generated PBIR; the value is on the KPI cards. |

## Power BI Authoring MCP EULA

The project owner reviewed and accepted the EULA (https://go.microsoft.com/fwlink/?LinkId=2381247) and asked for it to be accepted on their behalf.
