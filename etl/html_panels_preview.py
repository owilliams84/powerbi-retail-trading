"""Draw the store panel without Power BI, check it against HTML Content Secure's published rules,
and write the DAX that checks the live model.

    python -I etl\\html_panels_preview.py [store.html] [state, such as "Dec 2026" or "Nov 2026, London"]

The figures are worked out in pandas from data/synthetic, then put through the templates the measure
uses. etl/checks/verify_html_panels.dax then asks the model whether it returns exactly that text.
"""

from __future__ import annotations

import sys
from decimal import ROUND_HALF_UP, Decimal
from math import floor, sqrt
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import milestone_html as mh  # noqa: E402
from html_panels import (BIGGEST, CSS, GRID, LEFT, MIDDLE, PLACES, REACH, SCALES, SMALLEST, SPAN, T, TARGET_MEASURE, WHOLE)  # noqa: E402
from milestone_html import fill  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "synthetic"
SPOTS = sorted(range(-REACH, REACH + 1, GRID), key=lambda y: 2 * abs(y) + (y > 0))


def rounded(x: float, places: int = 0) -> str:
    n = Decimal(str(round(float(x), 9))).quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP)
    return str(abs(n) if n == 0 else n)


def load():
    stores = pd.read_csv(DATA / "dim_store.csv")[["StoreKey", "StoreName", "Region", "StoreFormat"]]
    sales = pd.concat([pd.read_csv(p, usecols=["DateKey", "StoreKey", "NetSalesAmount"]) for p in sorted(DATA.glob("fact_sales_20*.csv.gz"))])
    through = pd.to_datetime(str(sales.DateKey.max()))
    sales["Month"] = sales.DateKey // 100
    target = pd.read_csv(DATA / "fact_sales_target.csv")
    target["Month"] = target.DateKey // 100
    both = pd.concat([sales.groupby(["Month", "StoreKey"]).NetSalesAmount.sum().round(4).rename("S"),
                      target.groupby(["Month", "StoreKey"]).SalesTargetAmount.sum().round(4).rename("T")], axis=1).fillna(0).reset_index()
    return both.merge(stores), through


def panel(d: pd.DataFrame, through, crowded: list) -> str:
    months = sorted(d.Month.unique())
    is_open = months[-1] == through.year * 100 + through.month and not through.is_month_end
    s = d.groupby("StoreName")[["S", "T"]].sum().round(4)
    s = s[s["T"] > 0].reset_index().sort_values(["S", "StoreName"], ascending=[False, True])
    n, big = len(s), s.S.max()
    assert n <= PLACES, n
    s["P"] = (100 * s.S / s["T"]).round(9)
    low, high = min(100, s.P.min()), max(100, s.P.max())
    step = next(gap for wide, gap in SCALES if wide is None or high - low <= wide)
    lo = step * floor(low / step)
    hi = max(lo + step, -step * floor(-high / step))
    size = min(BIGGEST, WHOLE * sqrt(big / s.S.clip(lower=0).sum()))
    placed, circles = [], ""
    for store in s.itertuples():
        x = float(rounded(LEFT + SPAN * (store.P - lo) / (hi - lo), 1))
        r = max(SMALLEST, float(rounded(size * sqrt(max(0, store.S / big)), 1)))
        def over(y):
            return float(rounded(max([0] + [c + r + 1 - sqrt((a - x) ** 2 + (b - y) ** 2) for a, b, c in placed if abs(a - x) < c + r + 1]), 1))
        y = min((y for y in SPOTS if abs(y) <= REACH - r), key=over) if placed else 0    # SPOTS is nearest first
        if over(y) > 1:
            crowded.append((int(months[0]), len(months), store.StoreName, over(y)))
        placed.append((x, y, r))
        name = store.StoreName.replace("&", "&amp;").replace("'", "’")
        circles += fill(T["circle"], tone="u" if store.S < store.T else "o", x=rounded(x, 1), y=MIDDLE + y, r=rounded(r, 1), x2=rounded(x, 1),
                        name=name, share=rounded(store.P, 1),
                        sales=f"£{rounded(store.S / 1e6, 1)}m" if store.S >= 999500 else f"£{rounded(store.S / 1e3)}k",
                        word="Online" if store.StoreName == "Online Store" and r >= 25 else "")
    behind, big_behind = int((s.S < s["T"]).sum()), s.S.iloc[0] < s["T"].iloc[0]
    worst = s.sort_values(["P", "StoreName"]).iloc[0]
    share, everyone = rounded(worst.P, 1) + "%", "Both stores are" if n == 2 else f"All {n} stores are"
    if is_open:
        title = (f"{worst.StoreName} has {'already reached target' if not behind else 'not reached target yet'}" if n == 1
                 else f"None of the {n} stores has reached target yet" if behind == n
                 else f"{n - behind} of {n} stores {'has' if n - behind == 1 else 'have'} already reached target")
        also = f" Sales to {through.day} {through:%B}; targets are for whole months."
    else:
        title = (f"{worst.StoreName} is at {share} of target" if n == 1
                 else f"{everyone} on or ahead of target" if not behind
                 else f"{everyone} behind target" if behind == n
                 else f"1 of {n} stores is behind target, {'and it is the biggest' if big_behind else 'but not the biggest'}" if behind == 1
                 else f"{behind} of {n} stores are behind target, "
                      f"{'and the biggest is one of them' if big_behind else 'but the biggest is not one of them'}")
        also = f" Furthest behind: {worst.StoreName}, {share}." if behind and n > 1 else ""
    first, last = (pd.to_datetime(str(m), format="%Y%m") for m in (months[0], months[-1]))
    goal = LEFT + SPAN * (100 - lo) / (hi - lo)
    return fill(T["panel"], title=title, period=("" if first == last else f"{first:%B %Y} to ") + f"{last:%B %Y}", also=also,
                goal=rounded(goal, 1), side="l" if goal > 740 else "r", circles=circles,
                labels="".join(fill(T["label"], x=rounded(LEFT + SPAN * (p - lo) / (hi - lo), 1), points=p) for p in range(lo, hi + 1, step)))


