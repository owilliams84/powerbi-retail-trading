"""Answer key: every number the three report pages show, computed in pandas from the source files.

    python -I design\\answer_key.py [--month 2026-10]      # writes design\\answer_key.json

The mockup is drawn from this file, and the DAX checks after the build compare against it.
Default state: the latest complete month, all regions, channels, departments and seasons.
Definitions follow the measures in blueprint.json (net sales, baskets with positive net sales,
prior year = the same calendar month last year, Sales vs Target RAG: green >= 100%, amber >= 95%).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "synthetic"


def load():
    f = pd.read_csv(D / "fact_sales.csv.gz", dtype={"OrderID": "string"})
    f["Month"] = f.DateKey // 100
    t = pd.read_csv(D / "fact_sales_target.csv")
    t["Month"] = t.DateKey // 100
    st = pd.read_csv(D / "dim_store.csv")
    pr = pd.read_csv(D / "dim_product.csv")
    ch = pd.read_csv(D / "dim_channel.csv")
    f = (f.merge(st[["StoreKey", "StoreName", "Region", "StoreFormat", "IsLFL"]], on="StoreKey")
          .merge(pr[["ProductKey", "SKU", "ProductName", "Department", "Category", "Season"]], on="ProductKey")
          .merge(ch[["ChannelKey", "ChannelName"]], on="ChannelKey"))
    t = t.merge(st[["StoreKey", "StoreName", "Region", "IsLFL"]], on="StoreKey")
    return f, t


def kpis(x: pd.DataFrame, by: list[str] | None = None) -> pd.DataFrame:
    """Sales, gross, discount, cost, units and baskets (orders with positive net sales) per group."""
    by = by or []
    keys = by + ["OrderID"]
    b = x.groupby(keys, observed=True).NetSalesAmount.sum().reset_index()
    orders = (b[b.NetSalesAmount > 0].groupby(by, observed=True).OrderID.count() if by
              else pd.Series([int((b.NetSalesAmount > 0).sum())]))
    agg = (x.groupby(by, observed=True) if by else x.assign(_k=0).groupby("_k")).agg(
        Sales=("NetSalesAmount", "sum"), Gross=("GrossSalesAmount", "sum"), Discount=("DiscountAmount", "sum"),
        Cost=("CostAmount", "sum"), Units=("Quantity", "sum"))
    agg["Orders"] = orders.values if not by else orders
    agg["GM"] = (agg.Sales - agg.Cost) / agg.Sales.where(agg.Sales > 0)
    agg["ABV"] = agg.Sales / agg.Orders.where(agg.Orders > 0)
    agg["DiscRate"] = agg.Discount / agg.Gross.where(agg.Gross > 0)
    return agg


def rag(value, green, amber):
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    return 1 if value >= green else 2 if value >= amber else 3


def clean(v):
    if isinstance(v, (np.floating, float)):
        return None if np.isnan(v) else round(float(v), 6)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    return v


def records(df: pd.DataFrame) -> list[dict]:
    return [{k: clean(v) for k, v in r.items()} for r in df.reset_index().to_dict("records")]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", default=None, help="yyyy-mm; default the latest complete month")
    args = ap.parse_args()
    f, t = load()
    dd = pd.read_csv(D / "dim_date.csv")
    complete = dd[dd.IsCompleteMonth.astype(str).str.lower() == "true"].MonthYearSort.max()
    month = int(args.month.replace("-", "")) if args.month else int(complete)
    py = month - 100
    months13 = sorted(dd.MonthYearSort[dd.MonthYearSort <= complete].unique())[-13:]
    label = {int(r.MonthYearSort): r.MonthYear for r in dd.drop_duplicates("MonthYearSort").itertuples()}

    cur, prev = f[f.Month == month], f[f.Month == py]
    tc = t[t.Month == month]

    def with_py(by, extra_target=False):
        a = kpis(cur, by)
        p = kpis(prev, by)[["Sales", "GM", "ABV"]].add_suffix("PY")
        a = a.join(p, how="left")
        a["YoY"] = (a.Sales - a.SalesPY) / a.SalesPY.where(a.SalesPY > 0)
        if extra_target:
            tg = tc.groupby(by).SalesTargetAmount.sum().rename("Target")
            a = a.join(tg, how="outer")
            a["vsTarget"] = a.Sales / a.Target.where(a.Target > 0)
            a["Variance"] = a.Sales - a.Target
            a["vsTargetRAG"] = [rag(v, 1.0, 0.95) for v in a.vsTarget]
        a["GMRAG"] = [rag(v, 0.40, 0.38) for v in a.GM]
        a["ABVRAG"] = [rag(v, 42, 40) for v in a.ABV]
        return a

    tot = kpis(cur).iloc[0]
    tot_py = kpis(prev).iloc[0]
    target = tc.SalesTargetAmount.sum()
    out = {
        "month": month, "monthLabel": label[month],
        "periodLabel": (lambda s, e: f"Period: {s.day} {s:%b %Y} to {e.day} {e:%b %Y}")(
            pd.Timestamp(str(month) + "01"), pd.Timestamp(str(month) + "01") + pd.offsets.MonthEnd(0)),
        "kpi": {
            "Sales": clean(tot.Sales), "SalesPY": clean(tot_py.Sales), "SalesYoY": clean((tot.Sales - tot_py.Sales) / tot_py.Sales),
            "SalesTarget": clean(target), "SalesRAG": rag(tot.Sales, 5_000_000, 4_750_000),
            "GM": clean(tot.GM), "GMPY": clean(tot_py.GM), "GMRAG": rag(tot.GM, 0.40, 0.38),
            "ABV": clean(tot.ABV), "ABVPY": clean(tot_py.ABV), "ABVRAG": rag(tot.ABV, 42, 40),
            "Orders": clean(tot.Orders), "Units": clean(tot.Units), "DiscRate": clean(tot.DiscRate),
        },
    }

    # 13-month trends (the month slicer does not filter these)
    trend = kpis(f[f.Month.isin(months13)], ["Month"])
    trend_py = kpis(f[f.Month.isin([m - 100 for m in months13])], ["Month"])
    trend_py.index = trend_py.index + 100
    tt = t[t.Month.isin(months13)].groupby("Month").SalesTargetAmount.sum()
    out["trend"] = [{"month": int(m), "label": label[int(m)], "Sales": clean(trend.Sales.get(m)),
                     "SalesPY": clean(trend_py.Sales.get(m)), "Target": clean(tt.get(m)),
                     "GM": clean(trend.GM.get(m)), "GMPY": clean(trend_py.GM.get(m)),
                     "ABV": clean(trend.ABV.get(m)), "ABVPY": clean(trend_py.ABV.get(m))} for m in months13]

    ch = with_py(["ChannelName"])
    ch["Share"] = ch.Sales / ch.Sales.sum()
    out["channel"] = records(ch[["Sales", "Share", "YoY"]])
    out["region"] = records(with_py(["Region"], True)[["Sales", "Target", "vsTarget", "Variance", "vsTargetRAG"]]
                            .sort_values("vsTarget"))
    dep = with_py(["Department"])
    dep["GMVar"] = dep.GM - 0.40
    out["department"] = records(dep[["Sales", "YoY", "GM", "GMVar", "GMRAG", "DiscRate", "Discount"]].sort_values("Sales", ascending=False))
    cat = with_py(["Category"])
    out["categoryTop10"] = records(cat[["Sales", "YoY"]].sort_values("Sales", ascending=False).head(10))
    out["categoryScatter"] = records(cat[["Sales", "GM", "Units", "DiscRate", "GMRAG"]])
    sku = with_py(["SKU", "ProductName", "Category"])
    out["skuTop50"] = records(sku[["Units", "Sales", "YoY", "GM", "DiscRate", "GMRAG"]].sort_values("Sales", ascending=False).head(50))

    store = with_py(["StoreName"], True)
    meta = f.drop_duplicates("StoreName").set_index("StoreName")[["Region", "IsLFL"]]
    cur_region = t.drop_duplicates("StoreName", keep="last").set_index("StoreName").Region   # current row
    store = store.join(meta[["IsLFL"]]).join(cur_region.rename("Region"))
    out["storeBottom10"] = records(store[["Sales", "Target", "vsTarget", "Variance", "vsTargetRAG"]].sort_values("vsTarget").head(10))
    out["storeLeague"] = records(store[["Region", "IsLFL", "Sales", "Target", "vsTarget", "vsTargetRAG", "YoY", "GM", "ABV"]]
                                 .sort_values("vsTarget"))
    rc = kpis(cur, ["Region", "ChannelName"])
    out["regionChannel"] = records(rc[["Sales", "Orders", "ABV"]].assign(ABVRAG=[rag(v, 42, 40) for v in rc.ABV]))
    rt = kpis(cur, ["Region"])
    out["regionTotals"] = records(rt[["Sales", "Orders", "ABV"]])
    ct = kpis(cur, ["ChannelName"])
    out["channelTotals"] = records(ct[["Sales", "Orders", "ABV"]])

    path = ROOT / "design" / "answer_key.json"
    path.write_text(json.dumps(out, indent=1), encoding="utf-8")
    k = out["kpi"]
    print(f"{out['monthLabel']}: sales £{k['Sales']:,.2f} ({k['SalesYoY']:+.1%}), GM {k['GM']:.1%}, ABV £{k['ABV']:.2f}, "
          f"orders {k['Orders']:,}, target £{k['SalesTarget']:,.0f}")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
