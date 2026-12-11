"""Generate the three report pages (PBIR) from the approved mockup (design/mockup_p1..3.png).

    python -I etl\\build_report.py
    powerbi-report-author validate "Retail Trading Merchandising Performance.Report"

Close Power BI Desktop first. Rewrites definition/pages/ from scratch every run; keeps the
page names, report.json and the design's Corporate Clean Indigo theme. The Milestone helpers
(etl/milestone_pbir.py) are used with their colour tokens switched to the design's theme.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import milestone_pbir as mp  # noqa: E402
import report_help as rh  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "Retail Trading Merchandising Performance.Report"
PAGES = REPORT / "definition" / "pages"

# ---- the design's theme (blueprint.json "theme") --------------------------------------------
WHITE, RULE, TEXT, MUTED = "#FFFFFF", "#E5E7EB", "#1F2937", "#6B7280"
PRIMARY, SECONDARY, ACCENT, GREY = "#4F46E5", "#312E81", "#818CF8", "#9CA3AF"
GOOD, NEUTRAL, BAD = "#15803D", "#B45309", "#B91C1C"
mp.PAPER, mp.CARD, mp.RULE, mp.INK, mp.BODY, mp.MUTED = WHITE, WHITE, RULE, TEXT, TEXT, MUTED
mp.GOOD, mp.BAD = GOOD, BAD

M = mp.Fields("_Measures")
lit, colour, obj, column = mp.lit, mp.colour, mp.obj, mp.column
# page order is this dict's order: About and How to use first, then the three report pages
PAGE_IDS = {"about": "pgAbout", "guide": "pgGuide", "exec": "420b06b480645f2db969",
            "merch": "6bb1f82c45a0561db4c7", "store": "79e2808a4891524f9095"}
DEFAULT_MONTH = json.loads((ROOT / "design" / "answer_key.json").read_text(encoding="utf-8"))["monthLabel"]


# ---- small helpers ----------------------------------------------------------------------------
def chrome(title: str, subtitle: str | None = None) -> dict:
    out = {
        "padding": obj(top=lit(10.0), bottom=lit(8.0), left=lit(12.0), right=lit(12.0)),
        "dropShadow": obj(show=lit(False)),
        "background": obj(show=lit(True), color=colour(WHITE), transparency=lit(0.0)),
        "border": obj(show=lit(True), color=colour(RULE), radius=lit(8)),
        "title": obj(show=lit(True), text=lit(title), fontSize=lit(11.0), bold=lit(True),
                     fontColor=colour(TEXT), heading=lit("Heading3")),
        "visualTooltip": obj(show=lit(True)),
    }
    if subtitle:
        out["subTitle"] = obj(show=lit(True), text=lit(subtitle), fontSize=lit(8.5), fontColor=colour(MUTED))
    return out


def mexpr(name: str) -> dict:
    return M.expr(name)["expr"]


def rag_cases(rag_measure: str, values: tuple, default) -> dict:
    """Conditional on a RAG measure: 1 -> values[0], 2 -> values[1], else default."""
    cases = [{"Condition": {"Comparison": {"ComparisonKind": 0, "Left": mexpr(rag_measure), "Right": lit(i + 1)["expr"]}},
              "Value": lit(v)["expr"]} for i, v in enumerate(values)]
    return {"expr": {"Conditional": {"Cases": cases, "DefaultValue": lit(default)["expr"]}}}


def rag_fill(rag_measure: str) -> list:
    """Chart fill from a RAG measure (no metadata selector on charts)."""
    return [{"properties": {"fill": {"solid": {"color": rag_cases(rag_measure, (GOOD, NEUTRAL), BAD)}}},
             "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]


def rag_icon(rag_measure: str, on_measure: str) -> dict:
    """Table icon (tick / exclamation / cross) after a column's value, from a RAG measure. Every
    state is an explicit case, so a blank cell (no RAG) gets no icon instead of a red cross."""
    cases = [{"Condition": {"Comparison": {"ComparisonKind": 0, "Left": mexpr(rag_measure), "Right": lit(i)["expr"]}},
              "Value": lit(icon)["expr"]} for i, icon in ((1, "SymbolHigh"), (2, "SymbolMedium"), (3, "SymbolLow"))]
    return {"properties": {"icon": {
        "kind": "Icon",
        "layout": lit("After"),
        "verticalAlignment": lit("Middle"),
        "value": {"expr": {"Conditional": {"Cases": cases}}},
    }}, "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": M.ref(on_measure)}}


def pivot_objects(row_subtotals: bool = False) -> dict:
    o = mp.pivot_objects(image_width=None)
    o["grid"][0]["properties"]["rowPadding"] = lit(3)
    o["columnHeaders"][0]["properties"].update(columnAdjustment=lit("growToFit"), autoSizeColumnWidth=lit(True),
                                                backColor=colour("#F9FAFB"))
    # a total row when asked for; never total columns (they crowd a channel matrix off the panel)
    o["subTotals"] = [{"properties": {"rowSubtotals": lit(row_subtotals), "columnSubtotals": lit(False)}}]
    o["values"] = [{"properties": {"fontSize": lit(9.0), "fontColorPrimary": colour(TEXT),
                                   "backColorPrimary": colour(WHITE), "backColorSecondary": colour(WHITE)}}]
    return o


def ref_line(value: float, label: str) -> list:
    return [{"properties": {"show": lit(True), "displayName": lit(label), "value": lit(value),
                            "lineColor": colour(TEXT), "style": lit("dashed"), "width": lit(1.0),
                            "position": lit("front"), "dataLabelShow": lit(False)},
             "selector": {"id": "1"}}]


def relative_last_13_months(name: str) -> dict:
    """Visual filter: DimDate[Date] in the last 13 complete calendar months (this month excluded)."""
    col = {"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": "Date"}}

    def span(months: int) -> dict:
        return {"DateSpan": {"Expression": {"DateAdd": {"Expression": {"Now": {}}, "Amount": months, "TimeUnit": 2}},
                             "TimeUnit": 2}}
    return {"name": name, "type": "RelativeDate", "howCreated": "User",
            "field": {"Column": {"Expression": {"SourceRef": {"Entity": "DimDate"}}, "Property": "Date"}},
            "filter": {"Version": 2, "From": [{"Name": "d", "Entity": "DimDate", "Type": 0}],
                       "Where": [{"Condition": {"Between": {"Expression": col, "LowerBound": span(-13),
                                                            "UpperBound": span(-1)}}}]}}


def top_n(name: str, table: str, col: str, n: int) -> dict:
    """Visual TopN on a column, ordered by Sum(FactSales[NetSalesAmount]) - which is [Sales]."""
    col_ref = {"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": col}}
    order = {"Aggregation": {"Expression": {"Column": {"Expression": {"SourceRef": {"Source": "f"}},
                                                       "Property": "NetSalesAmount"}}, "Function": 0}}
    return {"name": name, "type": "TopN", "howCreated": "User",
            "field": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": col}},
            "filter": {"Version": 2, "From": [
                {"Name": "subquery", "Type": 2, "Expression": {"Subquery": {"Query": {
                    "Version": 2,
                    "From": [{"Name": "t", "Entity": table, "Type": 0}, {"Name": "f", "Entity": "FactSales", "Type": 0}],
                    "Select": [{**col_ref, "Name": "field"}],
                    "OrderBy": [{"Direction": 2, "Expression": order}],
                    "Top": n}}}},
                {"Name": "t", "Entity": table, "Type": 0}],
                "Where": [{"Condition": {"In": {"Expressions": [col_ref], "Table": {"SourceRef": {"Source": "subquery"}}}}}]}}


def series_styles(styles: list[tuple[str, str, str, float]]) -> dict:
    """lineChart per-series colour, line style and width: (measure, hex, solid|dashed|dotted, width)."""
    return {
        "dataPoint": [{"properties": {"fill": colour(c)}, "selector": {"metadata": M.ref(m)}} for m, c, _, _ in styles],
        "lineStyles": [{"properties": {"lineStyle": lit(s), "strokeWidth": lit(w)}, "selector": {"metadata": M.ref(m)}}
                       for m, _, s, w in styles],
    }


def axes(value_fmt_units: str | None = None) -> dict:
    return {"categoryAxis": mp.axis(), "valueAxis": mp.axis(gridlines=True),
            "legend": [{"properties": {"show": lit(True), "position": lit("Top"), "fontSize": lit(8.5),
                                       "labelColor": colour(MUTED)}}]}


# ---- slicers ---------------------------------------------------------------------------------
def sync(node: dict, group: str) -> dict:
    node["visual"]["syncGroup"] = {"groupName": group, "fieldChanges": True, "filterChanges": True}
    return node


def month_slicer(slug: str, x: int, y: int, w: int) -> dict:
    node = mp.dropdown(f"vMonth{slug}", x, y, w, 80, 300, "DimDate", "MonthYear", "MONTH")
    node["visual"]["objects"]["selection"] = obj(singleSelect=lit(True))
    node["visual"]["objects"]["general"] = [{"properties": {
        "orientation": lit(0), "filter": {"filter": mp.in_filter("s", "DimDate", "MonthYear", [DEFAULT_MONTH])}}}]
    return sync(node, "Month")


def region_slicer(slug: str, x: int, y: int, w: int) -> dict:
    return sync(mp.dropdown(f"vRegion{slug}", x, y, w, 80, 310, "DimStore", "Region", "REGION"), f"Region")


def tile_slicer(name: str, x: int, y: int, w: int, h: int, table: str, col: str, columns: int, header: str | None) -> dict:
    """Button slicer with no forced choice: nothing selected = all."""
    node = mp.button_slicer(name, x, y, w, h, 320, table, col, "", columns, header=header)
    o = node["visual"]["objects"]
    del o["general"]
    o["selection"] = [{"properties": {"strictSingleSelect": lit(False), "singleSelect": lit(False),
                                      "selectAllCheckboxEnabled": lit(False)}}]
    o["fillCustom"][1]["properties"]["fillColor"] = colour(PRIMARY)
    o["outline"][1]["properties"]["lineColor"] = colour(PRIMARY)
    o["value"][0]["properties"]["fontColor"] = colour(TEXT)
    o["value"][1]["properties"]["fontColor"] = colour(WHITE)
    o["layout"][0]["properties"]["cellPadding"] = lit(4)
    if header:
        node["visual"]["visualContainerObjects"]["title"][0]["properties"]["fontColor"] = colour(MUTED)
    return node


def list_slicer(name: str, x: int, y: int, w: int, h: int, table: str, col: str, header: str) -> dict:
    node = mp.dropdown(name, x, y, w, h, 330, table, col, header)
    o = node["visual"]["objects"]
    o["data"] = [{"properties": {"mode": lit("Basic")}}]
    o["general"] = [{"properties": {"orientation": lit(1)}}]
    o["selection"] = obj(selectAllCheckboxEnabled=lit(False), singleSelect=lit(False))
    o["items"][0]["properties"]["textSize"] = lit(8.5)
    return node


# ---- masthead -------------------------------------------------------------------------------
def masthead(slug: str, title: str, ref: str, back: bool = False,
             period_measure: str | None = "Selected Period Label", period_width: int = 420) -> list[dict]:
    extra = [mp.back_button(f"vBack{slug}", 896, 12, 104, 28, 75, fill=WHITE, text_colour=SECONDARY, outline=WHITE)] if back else []
    if period_measure:   # 420 wide on report pages, clear of the slicers that start at x 452
        extra.append(mp.dynamic_text(f"vPeriod{slug}", 18, 98, period_width, 28, 90, M.expr(period_measure),
                                     size=10.0, color=MUTED))
    return extra + [
        mp.textbox(f"vBand{slug}", 0, 0, mp.CANVAS_W, 52, 50, [[{"text": "", "size": 6, "color": SECONDARY}]], background=SECONDARY),
        mp.textbox(f"vBrand{slug}", 16, 10, 520, 32, 60, [[{"text": "Retail Trading ", "size": 13, "color": WHITE, "bold": True},
                                                          {"text": "& Merchandising Performance", "size": 13, "color": ACCENT}]]),
        mp.textbox(f"vRef{slug}", 1016, 14, 400, 24, 70, [[{"text": ref, "size": 8, "color": "#C7D2FE", "bold": True,
                                                           "family": "Consolas", "spacing": "2px", "align": "right"}]]),
        mp.textbox(f"vTitle{slug}", 16, 58, 600, 40, 80, [[{"text": title, "size": 20, "color": TEXT, "bold": True}]]),
    ]


def card(name: str, x: int, measure: str) -> dict:
    return mp.svg_image(name, x, 148, 450, 124, 200, M.expr(measure))


def chart(name, vtype, x, y, w, h, z, title, subtitle, query, objects, filters=None) -> dict:
    return mp.visual(name, vtype, x, y, w, h, z, query=query, objects=objects, container=chrome(title, subtitle), filters=filters)


def cat(table: str, col: str) -> dict:
    return column(table, col)


# ---- pages -----------------------------------------------------------------------------------
def trend_line(name, x, y, w, h, title, subtitle, measures: list[tuple[str, str, str, float]]) -> dict:
    q = {"queryState": {"Category": {"projections": [cat("DimDate", "MonthYear")]},
                        "Y": {"projections": [M.m(m) for m, *_ in measures]}},
         "sortDefinition": {"sort": [{"field": cat("DimDate", "MonthYear")["field"], "direction": "Ascending"}],
                            "isDefaultSort": True}}
    objects = {**axes(), **series_styles(measures)}
    return chart(name, "lineChart", x, y, w, h, 400, title, subtitle, q, objects, filters=[relative_last_13_months(f"f13{name}")])


def page_exec() -> tuple[dict, list[dict]]:
    s = "Exec"
    v = masthead(s, "Executive Summary", "01 / EXECUTIVE SUMMARY")
    v += [month_slicer(s, 626, 56, 170), region_slicer(s, 808, 56, 170),
          sync(tile_slicer(f"vChannel{s}", 990, 60, 426, 72, "DimChannel", "ChannelName", 3, "CHANNEL"), "Channel")]
    v += [card(f"vCardSales{s}", 24, "Card Sales"), card(f"vCardGM{s}", 495, "Card Gross Margin"),
          card(f"vCardABV{s}", 966, "Card Average Basket Value")]
    line = trend_line(f"vSalesTrend{s}", 24, 288, 920, 292, "Sales vs Last Year - 13 Months",
                      "Net sales by month against last year and target · last 13 complete months, ignores the month slicer",
                      [("Sales", PRIMARY, "solid", 3.0), ("Sales PY", GREY, "dashed", 2.0), ("Sales Target", SECONDARY, "dotted", 2.0)])
    donut_q = {"queryState": {"Category": {"projections": [cat("DimChannel", "ChannelName")]},
                              "Y": {"projections": [M.m("Sales")]},
                              "Tooltips": {"projections": [M.m("Sales YoY %")]}}}
    donut_colours = {"Store": SECONDARY, "Online": PRIMARY, "Click & Collect": ACCENT}
    donut_obj = {
        "labels": [{"properties": {"show": lit(True), "labelStyle": lit("Category, percent of total"), "fontSize": lit(9.0),
                                   "color": colour(TEXT)}}],
        "legend": [{"properties": {"show": lit(False)}}],
        "dataPoint": [{"properties": {"fill": colour(c)}, "selector": {"data": [{"scopeId": {"Comparison": {
            "ComparisonKind": 0, "Left": {"Column": {"Expression": {"SourceRef": {"Entity": "DimChannel"}}, "Property": "ChannelName"}},
            "Right": lit(k)["expr"]}}}]}} for k, c in donut_colours.items()],
    }
    donut = chart(f"vMix{s}", "donutChart", 960, 288, 456, 292, 410, "Sales Mix by Channel", "Share of net sales this month",
                  donut_q, donut_obj)
    region_q = {"queryState": {"Category": {"projections": [cat("DimStore", "Region")]},
                               "Y": {"projections": [M.m("Sales vs Target %")]},
                               "Tooltips": {"projections": [M.m("Sales Variance to Target")]}},
                "sortDefinition": mp.sort_by(M.m("Sales vs Target %"), "Ascending")}
    region_obj = {"categoryAxis": mp.axis(maxMarginFactor=lit(30)), "valueAxis": mp.axis(gridlines=True),
                  "labels": [{"properties": {"show": lit(True), "fontSize": lit(9.0), "color": colour(TEXT)}}],
                  "dataPoint": rag_fill("Sales vs Target RAG"), "y1AxisReferenceLine": ref_line(1.0, "Target")}
    region = chart(f"vRegionTarget{s}", "barChart", 24, 596, 688, 280, 420, "Sales vs Target by Region",
                   "Net sales as a share of target · dashed line = 100% · right-click a region to drill through", region_q, region_obj)
    dept_q = {"queryState": {"Rows": {"projections": [cat("DimProduct", "Department")]},
                             "Values": {"projections": [M.m("Sales", "Net sales"), M.m("Sales YoY %"), M.m("Gross Margin %"),
                                                        M.m("Gross Margin % Variance", "vs 40% target")]}},
              "sortDefinition": mp.sort_by(M.m("Sales"))}
    dept_obj = pivot_objects()
    dept_obj["values"].append(rag_icon("Gross Margin RAG", "Gross Margin %"))
    dept = chart(f"vDept{s}", "pivotTable", 728, 596, 688, 280, 430, "Department Scorecard",
                 "Sorted by net sales · icon = gross margin against the 40% target · right-click to drill through", dept_q, dept_obj)
    v += [line, donut, region, dept]
    pg = mp.page(PAGE_IDS["exec"], "Executive Summary")
    pg["visualInteractions"] = [{"source": f"vMonth{s}", "target": line["name"], "type": "NoFilter"}]
    return pg, v


def page_merch() -> tuple[dict, list[dict]]:
    s = "Merch"
    v = masthead(s, "Merchandise Performance", "02 / MERCHANDISE", back=True)
    v += [month_slicer(s, 452, 56, 160),
          sync(list_slicer(f"vDepartment{s}", 626, 50, 790, 54, "DimProduct", "Department", "DEPARTMENT"), "Department"),
          tile_slicer(f"vSeason{s}", 626, 104, 790, 44, "DimProduct", "Season", 11, None)]
    cat_q = {"queryState": {"Category": {"projections": [cat("DimProduct", "Category")]},
                            "Y": {"projections": [M.m("Sales")]},
                            "Tooltips": {"projections": [M.m("Sales YoY %")]}},
             "sortDefinition": mp.sort_by(M.m("Sales"))}
    cat_obj = {"categoryAxis": mp.axis(maxMarginFactor=lit(30)), "valueAxis": [{"properties": {"show": lit(False), "showAxisTitle": lit(False)}}],
               "labels": [{"properties": {"show": lit(True), "labelDisplayUnits": lit(1000), "labelPrecision": lit(0),
                                          "fontSize": lit(9.0), "color": colour(TEXT)}}],
               "dataPoint": [{"properties": {"defaultColor": colour(PRIMARY)}}]}
    topcat = chart(f"vTopCat{s}", "barChart", 24, 152, 688, 306, 400, "Top Categories by Sales",
                   "Top 10 categories by net sales this month", cat_q, cat_obj,
                   filters=[top_n(f"fTop10{s}", "DimProduct", "Category", 10)])
    sc_q = {"queryState": {"Category": {"projections": [cat("DimProduct", "Category")]},
                           "X": {"projections": [M.m("Sales")]}, "Y": {"projections": [M.m("Gross Margin %")]},
                           "Size": {"projections": [M.m("Units Sold")]},
                           "Tooltips": {"projections": [M.m("Discount Rate %"), M.m("Gross Margin RAG")]}}}
    sc_obj = {"categoryAxis": mp.axis(gridlines=False), "valueAxis": mp.axis(gridlines=True),
              "dataPoint": rag_fill("Gross Margin RAG"),
              "categoryLabels": [{"properties": {"show": lit(True), "fontSize": lit(8.0), "color": colour(TEXT)}}],
              "y1AxisReferenceLine": ref_line(0.4, "40% target")}
    scatter = chart(f"vScatter{s}", "scatterChart", 728, 152, 688, 306, 410, "Category Sales vs Margin",
                    "Each bubble is a category · size = units · colour = margin RAG (green, amber, red) · dashed = 40% target",
                    sc_q, sc_obj)
    gm = trend_line(f"vGMTrend{s}", 24, 472, 688, 222, "Gross Margin % Trend vs Target",
                    "Last 13 complete months · ignores the month slicer",
                    [("Gross Margin %", PRIMARY, "solid", 3.0), ("Gross Margin % PY", GREY, "dashed", 2.0),
                     ("Gross Margin % Target", SECONDARY, "dotted", 2.0)])
    disc_q = {"queryState": {"Category": {"projections": [cat("DimProduct", "Department")]},
                             "Y": {"projections": [M.m("Discount Rate %")]},
                             "Tooltips": {"projections": [M.m("Discount Amount")]}},
              "sortDefinition": mp.sort_by(M.m("Discount Rate %"))}
    disc_obj = {"categoryAxis": mp.axis(), "valueAxis": mp.axis(gridlines=True),
                "labels": [{"properties": {"show": lit(True), "fontSize": lit(9.0), "color": colour(TEXT)}}],
                "dataPoint": [{"properties": {"defaultColor": colour(PRIMARY)}}]}
    disc = chart(f"vDiscount{s}", "columnChart", 728, 472, 688, 222, 420, "Discount Rate by Department",
                 "Discount as a share of gross sales this month", disc_q, disc_obj)
    sku_q = {"queryState": {"Rows": {"projections": [cat("DimProduct", "SKU")]},
                            "Values": {"projections": [M.m("Product Name", "Product"), M.m("Product Category", "Category"),
                                                       M.m("Units Sold"), M.m("Sales", "Net sales"), M.m("Sales YoY %"),
                                                       M.m("Gross Margin %"), M.m("Discount Rate %")]}},
             "sortDefinition": mp.sort_by(M.m("Sales"))}
    sku_obj = pivot_objects()
    sku_obj["values"].append(rag_icon("Gross Margin RAG", "Gross Margin %"))
    sku = chart(f"vSKU{s}", "pivotTable", 24, 708, 1392, 168, 430, "SKU Detail",
                "Top 50 SKUs by net sales this month · scroll for more · icon = gross margin against 40%", sku_q, sku_obj,
                filters=[top_n(f"fTop50{s}", "DimProduct", "SKU", 50)])
    v += [topcat, scatter, gm, disc, sku]
    pg = mp.page(PAGE_IDS["merch"], "Merchandise Performance")
    pg["visualInteractions"] = [{"source": f"vMonth{s}", "target": gm["name"], "type": "NoFilter"}]
    drill(pg, "Merch", "DimProduct", "Department")
    return pg, v


def page_store() -> tuple[dict, list[dict]]:
    s = "Store"
    v = masthead(s, "Store & Channel Performance", "03 / STORES & CHANNELS", back=True)
    v += [month_slicer(s, 626, 56, 170), region_slicer(s, 808, 56, 170),
          tile_slicer(f"vFormat{s}", 990, 60, 426, 72, "DimStore", "StoreFormat", 4, "STORE FORMAT")]
    bot_q = {"queryState": {"Category": {"projections": [cat("DimStore", "StoreName")]},
                            "Y": {"projections": [M.m("Sales vs Target %")]},
                            "Tooltips": {"projections": [M.m("Sales Variance to Target")]}},
             "sortDefinition": mp.sort_by(M.m("Sales vs Target %"), "Ascending")}
    bot_obj = {"categoryAxis": mp.axis(maxMarginFactor=lit(40)), "valueAxis": [{"properties": {"show": lit(False), "showAxisTitle": lit(False)}}],
               "labels": [{"properties": {"show": lit(True), "fontSize": lit(9.0), "color": colour(TEXT)}}],
               "dataPoint": rag_fill("Sales vs Target RAG"), "y1AxisReferenceLine": ref_line(1.0, "Target")}
    bottom = chart(f"vBehind{s}", "barChart", 24, 148, 688, 296, 400, "Stores Furthest Behind Target",
                   "Bottom 10 stores by net sales as a share of target · dashed line = 100%", bot_q, bot_obj,
                   filters=[M.range_filter(f"fBottom10{s}", "Store Behind Target Rank", 1, 10)])
    abv = trend_line(f"vABVTrend{s}", 728, 148, 688, 296, "Average Basket Value Trend",
                     "Last 13 complete months · ignores the month slicer · dotted line = £42 target",
                     [("Average Basket Value", PRIMARY, "solid", 3.0), ("Average Basket Value PY", GREY, "dashed", 2.0),
                      ("Average Basket Value Target", SECONDARY, "dotted", 2.0)])
    fmt_q = {"queryState": {"Rows": {"projections": [column("DimStore", "StoreFormat", "Store format")]},
                            "Columns": {"projections": [column("DimChannel", "ChannelName", "Channel")]},
                            "Values": {"projections": [M.m("Sales", "Net sales"), M.m("Orders", "Baskets"),
                                                       M.m("Average Basket Value", "Basket value")]}}}
    fmt_obj = pivot_objects(row_subtotals=True)
    fmt_obj["grid"][0]["properties"]["rowPadding"] = lit(1)
    fmt_obj["values"].append(rag_icon("Average Basket Value RAG", "Average Basket Value"))
    fmt = chart(f"vFormatChannel{s}", "pivotTable", 24, 458, 900, 232, 410, "Store Format by Channel",
                "Net sales, baskets and basket value · icon = basket value against £42", fmt_q, fmt_obj)
    reg_q = {"queryState": {"Rows": {"projections": [cat("DimStore", "Region")]},
                            "Values": {"projections": [M.m("Sales", "Net sales"), M.m("Orders", "Baskets"),
                                                       M.m("Average Basket Value", "Basket value")]}},
             "sortDefinition": mp.sort_by(M.m("Sales"))}
    reg_obj = pivot_objects()
    reg_obj["grid"][0]["properties"]["rowPadding"] = lit(1)
    reg_obj["values"].append(rag_icon("Average Basket Value RAG", "Average Basket Value"))
    reg = chart(f"vRegionBasket{s}", "pivotTable", 940, 458, 476, 232, 420, "Region", "Basket value by region", reg_q, reg_obj)
    lg_q = {"queryState": {"Rows": {"projections": [column("DimStore", "StoreName", "Store")]},
                           "Values": {"projections": [M.m("Store Region", "Region"), M.m("Store LFL", "LFL"),
                                                      M.m("Sales", "Net sales"), M.m("Sales Target"),
                                                      M.m("Sales vs Target %"), M.m("Sales vs Target Status", "Status"),
                                                      M.m("Sales YoY %"), M.m("Gross Margin %"),
                                                      M.m("Average Basket Value", "Basket value")]}},
            "sortDefinition": mp.sort_by(M.m("Sales vs Target %"), "Ascending")}
    lg_obj = pivot_objects()
    lg_obj["values"].append(rag_icon("Sales vs Target RAG", "Sales vs Target Status"))
    league = chart(f"vLeague{s}", "pivotTable", 24, 704, 1392, 172, 430, "Store League Table",
                   "Every store, weakest against target first · scroll for more", lg_q, lg_obj)
    v += [bottom, abv, fmt, reg, league]
    pg = mp.page(PAGE_IDS["store"], "Store & Channel Performance")
    pg["visualInteractions"] = [{"source": f"vMonth{s}", "target": abv["name"], "type": "NoFilter"}]
    drill(pg, "Store", "DimStore", "Region")
    return pg, v


def drill(pg: dict, slug: str, table: str, col: str) -> None:
    """Make a normal (visible) page a drill-through target for one field. Only the drilled field
    comes across (acceptsFilterContext None); the synced slicers carry the month."""
    fname = f"fDrill{slug}"
    f = {"name": fname, "field": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": col}},
         "type": "Categorical", "howCreated": "Drillthrough"}
    pg["filterConfig"] = {"filters": [f]}
    pg["pageBinding"] = {"name": f"Pod{slug}", "type": "Drillthrough", "acceptsFilterContext": "None",
                         "parameters": [{"name": f"Param_{fname}", "boundFilter": fname, "fieldExpr": f["field"]}]}


# ---- write -----------------------------------------------------------------------------------
def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


# ---- About and How to use -------------------------------------------------------------------
# What each page's interactions are, written here beside the pages that create them: when an
# interaction changes, change its line in the same edit.
HOW_TO = {
    "exec": ["The three cards show this month against target and last year, with a status icon and word.",
             "Right-click a region or a department to drill through to its page.",
             "Pick a channel to see its share; target figures go blank, as targets are set by store."],
    "merch": ["The top 10 categories and top 50 SKUs are ranked by net sales in the current filters.",
              "Bubble colour is margin status; the dashed line is the 40% target.",
              "Reached by drill-through, only the department comes across; the month follows."],
    "store": ["Stores furthest behind: the 10 lowest against target in the current filters.",
              "The league table lists every store, weakest first; scroll for more.",
              "Reached by drill-through, only the region comes across; the month follows."],
}

THEME = rh.Theme(text=TEXT, muted=MUTED, rule=RULE, card=WHITE, primary=PRIMARY, on_primary=WHITE,
                 soft="#EEF2FF", good=GOOD, neutral=NEUTRAL, bad=BAD)

REPORT = rh.ReportInfo(
    purpose="",   # read from blueprint.json in main()
    audience="",
    data_notes=[
        "Synthetic: every row comes from a seeded generator shaped to the design's KPIs. No real retailer, store, "
        "product or customer is described.",
        "Net sales are quantity times price less line discount, excluding VAT. Returns are negative lines on their "
        "own transactions.",
        "A basket is an order with positive net sales, so return-only transactions don't count.",
        "Online and Click & Collect orders belong to the web store, in the Online region.",
        "Targets are set by store and month: £5M a month for the whole estate in 2026.",
        "Last year means the same calendar period, cut at the same day as the latest sales.",
        "Designed for Direct Lake over a Fabric Lakehouse, ready by 06:00 daily. This build imports the synthetic "
        "files instead.",
    ],
    built_from="Designed in Blueprint BI and built with Claude Code through the Power BI Modeling MCP. The model's "
               "data, these pages and the checks are generated from Python, and every figure was compared with pandas.",
    links=[("Read the case study", "https://www.milestonebi.com/retail-trading/"),
           ("Source on GitHub", "https://github.com/owilliams84/powerbi-retail-trading")],
    coverage_measure="About Data Coverage",
    getting_around=[
        "Use the page tabs, or the Open page buttons on About.",
        "Right-click a region or a department on Executive Summary and choose Drill through.",
        "After a drill, Back at the top of the page returns you. In Power BI Desktop, Ctrl+click buttons.",
        "Hover a bar, point or cell for its details.",
    ],
    filtering=[
        "Month picks one month and is shared by every page. The report opens on the latest complete month at the "
        "time it was built.",
        "Region is shared by Executive Summary and Store & Channel. Channel, Store format, Department and Season "
        "apply to their own page. Click a button again to clear it.",
        "The 13-month trends ignore the month, so they always show the last 13 complete months.",
        "Targets exist by store and month only: with a channel, department or season picked, target figures are blank.",
        "Click a bar or row to filter the rest of the page; click it again to clear.",
    ],
    colour_notes=[
        "In tables, a tick, an exclamation mark or a cross goes with each colour, so status never depends on colour alone.",
        "Green, amber and red only ever show status against a target, never size.",
    ],
)


def help_pages(built: dict[str, tuple[dict, list[dict]]]) -> list[tuple[dict, list[dict]]]:
    bp = json.loads((ROOT / "blueprint.json").read_text(encoding="utf-8"))
    REPORT.purpose = bp["scope"]["purpose"]
    REPORT.audience = bp["audience"]
    by_title = {p["name"]: p for p in bp["pages"]}
    pages = []
    for i, key in enumerate(["exec", "merch", "store"], start=1):
        pg, visuals = built[key]
        spec = by_title[pg["displayName"]]
        pages.append(rh.PageInfo(name=pg["name"], title=pg["displayName"], ref=f"{i:02d}", question=spec["purpose"],
                                 audience=spec["audience"], visuals=rh.chart_titles(visuals), how_to=HOW_TO[key]))
    measures = rh.measure_docs(ROOT / "Retail Trading Merchandising Performance.SemanticModel" / "definition" /
                               "tables" / "_Measures.tmdl")
    about = rh.about_page(mp, THEME, masthead, PAGE_IDS["about"], PAGE_IDS["guide"], REPORT, pages, M)
    guide = rh.guide_page(mp, THEME, masthead, PAGE_IDS["guide"], REPORT, pages, measures)
    return [about, guide]


def main() -> None:
    built = {"exec": page_exec(), "merch": page_merch(), "store": page_store()}
    builds = help_pages(built) + list(built.values())
    for pid in PAGE_IDS.values():
        shutil.rmtree(PAGES / pid, ignore_errors=True)
    for pg, visuals in builds:
        pg["$schema"] = mp.PAGE_SCHEMA
        names = [x["name"] for x in visuals]
        assert len(names) == len(set(names)), f"duplicate visual names on {pg['displayName']}"
        write_json(PAGES / pg["name"] / "page.json", pg)
        for node in visuals:
            write_json(PAGES / pg["name"] / "visuals" / node["name"] / "visual.json", node)
        print(f"  {pg['displayName']}: {len(visuals)} visuals")
    write_json(PAGES / "pages.json", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.0.0/schema.json",
        "pageOrder": list(PAGE_IDS.values()), "activePageName": PAGE_IDS["about"]})
    print(f"default month {DEFAULT_MONTH}")


if __name__ == "__main__":
    main()