def main() -> None:
    d, through = load()
    mh.check_css(CSS)
    shown, rows, crowded = {}, [], []
    d["Label"] = pd.to_datetime(d.Month.astype(str), format="%Y%m").dt.strftime("%b %Y")
    months = [None, *d.drop_duplicates("Month").sort_values("Month").Label]
    picks = [("", None)] + [(f", {v}", (c, v)) for c in ("Region", "StoreFormat") for v in sorted(d[c].unique())]
    for month in months:
        for label, pick in picks:
            # Every month for the whole estate; the slicers on the latest months and on all of them.
            if pick and month and month not in months[-3:]:
                continue
            part = d if month is None else d[d.Label == month]
            where = [] if month is None else [f"DimDate[MonthYear] = \"{month}\""]
            if pick:
                part = part[part[pick[0]] == pick[1]]
                where.append(f"DimStore[{pick[0]}] = \"{pick[1]}\"")
            key = f"{month or 'All months'}{label}"
            shown[key] = panel(part, through, crowded)
            mh.check(shown[key])
            rows.append((key, f"CALCULATE([{TARGET_MEASURE}]{''.join(', ' + w for w in where)})", shown[key]))
    # The two empty answers: a channel has no target.
    rows.append(("A channel picked", f"CALCULATE(COALESCE([{TARGET_MEASURE}], \"none\"), DimChannel[ChannelName] = \"Store\")", "none"))
    out = ROOT / "etl" / "checks" / "verify_html_panels.dax"
    out.parent.mkdir(exist_ok=True)
    out.write_text(mh.checks_query(
        "// Store & Channel Performance, the HTML panel: run in Power BI Desktop's DAX query view, after a refresh.\n"
        f"// {len(rows)} checks. Each compares the measure with the text worked out in pandas by etl/html_panels_preview.py,\n"
        "// which wrote this file. Every row should say True.\n", rows), encoding="utf-8", newline="\n")
    print(f"HTML and stylesheet pass the visual's published rules; {len(rows)} checks written")
    print("circles that touch another, and by how many px:", crowded or "none")
    if len(sys.argv) > 1:
        import build_report
        key = sys.argv[2] if len(sys.argv) > 2 else build_report.DEFAULT_MONTH
        Path(sys.argv[1]).write_text(mh.preview(build_report.page_store()[1], {TARGET_MEASURE: shown[key]}), encoding="utf-8")


if __name__ == "__main__":
    main()
