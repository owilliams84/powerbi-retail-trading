# Build instructions: Retail Trading & Merchandising Performance

These instructions are for an AI coding agent (for example Claude Code or GitHub Copilot in agent mode) or a Power BI developer.
They build the semantic model and report designed in this Blueprint BI design pack.

**Source of truth:** `blueprint.json`. If anything here disagrees with it, `blueprint.json` wins.

## What's in this folder

| Path | What it is |
|---|---|
| `Retail Trading Merchandising Performance.pbip` | Opens the project in Power BI Desktop. |
| `Retail Trading Merchandising Performance.SemanticModel/` | The model in TMDL: 7 tables, 7 relationships, 25 measures in `_Measures`, descriptions on every object. |
| `Retail Trading Merchandising Performance.Report/` | The report: 3 blank pages named from the design, with the design's theme applied. |
| `blueprint.json` | The full design pack, validated against the published schema in its `$schema` field. |
| `BUILD_INSTRUCTIONS.md` | This file. |

Every table currently loads from an **empty placeholder** (a Power Query `#table` with the designed columns and types), so the project opens with no data source and no sign-in. Step 2 replaces them.

## Requirements

- Power BI Desktop, September 2026 release or later (Windows).
- For agents: the Power BI Authoring MCP server (formerly Power BI Modeling MCP): https://github.com/microsoft/powerbi-modeling-mcp. Follow its README to install it and accept its EULA. It can connect to the model open in Power BI Desktop, or to the `Retail Trading Merchandising Performance.SemanticModel/definition` folder.
- Optional: Microsoft's Power BI agent skills in Skills for Fabric: https://github.com/microsoft/skills-for-fabric.

## Step 0: Stop and ask

**Agents: do not start building until a person has answered every question below.** Ask them all at once, record the answers in a file called `ANSWERS.md` next to this one, and change the design only where an answer requires it.

| # | Assumption or open question | What changes if the answer is different |
|---|---|---|
| 1 | Prior-year comparisons use calendar months via SAMEPERIODLASTYEAR, not a 4-4-5 or 52/53-week retail calendar. | Add fiscal week, period and year columns to DimDate and rewrite the PY measures to shift by 364 days or by fiscal period. |
| 2 | UnitPrice excludes VAT and Discount is a line-level £ amount, not a percentage. | Silver must strip VAT or convert the percentage to £; Sales, Discount Rate % and Gross Margin % all change. |
| 3 | The £5M sales target is a monthly whole-estate figure, and FactSalesTarget at store × month sums to it. | If £5M is weekly or annual, the target grain, the Sales KPI bands and the Sales Target measure change. |
| 4 | Store targets cannot be split by product, channel or customer; Sales Target is blank when those dimensions slice. | If channel targets exist, add ChannelKey to FactSalesTarget and remove DimChannel from the blanking condition. |
| 5 | Click & Collect orders are attributed to the WEB virtual store, not the collecting store. | Silver would map the collection store code from Shopify fulfilment data, moving sales between store target lines. |
| 6 | Cost uses the ERP standard cost at order date, not weighted average or landed cost. | Cost of Sales and Gross Margin % change; a daily cost history table would be needed in Gold. |
| 7 | The RLS region mapping is maintained by HR in Entra ID groups, and product hierarchy changes are restated (SCD1). | A different security source needs a mapping table; keeping history would make DimProduct SCD2 with effective dates. |

Also confirm:

- The real connection for each data source in Step 2 (server, database or workspace), and who provides credentials.
- The storage mode: the design says **Direct Lake**.
- How users map to the security rules in Step 6.

## Step 1: Open the project

1. Unzip this folder somewhere outside OneDrive sync if possible, then open `Retail Trading Merchandising Performance.pbip` in Power BI Desktop.
2. Agents: connect the MCP server to the open model (or to the `definition` folder) and list the tables to confirm the connection.
3. Check: 8 tables, 25 measures, 7 relationships. The tables are empty; that is expected.

## Step 2: Connect the real data

Replace each table's placeholder partition with the real source, keeping the column names and types. Storage mode: **Direct Lake** (Reads the Gold Delta tables directly, so no import refresh is needed after the pipeline completes.).

| Table | Source in the design |
|---|---|
| FactSales | SQL Server EPOS and Shopify |
| FactSalesTarget | SQL Server Finance planning schema |
| DimDate | Generated in the Gold layer |
| DimStore | SQL Server ERP store master |
| DimProduct | SQL Server ERP item master |
| DimCustomer | Shopify customers and SQL Server loyalty |
| DimChannel | Gold layer reference table |

Data sources in the design:

