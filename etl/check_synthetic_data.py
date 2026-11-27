"""Integrity checks on the synthetic files, and the reference numbers the DAX results must match.

    python -I etl\\check_synthetic_data.py
"""

from pathlib import Path

import pandas as pd

D = Path(__file__).resolve().parents[1] / "data" / "synthetic"
f = pd.read_csv(D / "fact_sales.csv.gz", dtype={"OrderID": "string"})
t = pd.read_csv(D / "fact_sales_target.csv")
dd = pd.read_csv(D / "dim_date.csv")
ds = pd.read_csv(D / "dim_store.csv")
dp = pd.read_csv(D / "dim_product.csv")
dc = pd.read_csv(D / "dim_customer.csv")
ch = pd.read_csv(D / "dim_channel.csv")

checks = []


def check(name, ok, detail=""):
    checks.append((name, bool(ok), detail))


check("grain OrderID + ProductKey unique", not f.duplicated(["OrderID", "ProductKey"]).any())
for col, dim, key in [("DateKey", dd, "DateKey"), ("StoreKey", ds, "StoreKey"), ("ProductKey", dp, "ProductKey"),
                      ("CustomerKey", dc, "CustomerKey"), ("ChannelKey", ch, "ChannelKey")]:
    missing = set(f[col].unique()) - set(dim[key])
    check(f"FactSales.{col} all in dimension", not missing, f"{len(missing)} missing")
    check(f"{dim.columns[0]} key unique", not dim[key].duplicated().any())
check("FactSalesTarget keys in dimensions", set(t.DateKey) <= set(dd.DateKey) and set(t.StoreKey) <= set(ds.StoreKey))
check("FactSalesTarget one row per store per month", not t.duplicated(["DateKey", "StoreKey"]).any())
check("DimDate contiguous", (pd.to_datetime(dd.Date).diff().dropna() == pd.Timedelta(days=1)).all())
check("Net = Gross - Discount", ((f.GrossSalesAmount - f.DiscountAmount - f.NetSalesAmount).abs() < 0.011).all())
check("Gross = Quantity x UnitPrice", ((f.Quantity * f.UnitPrice - f.GrossSalesAmount).abs() < 0.011).all())
online = f[f.ChannelKey.isin([2, 3])]
web = int(ds.loc[ds.StoreCode == "WEB", "StoreKey"].iloc[0])
check("Online and Click & Collect on the WEB store", (online.StoreKey == web).all())
ret_orders = f[f.Quantity < 0].OrderID.unique()
check("returns are return-only transactions", not f[f.OrderID.isin(ret_orders)].Quantity.gt(0).any())

t["Year"] = t.DateKey // 10000
month_tot = t.groupby("DateKey").SalesTargetAmount.sum()
check("2026 target = £5,000,000 every month",
      (month_tot[month_tot.index // 10000 == 2026].round(2) == 5_000_000).all())

# Leeds Briggate: SCD2 row change on 2025-01-01
leeds = ds[ds.StoreCode == "NWE03"].set_index("IsCurrent")
old_k, new_k = int(leeds.loc[False, "StoreKey"]), int(leeds.loc[True, "StoreKey"])
check("Leeds sales before 2025 use the old row", (f[(f.StoreKey == new_k)].DateKey >= 20250101).all()
      and (f[(f.StoreKey == old_k)].DateKey < 20250101).all())

w = max(len(c[0]) for c in checks)
for name, ok, detail in checks:
    print(f"  {'PASS' if ok else 'FAIL'}  {name.ljust(w)}  {detail}")
print(f"\n{sum(ok for _, ok, _ in checks)}/{len(checks)} checks passed\n")

# Reference values for the DAX comparison
f["Month"] = f.DateKey // 100
baskets = f.groupby(["Month", "OrderID"]).NetSalesAmount.sum().reset_index()
orders = baskets[baskets.NetSalesAmount > 0].groupby("Month").OrderID.count()
m = f.groupby("Month").agg(Sales=("NetSalesAmount", "sum"), Cost=("CostAmount", "sum"),
                           Gross=("GrossSalesAmount", "sum"), Disc=("DiscountAmount", "sum"), Units=("Quantity", "sum"))
m["Orders"] = orders
m.to_csv(D / "_reference_by_month.csv", float_format="%.4f")
tot_b = f.groupby("OrderID").NetSalesAmount.sum()
print("whole period:  Sales £{:,.2f}  Orders {:,}  Units {:,}  Cost £{:,.2f}  Target £{:,.2f}".format(
    f.NetSalesAmount.sum(), int((tot_b > 0).sum()), int(f.Quantity.sum()), f.CostAmount.sum(), t.SalesTargetAmount.sum()))
print(m.tail(3).round(2).to_string())
