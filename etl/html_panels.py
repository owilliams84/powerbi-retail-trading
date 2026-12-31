"""The HTML panel on Store & Channel Performance: every store on one line against its target.

    python -I etl\\html_panels.py      writes the measure into the model; close Power BI Desktop first

The template, the stylesheet and the measure that fills it. Placed by etl/build_report.py, and worked
out a second time in pandas by etl/html_panels_preview.py. Colours are the report's own theme.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from milestone_html import BASE_CSS, STILL, dax, fmt  # noqa: E402
from milestone_pbir import add_table_refs, measure as M, measure_table_tmdl, tagger, write_lines  # noqa: E402

ENTITY, TARGET_MEASURE = "Panel Metrics", "Stores Against Target HTML"
DEFN = Path(__file__).resolve().parents[1] / "Retail Trading Merchandising Performance.SemanticModel" / "definition"

LEFT, SPAN = 45, 774          # px: where the scale starts, and its length
MIDDLE, REACH, GRID = 102, 84, 2    # px: the line the circles sit on, how far off it they may go, in steps of
BIGGEST, SMALLEST = 40, 3     # px: circle radius
WHOLE = 58                    # px: the radius a circle for every store together would have
PLACES = 30                   # stores the packing has room for; any after that sit on the line
SCALES = [(30, 5), (70, 10), (160, 20), (None, 50)]    # points covered, and the gap between labels

CSS = BASE_CSS + """
.fl { position: relative; height: 212px; }
.fl i { position: absolute; display: flex; align-items: center; justify-content: center; width: calc(var(--r) * 2px); height: calc(var(--r) * 2px); margin: calc(var(--r) * -1px); border-radius: 50%; box-shadow: 0 0 0 1px #FFFFFF; font-size: 12px; font-style: normal; font-weight: 600; color: #FFFFFF; animation: run 1.4s cubic-bezier(.2,.7,.2,1) backwards; }
@keyframes run { from { transform: translateX(calc(var(--x) * -1px)); opacity: 0; } }
.fl .u { background: #B91C1C; } .fl .o { background: #4F46E5; }
.goal { position: absolute; top: 0; height: 188px; border-left: 2px dashed #1F2937; }
.goal b { position: absolute; top: 0; font-size: 13px; line-height: 16px; font-weight: 600; color: #1F2937; white-space: nowrap; }
.goal .r { left: 8px; } .goal .l { right: 10px; }
.ax { position: absolute; top: 192px; width: 60px; margin-left: -30px; text-align: center; font-size: 13px; line-height: 18px; color: #6B7280; }
""".replace("#636366", "#6B7280") + STILL
CSS = CSS.replace("#636366", "#6B7280").replace("#3A3A3C", "#1F2937").replace("#000000", "#1F2937")

T = {
    "panel": "<div class='panel'><h2>{title}</h2><p class='note'>Sales as a share of target, {period}. Circle size is sales. "
             "Hover for the store.{also}</p><div class='fl'><div class='goal' style='left:{goal}px'><b class='{side}'>On target</b></div>"
             "{circles}{labels}</div></div>",
    "circle": "<i class='{tone}' style='left:{x}px;top:{y}px;--r:{r};--x:{x2}' title='{name}: {share}% of target, {sales}'>{word}</i>",
    "label": "<span class='ax' style='left:{x}px'>{points}%</span>",
}


def r9(e: str, pattern: str = "0") -> str:
    """FORMAT after settling to nine decimals, so both engines round a tie the same way."""
    return fmt(f"ROUND({e}, 9)", pattern)


def target_dax() -> str:
    step = "SWITCH(TRUE(), " + ", ".join(f"_wide <= {w}, {s}" for w, s in SCALES[:-1]) + f", {SCALES[-1][1]})"
    out = [f"""
VAR _stores =
    FILTER(ADDCOLUMNS(VALUES(DimStore[StoreName]), "@S", [Sales] + 0, "@T", [Sales Target]), [@T] > 0)
VAR _n = COUNTROWS(_stores)
VAR _big = MAXX(_stores, [@S])
VAR _all = SUMX(_stores, MAX(0, [@S]))
VAR _size = MIN({BIGGEST}, {WHOLE} * SQRT(DIVIDE(_big, _all)))
VAR _shares = ADDCOLUMNS(_stores, "@P", ROUND(100 * DIVIDE([@S], [@T]), 9))
VAR _min = MIN(100, MINX(_shares, [@P]))
VAR _max = MAX(100, MAXX(_shares, [@P]))
VAR _wide = _max - _min
VAR _step = {step}
VAR _lo = _step * INT(_min / _step)
VAR _hi = MAX(_lo + _step, -_step * INT(-_max / _step))
VAR _c =
    ADDCOLUMNS(
        _shares,
        "@N", VAR _s = [@S] VAR _name = DimStore[StoreName] RETURN COUNTROWS(FILTER(_stores, [@S] > _s || ([@S] = _s && DimStore[StoreName] < _name))) + 1,
        "@X", ROUND({LEFT} + {SPAN} * ([@P] - _lo) / (_hi - _lo), 1),
        "@R", MAX({SMALLEST}, ROUND(_size * SQRT(MAX(0, DIVIDE([@S], _big))), 1))
    )
VAR _spots = GENERATESERIES(-{REACH}, {REACH}, {GRID})
VAR _p1 = ADDCOLUMNS(FILTER(_c, [@N] = 1), "@Y", 0)"""]
    # Largest first, each store takes the spot nearest the line where it covers no other, or covers least.
    for i in range(2, PLACES + 1):
        out.append(f"""
VAR _p{i} =
    UNION(_p{i - 1}, ADDCOLUMNS(FILTER(_c, [@N] = {i}), "@Y",
        VAR _x = [@X]
        VAR _r = [@R]
        VAR _near = FILTER(_p{i - 1}, ABS([@X] - _x) < [@R] + _r + 1)
        VAR _tried = ADDCOLUMNS(FILTER(_spots, ABS([Value]) <= {REACH} - _r), "@Over", VAR _y = [Value] RETURN ROUND(MAX(0, MAXX(_near, [@R] + _r + 1 - SQRT(([@X] - _x) ^ 2 + ([@Y] - _y) ^ 2))), 1))
        RETURN MINX(TOPN(1, _tried, [@Over], ASC, 2 * ABS([Value]) + IF([Value] > 0, 1, 0), ASC), [Value]) + 0))""")
    out.append(f"""
VAR _placed = UNION(_p{PLACES}, ADDCOLUMNS(FILTER(_c, [@N] > {PLACES}), "@Y", 0))
VAR _behind = COUNTROWS(FILTER(_c, [@S] < [@T])) + 0
VAR _bigBehind = NOT ISEMPTY(FILTER(_c, [@N] = 1 && [@S] < [@T]))
VAR _worst = TOPN(1, _c, [@P], ASC, DimStore[StoreName], ASC)
VAR _worstName = MAXX(_worst, DimStore[StoreName])
VAR _worstShare = {r9('MAXX(_worst, [@P])', '0.0')} & "%"
VAR _open = NOT ISEMPTY(FILTER(DimDate, NOT DimDate[IsCompleteMonth]))
VAR _title =
    SWITCH(
        TRUE(),
        _open && _n = 1, _worstName & IF(_behind = 0, " has already reached target", " has not reached target yet"),
        _open && _behind = _n, "None of the " & _n & " stores has reached target yet",
        _open, (_n - _behind) & " of " & _n & " stores " & IF(_n - _behind = 1, "has", "have") & " already reached target",
        _n = 1, _worstName & " is at " & _worstShare & " of target",
        _behind = 0, IF(_n = 2, "Both stores are", "All " & _n & " stores are") & " on or ahead of target",
        _behind = _n, IF(_n = 2, "Both stores are", "All " & _n & " stores are") & " behind target",
        _behind = 1, "1 of " & _n & " stores is behind target, " & IF(_bigBehind, "and it is the biggest", "but not the biggest"),
        _behind & " of " & _n & " stores are behind target, " & IF(_bigBehind, "and the biggest is one of them", "but the biggest is not one of them")
    )
VAR _from = {fmt('MIN(DimDate[Date])', 'mmmm yyyy')}
VAR _to = {fmt('MAX(DimDate[Date])', 'mmmm yyyy')}
VAR _key = MAX(FactSales[DateKey])
VAR _through = DATE(QUOTIENT(_key, 10000), MOD(QUOTIENT(_key, 100), 100), MOD(_key, 100))
VAR _also =
    IF(
        _open,
        " Sales to " & {fmt('_through', 'd mmmm')} & "; targets are for whole months.",
        IF(_behind > 0 && _n > 1, " Furthest behind: " & _worstName & ", " & _worstShare & ".", "")
    )
VAR _goal = {LEFT} + {SPAN} * (100 - _lo) / (_hi - _lo)
VAR _circles =
    CONCATENATEX(
        _placed,
        VAR _name = SUBSTITUTE(SUBSTITUTE(DimStore[StoreName], "&", "&amp;"), "'", "’")
        VAR _sales = IF([@S] >= 999500, "£" & {r9('[@S] / 1000000', '0.0')} & "m", "£" & {r9('[@S] / 1000', '0')} & "k")
        RETURN
            {dax(T['circle'], tone='IF([@S] < [@T], "u", "o")', x=r9('[@X]', '0.0'), y=r9(f'{MIDDLE} + [@Y]'), r=r9('[@R]', '0.0'),
                 x2=r9('[@X]', '0.0'), name='_name', share=r9('[@P]', '0.0'), sales='_sales',
                 word='IF(DimStore[StoreName] = "Online Store" && [@R] >= 25, "Online", "")')},
        "",
        [@N], ASC
    )
VAR _labels =
    CONCATENATEX(
        GENERATESERIES(_lo + 0, _hi + 0, _step + 0),
        {dax(T['label'], x=r9(f'{LEFT} + {SPAN} * ([Value] - _lo) / (_hi - _lo)', '0.0'), points=r9('[Value]'))},
        "",
        [Value], ASC
    )
RETURN
    IF(
        _n > 0,
        {dax(T['panel'], title='_title', period='IF(_from = _to, "", _from & " to ") & _to', also='_also', goal=r9('_goal', '0.0'),
             side='IF(_goal > 740, "l", "r")', circles='_circles', labels='_labels')}
    )""")
    return "".join(out)


def main() -> None:
    write_lines(DEFN / "tables" / f"{ENTITY}.tmdl", measure_table_tmdl(
        ENTITY, [M(TARGET_MEASURE, target_dax(), None,
                   "Store & Channel Performance's moving chart as HTML: each store placed by sales as a share of target, "
                   "sized by sales, with a headline that counts the stores behind.")],
        tagger("6c1f3a52-7d0e-4b8a-9f25-1e4b7c9d2a60", "html-panels"),
        "HTML panel on Store & Channel Performance. Generated by etl/html_panels.py - edit that, not this."))
    add_table_refs(DEFN / "model.tmdl", [ENTITY], after="ref table _Measures")
    print(f"{ENTITY}: {TARGET_MEASURE}, {len(target_dax()):,} characters")


if __name__ == "__main__":
    main()