- **EPOS & ERP** (SQL Server, refreshed Daily 01:00): Store till transactions, the SKU master, standard costs and the store hierarchy.
- **Shopify Online Store** (Shopify Admin API, refreshed Daily 01:30): Online and click-and-collect orders, line items, discounts and customers.
- **Trading Plan Targets** (SQL Server (Finance planning schema), refreshed Daily 01:00): Monthly sales targets by store, signed off by Finance.

**Direct Lake:** the placeholders are Import partitions. For each data table, replace the partition with a `directLake` partition that points at the matching Lakehouse or Warehouse table, and add the shared Direct Lake expression that connects to the Lakehouse (see the Direct Lake guidance in Microsoft's semantic-model-authoring skill). Keep column names and types matching the Delta tables exactly.
Leave `_Measures` as it is: it holds measures only, and its placeholder is all it needs.

Storage mode caveats to design around:

- Views or RLS defined in the SQL endpoint force DirectQuery fallback, so RLS is defined in the semantic model only.
- Calculated columns are not supported, so all derived columns are built in Gold.
- Run V-Order optimisation and OPTIMIZE after each load to avoid slow cold-cache queries.

## Step 3: Tables, in this order

The tables already exist with their columns, types, descriptions, hidden flags and sort orders. Check each one against `blueprint.json` and fix anything that changed in Step 0.

1. **DimDate** (date table). It is marked as the date table. Keep the date range contiguous with no gaps, covering 3 complete years plus the current year to date, covering 13-month trends and the prior-year comparison..
2. **DimStore** (dimension, SCD type 2). Grain: One row per store version
3. **DimProduct** (dimension, SCD type 1). Grain: One row per SKU
4. **DimCustomer** (dimension, SCD type 1). Grain: One row per customer
5. **DimChannel** (dimension, SCD type 1). Grain: One row per sales channel
6. **FactSales** (fact). Grain: One row per order line (OrderID + SKU)
7. **FactSalesTarget** (fact). Grain: One row per store per calendar month

## Step 4: Relationships

There should be exactly **7** relationships.

| From (many side) | To (one side) | Cardinality | Filter direction | Active |
|---|---|---|---|---|
| FactSales.DateKey | DimDate.DateKey | many-to-one | single | yes |
| FactSales.StoreKey | DimStore.StoreKey | many-to-one | single | yes |
| FactSales.ProductKey | DimProduct.ProductKey | many-to-one | single | yes |
| FactSales.CustomerKey | DimCustomer.CustomerKey | many-to-one | single | yes |
| FactSales.ChannelKey | DimChannel.ChannelKey | many-to-one | single | yes |
| FactSalesTarget.DateKey | DimDate.DateKey | many-to-one | single | yes |
| FactSalesTarget.StoreKey | DimStore.StoreKey | many-to-one | single | yes |

## Step 5: Measures

All 25 measures are in `_Measures` with their DAX, display folder, format string and description. Check that each one evaluates (acceptance check 1). If an answer in Step 0 changes a definition, update the measure and its description together.

## Step 6: Security

The design asks for:

- Row-level security on DimStore[Region], mapped from the Entra ID group to region table maintained by HR.

Roles are not in the model yet, because they depend on how users map to these rules in the client's tenant. Build them once Step 0 confirms the mapping, then test with View as role.

## Step 7: Report pages

The pages exist but are blank. The MCP server builds models, not reports: add the visuals in Power BI Desktop, or with an agent that edits PBIR files (for example the `powerbi-report-cli` skill in Skills for Fabric).

### Executive Summary

Purpose: Shows monthly sales, margin and basket performance against target and last year.
Audience: Trading Director and senior leadership
Opens filtered to: Latest complete month
Slicers: DimDate[MonthYear] (dropdown), DimStore[Region] (dropdown), DimChannel[ChannelName] (buttons)

| Visual | Type | Fields | Filter and formatting |
|---|---|---|---|
| Headline KPIs | kpi_strip | values: [Sales]; values: [Gross Margin %]; values: [Average Basket Value]; tooltip: [Sales YoY %]; tooltip: [Sales Target] | Card status from each KPI's RAG measure, shown as an icon plus the word; Subtext shows the change vs PY |
| Sales vs Last Year - 13 Months | line | axis: DimDate[MonthYear]; values: [Sales]; values: [Sales PY]; values: [Sales Target] | Relative date: last 13 complete months; MonthYear slicer interaction off; PY as a dashed grey line, target as a dotted line; Data labels in £M on the last point only |
| Sales Mix by Channel | donut | legend: DimChannel[ChannelName]; values: [Sales]; tooltip: [Sales YoY %] | Data labels show % of total and category name |
| Sales vs Target by Region | bar | axis: DimStore[Region]; values: [Sales vs Target %]; tooltip: [Sales Variance to Target] | Constant line at 100%; Bar colour from [Sales vs Target RAG] with % data labels; Sorted ascending |
| Department Scorecard | matrix | rows: DimProduct[Department]; values: [Sales]; values: [Sales YoY %]; values: [Gross Margin %]; values: [Gross Margin % Variance] | Icon set from [Gross Margin % RAG] on Gross Margin %; Sorted by Sales descending |

### Merchandise Performance

Purpose: Identifies the categories and SKUs that drive sales, margin and discount.
Audience: Merchandising, Buying and Planning teams
Opens filtered to: Latest complete month
Slicers: DimDate[MonthYear] (dropdown), DimProduct[Department] (list), DimProduct[Season] (buttons)

| Visual | Type | Fields | Filter and formatting |
|---|---|---|---|
| Top Categories by Sales | bar | axis: DimProduct[Category]; values: [Sales]; tooltip: [Sales YoY %] | Top 10 by [Sales]; Data labels in £K; Sorted descending |
| Category Sales vs Margin | scatter | details: DimProduct[Category]; x: [Sales]; y: [Gross Margin %]; size: [Units Sold]; tooltip: [Discount Rate %] | Y constant line at 40% target; Point colour from [Gross Margin % RAG], with RAG named in the tooltip |
| Gross Margin % Trend vs Target | line | axis: DimDate[MonthYear]; values: [Gross Margin %]; values: [Gross Margin % PY]; values: [Gross Margin % Target] | Relative date: last 13 complete months; MonthYear slicer interaction off; Target as a dotted line, PY as a dashed grey line |
| Discount Rate by Department | column | axis: DimProduct[Department]; values: [Discount Rate %]; tooltip: [Discount Amount] | Data labels as % to 1dp; Sorted descending |
| SKU Detail | table | values: DimProduct[SKU]; values: DimProduct[ProductName]; values: DimProduct[Category]; values: [Units Sold]; values: [Sales]; values: [Sales YoY %]; values: [Gross Margin %]; values: [Discount Rate %] | Top 50 by [Sales]; Icon from [Gross Margin % RAG] next to Gross Margin %; Sorted by Sales descending |

### Store & Channel Performance

Purpose: Compares stores and channels against sales target and basket value.
Audience: Regional and Store Operations Managers
Opens filtered to: Latest complete month
Slicers: DimDate[MonthYear] (dropdown), DimStore[Region] (dropdown), DimStore[StoreFormat] (buttons)

| Visual | Type | Fields | Filter and formatting |
|---|---|---|---|
| Stores Furthest Behind Target | bar | axis: DimStore[StoreName]; values: [Sales vs Target %]; tooltip: [Sales Variance to Target] | Bottom 10 by [Sales vs Target %]; Constant line at 100%; Bar colour from [Sales vs Target RAG] with % labels; Sorted ascending |
| Average Basket Value Trend | line | axis: DimDate[MonthYear]; values: [Average Basket Value]; values: [Average Basket Value PY]; values: [Average Basket Value Target] | Relative date: last 13 complete months; MonthYear slicer interaction off; Target as a dotted line at £42; Data labels to £0.00 on the last point |
| Region by Channel | matrix | rows: DimStore[Region]; columns: DimChannel[ChannelName]; values: [Sales]; values: [Orders]; values: [Average Basket Value] | Icon from [Average Basket Value RAG] beside the value; Row subtotals on |
| Store League Table | table | values: DimStore[StoreName]; values: DimStore[Region]; values: DimStore[IsLFL]; values: [Sales]; values: [Sales Target]; values: [Sales vs Target %]; values: [Sales YoY %]; values: [Gross Margin %]; values: [Average Basket Value] | Icon plus status word from [Sales vs Target RAG]; Sorted by Sales vs Target % ascending |

## Acceptance checks

Run these when the build is finished, against the real data. Agents: run the DAX queries through the MCP server and report each result as pass or fail.

### 1. Every measure exists and evaluates

Expected: 25 measures. This query should return one row per measure with no errors (blank values are fine where there is no data):

```dax
EVALUATE
ROW (
    "Gross Sales", [Gross Sales],
    "Discount Amount", [Discount Amount],
    "Sales", [Sales],
    "Discount Rate %", [Discount Rate %],
    "Units Sold", [Units Sold],
    "Orders", [Orders],
    "Average Basket Value", [Average Basket Value],
    "Cost of Sales", [Cost of Sales],
    "Gross Margin", [Gross Margin],
    "Gross Margin %", [Gross Margin %],
    "Sales PY", [Sales PY],
    "Sales YoY %", [Sales YoY %],
    "Gross Margin % PY", [Gross Margin % PY],
    "Average Basket Value PY", [Average Basket Value PY],
    "Sales Target", [Sales Target],
    "Sales vs Target %", [Sales vs Target %],
    "Sales Variance to Target", [Sales Variance to Target],
    "Gross Margin % Target", [Gross Margin % Target],
    "Gross Margin % Variance", [Gross Margin % Variance],
    "Average Basket Value Target", [Average Basket Value Target],
    "Average Basket Value Variance", [Average Basket Value Variance],
    "Selected Period Label", [Selected Period Label],
    "Sales RAG", [Sales RAG],
    "Gross Margin RAG", [Gross Margin RAG],
    "Average Basket Value RAG", [Average Basket Value RAG]
)
```

### 2. Relationships match the design

Expected: 7 relationships, with the cardinality, direction and active flag in Step 4. Agents: list the model's relationships and compare them row by row.

### 3. Display folders, format strings and descriptions

| Measure | Display folder | Format string |
|---|---|---|
| Gross Sales | Sales | £#,0 |
| Discount Amount | Sales | £#,0 |
| Sales | Sales | £#,0 |
| Discount Rate % | Sales | 0.0% |
| Units Sold | Sales | #,0 |
| Orders | Basket | #,0 |
| Average Basket Value | Basket | £#,0.00 |
| Cost of Sales | Margin | £#,0 |
| Gross Margin | Margin | £#,0 |
| Gross Margin % | Margin | 0.0% |
| Sales PY | Time Intelligence | £#,0 |
| Sales YoY % | Time Intelligence | +0.0%;-0.0%;0.0% |
| Gross Margin % PY | Time Intelligence | 0.0% |
| Average Basket Value PY | Time Intelligence | £#,0.00 |
| Sales Target | Targets | £#,0 |
| Sales vs Target % | Targets | 0.0% |
| Sales Variance to Target | Targets | £#,0;-£#,0 |
| Gross Margin % Target | Targets | 0.0% |
| Gross Margin % Variance | Targets | +0.0%;-0.0%;0.0% |
| Average Basket Value Target | Targets | £#,0.00 |
| Average Basket Value Variance | Targets | £#,0.00;-£#,0.00 |
| Selected Period Label | Labels | (text) |
| Sales RAG | RAG | 0 |
| Gross Margin RAG | RAG | 0 |
| Average Basket Value RAG | RAG | 0 |

Every table, column and measure should have a description. Copilot and AI agents use them to answer questions about the model.

### 4. KPIs return sensible values

**Sales** (target £5M per month, higher is better; green ≥ £5,000,000, amber ≥ £4,750,000, red < £4,750,000)

```dax
EVALUATE ROW ( "Value", [Sales], "Status", [Sales RAG] )
```

Expected: one row. The value is in the same units as the design's example (£4,860,000); Status is one of the RAG labels [Sales RAG] returns (for example Green, Amber or Red), or blank.

**Gross Margin %** (target 40%, higher is better; green ≥ 40.0%, amber ≥ 38.0%, red < 38.0%)

```dax
EVALUATE ROW ( "Value", [Gross Margin %], "Status", [Gross Margin RAG] )
```

Expected: one row. The value is in the same units as the design's example (41.2%); Status is one of the RAG labels [Gross Margin RAG] returns (for example Green, Amber or Red), or blank.

**Average Basket Value** (target £42, higher is better; green ≥ £42.00, amber ≥ £40.00, red < £40.00)

```dax
EVALUATE ROW ( "Value", [Average Basket Value], "Status", [Average Basket Value RAG] )
```

Expected: one row. The value is in the same units as the design's example (£39.40); Status is one of the RAG labels [Average Basket Value RAG] returns (for example Green, Amber or Red), or blank.

### 5. Visuals return the expected shape

**Sales vs Last Year - 13 Months**

```dax
EVALUATE SUMMARIZECOLUMNS ( DimDate[MonthYear], "Sales", [Sales] )
```

Expected: one row per DimDate[MonthYear] value that has data, no errors.

**Sales Mix by Channel**

```dax
EVALUATE SUMMARIZECOLUMNS ( DimChannel[ChannelName], "Sales", [Sales] )
```

Expected: one row per DimChannel[ChannelName] value that has data, no errors.

**Sales vs Target by Region**

```dax
EVALUATE SUMMARIZECOLUMNS ( DimStore[Region], "Sales vs Target %", [Sales vs Target %] )
```

Expected: one row per DimStore[Region] value that has data, no errors.

**Department Scorecard**

```dax
EVALUATE SUMMARIZECOLUMNS ( DimProduct[Department], "Gross Margin %", [Gross Margin %] )
```

Expected: one row per DimProduct[Department] value that has data, no errors.

**Top Categories by Sales**

```dax
EVALUATE SUMMARIZECOLUMNS ( DimProduct[Category], "Sales", [Sales] )
```

Expected: one row per DimProduct[Category] value that has data, no errors.

---

Generated by Blueprint BI. The design is a starting point: review the DAX and business logic before production use.
