"""Generate SYNTHETIC data for the Retail Trading & Merchandising Performance model.

    python -I etl\\generate_synthetic_data.py            # writes data\\synthetic\\*.csv(.gz)

Every row is invented. Nothing here comes from a real retailer. The data exists so the model,
measures and report can be built and checked before the real Gold tables are available, and
it is shaped to the design in blueprint.json and the answers in ANSWERS.md:

* 3 complete calendar years plus the current year to date (2023-01-01 to AS_OF).
* One row per order line (OrderID + SKU); returns are negative-quantity lines on their own
  return-only transactions, which the [Orders] measure must not count as baskets.
* UnitPrice excludes VAT; DiscountAmount is a line-level GBP amount (assumption 2).
* Online and Click & Collect orders sit on the WEB virtual store (assumption 5).
* Cost = quantity x ERP standard unit cost for the order's year (assumption 6).
* FactSalesTarget is store x month and sums to GBP 5,000,000 a month for the whole estate in
  the current year (assumption 3), deflated by the planned growth rate for earlier years.
* DimStore is SCD2: Leeds Briggate moves from North West to Midlands on 2025-01-01, so its
  older sales keep the old row. Targets use the current row, as the design says.
* Unmatched Shopify SKUs go to the -1 Unknown product; anonymous sales to the -1 Guest customer.

Volumes are realistic for the design's KPIs (about GBP 4.9M net sales and 120k+ baskets a
month), so the fact table is about 9 million rows. It is written gzipped.
The generator is seeded: the same SEED gives byte-identical files.
"""

from __future__ import annotations

import calendar
import gzip
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 20261126
AS_OF = date(2026, 12, 10)          # last day with sales: "yesterday" when this was generated
START = date(2023, 1, 1)
DATE_END = date(2026, 12, 31)       # the date table runs to the end of the current year
CURRENT_YEAR = 2026

BASE_MONTHLY_SALES = 4_900_000      # planned net sales, average month of the current year
GROWTH = 0.038                      # planned year-on-year growth (the design's sample: +3.8%)
ESTATE_TARGET = 5_000_000           # monthly whole-estate target, current year
N_CUSTOMERS = 180_000

OUT = Path(__file__).resolve().parents[1] / "data" / "synthetic"
rng = np.random.default_rng(SEED)

# --------------------------------------------------------------------------------------------
# Channels
# --------------------------------------------------------------------------------------------
CHANNELS = pd.DataFrame({
    "ChannelKey": [1, 2, 3],
    "ChannelName": ["Store", "Online", "Click & Collect"],
    "ChannelSortOrder": [1, 2, 3],
})
STORE, ONLINE, CNC = 1, 2, 3

# --------------------------------------------------------------------------------------------
# Stores (fictional estate; names follow the design's examples)
# code, name, region, format, open date, planned share of store-channel sales, performance
# (actual sales / plan: below 1 means the store trails its target)
# --------------------------------------------------------------------------------------------
STORE_LIST = [
    ("LON01", "Oxford Street",          "London",     "High Street", date(2008, 3, 14), 9.0, 0.96),
    ("LON02", "Covent Garden",          "London",     "High Street", date(2012, 5, 2),  5.5, 1.04),
    ("LON03", "Westfield Stratford",    "London",     "High Street", date(2013, 9, 19), 5.0, 1.06),
    ("LON04", "Brent Cross",            "London",     "High Street", date(2010, 4, 8),  4.0, 0.97),
    ("LON05", "Croydon Whitgift",       "London",     "High Street", date(2009, 10, 1), 2.8, 0.88),
    ("SEA01", "Brighton Churchill Sq",  "South East", "High Street", date(2011, 6, 23), 3.6, 1.02),
    ("SEA02", "Bluewater",              "South East", "Retail Park", date(2014, 3, 6),  4.6, 1.05),
    ("SEA03", "Reading Oracle",         "South East", "High Street", date(2012, 11, 15), 3.0, 0.99),
    ("SEA04", "Guildford High St",      "South East", "High Street", date(2015, 2, 26), 2.4, 1.01),
    ("SEA05", "Bicester Village",       "South East", "Outlet",      date(2016, 7, 7),  3.2, 1.08),
    ("MID01", "Birmingham Bullring",    "Midlands",   "High Street", date(2010, 9, 9),  5.2, 0.90),
    ("MID02", "Nottingham Victoria",    "Midlands",   "High Street", date(2013, 4, 18), 3.0, 0.95),
    ("MID03", "Leicester Highcross",    "Midlands",   "High Street", date(2014, 10, 2), 2.7, 0.97),
    ("MID04", "Merry Hill",             "Midlands",   "Retail Park", date(2017, 3, 30), 3.1, 1.00),
    ("MID05", "Coventry Cathedral Lanes", "Midlands", "High Street", date(2025, 4, 10), 2.0, 0.86),
    ("NWE01", "Manchester Arndale",     "North West", "High Street", date(2009, 8, 20), 6.0, 0.87),
    ("NWE02", "Liverpool One",          "North West", "High Street", date(2011, 10, 13), 4.4, 0.98),
    ("NWE03", "Leeds Briggate",         "North West", "High Street", date(2012, 3, 1),  3.6, 0.89),
    ("NWE04", "Trafford Centre",        "North West", "Retail Park", date(2015, 5, 21), 4.8, 1.03),
    ("NWE05", "Cheshire Oaks",          "North West", "Outlet",      date(2018, 9, 6),  2.9, 1.07),
    ("SCO01", "Glasgow Buchanan St",    "Scotland",   "High Street", date(2010, 11, 25), 4.6, 0.92),
    ("SCO02", "Edinburgh Princes St",   "Scotland",   "High Street", date(2011, 4, 14), 4.2, 1.00),
    ("SCO03", "Aberdeen Union Sq",      "Scotland",   "High Street", date(2016, 10, 27), 2.1, 0.94),
    ("SCO04", "Fort Kinnaird",          "Scotland",   "Retail Park", date(2019, 3, 14), 2.3, 1.02),
]
WEB = ("WEB", "Online Store", "Online", "Online", date(2014, 1, 1))
LEEDS_MOVE = date(2025, 1, 1)                                  # SCD2: Leeds -> Midlands
REFIT = ("LON02", date(2024, 2, 5), date(2024, 2, 25))         # Covent Garden closed for a refit
FAR_FUTURE = date(9999, 12, 31)


def build_stores() -> pd.DataFrame:
    rows = []
    key = 1
    for code, name, region, fmt, opened, *_ in STORE_LIST:
        lfl = opened <= date(AS_OF.year - 1, AS_OF.month, 1) and code != REFIT[0]
        if code == "NWE03":
            rows.append((key, code, name, "North West", fmt, opened, lfl, opened, LEEDS_MOVE - timedelta(1), False))
            key += 1
            rows.append((key, code, name, "Midlands", fmt, opened, lfl, LEEDS_MOVE, FAR_FUTURE, True))
        else:
            rows.append((key, code, name, region, fmt, opened, lfl, opened, FAR_FUTURE, True))
        key += 1
    code, name, region, fmt, opened = WEB
    rows.append((key, code, name, region, fmt, opened, True, opened, FAR_FUTURE, True))
    return pd.DataFrame(rows, columns=["StoreKey", "StoreCode", "StoreName", "Region", "StoreFormat",
                                       "OpenDate", "IsLFL", "EffectiveFrom", "EffectiveTo", "IsCurrent"])


# --------------------------------------------------------------------------------------------
# Products: department -> categories (typical price including VAT, standard cost / ex-VAT price)
# --------------------------------------------------------------------------------------------
DEPARTMENTS = {
    "Womenswear":  ("WW", 0.30, {"Dresses": (39, 0.50), "Knitwear": (32, 0.52), "Tops": (19, 0.48),
                                 "Denim": (36, 0.54), "Outerwear": (69, 0.55)}),
    "Menswear":    ("MW", 0.22, {"Shirts": (28, 0.52), "Knitwear": (34, 0.53), "Denim": (38, 0.55),
                                 "Outerwear": (75, 0.56), "T-Shirts": (14, 0.47)}),
    "Kidswear":    ("KW", 0.12, {"Kids Tops": (10, 0.50), "Kids Denim": (16, 0.55),
                                 "Schoolwear": (12, 0.60), "Kids Outerwear": (26, 0.57)}),
    "Footwear":    ("FW", 0.15, {"Trainers": (48, 0.63), "Boots": (59, 0.60), "Sandals": (24, 0.58)}),
    "Accessories": ("AC", 0.12, {"Bags": (29, 0.48), "Jewellery": (12, 0.38), "Hats & Scarves": (14, 0.45)}),
    "Home":        ("HM", 0.09, {"Bedding": (34, 0.47), "Candles": (10, 0.40), "Cushions": (16, 0.44)}),
}
ADJ = ["Ribbed", "Relaxed", "Classic", "Cropped", "Oversized", "Linen", "Cotton", "Wool-Blend", "Pleated",
       "Quilted", "Slim", "Wide-Leg", "Textured", "Utility", "Soft-Touch", "Organic", "Striped", "Washed"]
NOUN = {"Dresses": ["Midi Dress", "Wrap Dress", "Shirt Dress", "Slip Dress"], "Knitwear": ["Jumper", "Cardigan", "Roll Neck"],
        "Tops": ["Blouse", "Vest", "Tee"], "Denim": ["Straight Jeans", "Bootcut Jeans", "Denim Jacket"],
        "Outerwear": ["Puffer Jacket", "Trench Coat", "Parka"], "Shirts": ["Oxford Shirt", "Overshirt", "Poplin Shirt"],
        "T-Shirts": ["Crew Tee", "Polo", "Henley"], "Kids Tops": ["Kids Tee", "Kids Hoodie"], "Kids Denim": ["Kids Jeans", "Kids Dungarees"],
        "Schoolwear": ["School Polo", "School Trousers", "School Skirt"], "Kids Outerwear": ["Kids Raincoat", "Kids Puffer"],
        "Trainers": ["Runner", "Court Trainer", "Chunky Trainer"], "Boots": ["Chelsea Boot", "Ankle Boot", "Hiker Boot"],
        "Sandals": ["Slider", "Strappy Sandal"], "Bags": ["Tote", "Crossbody Bag", "Backpack"], "Jewellery": ["Hoop Earrings", "Chain Necklace", "Bangle"],
        "Hats & Scarves": ["Beanie", "Bucket Hat", "Scarf"], "Bedding": ["Duvet Set", "Throw"], "Candles": ["Scented Candle", "Reed Diffuser"],
        "Cushions": ["Velvet Cushion", "Boucle Cushion"]}
BRANDS = ["Northline", "Harbour & Co", "Studio Ash", "Kinfolk Kids", "Strand", "Fettle", "Oakmere Home"]
SEASONS = [f"{s}{y % 100:02d}" for y in range(2022, 2027) for s in ("SS", "AW")]


def season_start(season: str) -> date:
    year = 2000 + int(season[2:])
    return date(year, 2, 1) if season.startswith("SS") else date(year, 8, 1)


def build_products() -> pd.DataFrame:
    rows = []
    key = 1
    used = set()
    for dept, (prefix, _, cats) in DEPARTMENTS.items():
        for cat, (price, cost_ratio) in cats.items():
            code3 = "".join(ch for ch in cat.upper() if ch.isalpha())[:3]
            n = int(rng.integers(22, 38))
            for _ in range(n):
                while True:
                    sku = f"{prefix}-{code3}-{int(rng.integers(10000, 99999))}"
                    if sku not in used:
                        used.add(sku)
                        break
                season = SEASONS[int(rng.integers(0, len(SEASONS)))]
                core = rng.random() < 0.2                       # core lines sell all year round
                brand = ("Kinfolk Kids" if dept == "Kidswear" else "Oakmere Home" if dept == "Home"
                         else BRANDS[int(rng.integers(0, 5))])
                inc_vat = max(4.0, round(price * float(rng.lognormal(0, 0.28)))) - 0.01
                rows.append(dict(ProductKey=key, SKU=sku, ProductName=f"{ADJ[int(rng.integers(0, len(ADJ)))]} {NOUN[cat][int(rng.integers(0, len(NOUN[cat])))]}",
                                 Department=dept, Category=cat, Brand=brand, Season=season,
                                 _price=round(inc_vat / 1.2, 2), _cost_ratio=cost_ratio * float(rng.normal(1, 0.04)),
                                 _core=core, _launch=season_start(season), _pop=float(rng.pareto(1.6) + 0.2)))
                key += 1
    prod = pd.DataFrame(rows)
    unknown = dict(ProductKey=-1, SKU="UNKNOWN", ProductName="Unknown product", Department="Unknown", Category="Unknown",
                   Brand="Unknown", Season="n/a", _price=20.0, _cost_ratio=0.53, _core=True, _launch=START, _pop=0.0)
    return pd.concat([pd.DataFrame([unknown]), prod], ignore_index=True)


# --------------------------------------------------------------------------------------------
# Dates
# --------------------------------------------------------------------------------------------
def build_dates() -> pd.DataFrame:
    d = pd.date_range(START, DATE_END, freq="D")
    month_end = d + pd.offsets.MonthEnd(0)
    return pd.DataFrame({
        "DateKey": d.strftime("%Y%m%d").astype(int),
        "Date": d.date,
        "Year": d.year,
        "MonthNumber": d.month,
        "MonthName": d.strftime("%b"),
        "MonthYearSort": d.year * 100 + d.month,
        "MonthYear": d.strftime("%b %Y"),
        "WeekStartDate": (d - pd.to_timedelta(d.weekday, unit="D")).date,
        "IsCompleteMonth": month_end.date <= AS_OF,
    })


SEASONALITY = np.array([0.93, 0.88, 0.97, 1.00, 1.02, 0.98, 0.99, 0.96, 0.95, 1.00, 1.12, 1.20])
SEASONALITY = SEASONALITY / SEASONALITY.mean()
WEEKDAY = np.array([0.88, 0.86, 0.90, 0.97, 1.10, 1.38, 0.98])          # Mon..Sun


def planned_month_sales(year: int, month: int) -> float:
    t = (year - CURRENT_YEAR) + (month - 6.5) / 12
    return BASE_MONTHLY_SALES * SEASONALITY[month - 1] * (1 + GROWTH) ** t


def channel_shares(year: int, month: int) -> np.ndarray:
    t = (year - 2023) + (month - 1) / 12                                    # 0 .. ~3.9
    online, cnc = 0.22 + 0.012 * t, 0.08 + 0.006 * t
    return np.array([1 - online - cnc, online, cnc])


def promo_profile(month: int, days: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Per-day probability a line is discounted, and the discount range."""
    p = np.full(len(days), 0.22)
    lo, hi = np.full(len(days), 0.10), np.full(len(days), 0.30)
    if month in (1, 7):                                                    # winter and summer sales
        p[:], lo[:], hi[:] = 0.50, 0.20, 0.50
    elif month in (6, 12):
        late = np.array([d.day >= (20 if month == 6 else 26) for d in days])
        p[late], lo[late], hi[late] = 0.45, 0.20, 0.45
    elif month == 11:                                                      # Black Friday week
        bf = np.array([22 <= d.day <= 30 for d in days])
        p[bf], lo[bf], hi[bf] = 0.55, 0.20, 0.40
    return p, lo, hi


# --------------------------------------------------------------------------------------------
# Order lines for one month
# --------------------------------------------------------------------------------------------
EXTRA_LINES = {STORE: 0.30, ONLINE: 0.85, CNC: 0.60}
# how hard each department is promoted, relative to the average (scales the chance a line is discounted)
PROMO_INTENSITY = {"Womenswear": 1.30, "Footwear": 1.55, "Menswear": 1.00, "Accessories": 0.75, "Kidswear": 0.55, "Home": 0.45}
GUEST_SHARE = {STORE: 0.55, ONLINE: 0.12, CNC: 0.05}
RETURN_RATE = {STORE: 0.030, ONLINE: 0.090, CNC: 0.060}
UNKNOWN_SKU_RATE = 0.003


class State:
    def __init__(self, stores: pd.DataFrame, products: pd.DataFrame):
        self.stores = stores
        self.products = products
        self.web_key = int(stores.loc[stores.StoreCode == "WEB", "StoreKey"].iloc[0])
        self.order_seq: dict[str, int] = {}
        joins = np.concatenate([np.zeros(int(N_CUSTOMERS * 0.30)),                     # existing base
                                np.sort(rng.uniform(0, (AS_OF - START).days, N_CUSTOMERS - int(N_CUSTOMERS * 0.30)))])
        self.cust_join = joins                                                           # day offsets, sorted
        self.first_order = np.full(N_CUSTOMERS, np.iinfo(np.int32).max, dtype=np.int64)
        self.cat_weights = {}
        for dept, (_, dshare, cats) in DEPARTMENTS.items():
            for cat in cats:
                self.cat_weights[(dept, cat)] = dshare / len(cats)
        self.cost_year = {2023: 0.97, 2024: 0.98, 2025: 0.99, 2026: 1.00}                 # standard-cost revisions

    def next_ids(self, prefix: str, n: int, width: int) -> np.ndarray:
        start = self.order_seq.get(prefix, 0)
        self.order_seq[prefix] = start + n
        nums = np.arange(start + 1, start + n + 1)
        return np.char.add(f"{prefix}-", np.char.zfill(nums.astype(str), width))


def estimate_abv(state: State, channel: int, p_disc: float, lo: float, hi: float) -> float:
    prod = state.products[state.products.ProductKey > 0]
    w = prod.apply(lambda r: state.cat_weights[(r.Department, r.Category)], axis=1).to_numpy()
    w = w / w.sum()
    n = 40_000
    lines = 1 + rng.poisson(EXTRA_LINES[channel], n)
    idx = rng.choice(len(prod), lines.sum(), p=w)
    qty = 1 + (rng.random(lines.sum()) < 0.12)
    gross = prod._price.to_numpy()[idx] * qty
    disc = gross * np.where(rng.random(lines.sum()) < p_disc, rng.uniform(lo, hi, lines.sum()), 0)
    return float((gross - disc).sum() / n)


def store_weights_for(state: State, days: list[date]) -> tuple[np.ndarray, np.ndarray]:
    """Per day x physical store: share of store-channel orders, and the StoreKey valid that day."""
    s = state.stores
    codes = [r[0] for r in STORE_LIST]
    base = np.array([r[5] * r[6] for r in STORE_LIST])
    opened = np.array([np.datetime64(r[4]) for r in STORE_LIST])
    dd = np.array(days, dtype="datetime64[D]")
    w = np.tile(base, (len(days), 1)).astype(float)
    w[dd[:, None] < opened[None, :]] = 0
    refit_col = codes.index(REFIT[0])
    w[(dd >= np.datetime64(REFIT[1])) & (dd <= np.datetime64(REFIT[2])), refit_col] = 0
    keys = np.zeros((len(days), len(codes)), dtype=np.int64)
    for j, code in enumerate(codes):
        rows = s[s.StoreCode == code]
        for _, r in rows.iterrows():
            valid = (dd >= np.datetime64(r.EffectiveFrom)) & (dd <= np.datetime64(r.EffectiveTo))
            keys[valid, j] = r.StoreKey
        keys[keys[:, j] == 0, j] = rows.StoreKey.iloc[0]
    totals = w.sum(axis=1, keepdims=True)
    return w / np.where(totals == 0, 1, totals), keys


def month_lines(state: State, year: int, month: int) -> pd.DataFrame:
    last = min(calendar.monthrange(year, month)[1], (AS_OF - date(year, month, 1)).days + 1)
    days = [date(year, month, d) for d in range(1, last + 1)]
    if not days:
        return pd.DataFrame()
    full_days = calendar.monthrange(year, month)[1]
    p_disc, lo, hi = promo_profile(month, np.array(days))
    month_sales = planned_month_sales(year, month)
    shares = channel_shares(year, month)
    store_w, store_keys = store_weights_for(state, days)

    prod = state.products[state.products.ProductKey > 0].reset_index(drop=True)
    month_start = np.datetime64(date(year, month, 1))
    launch = np.array(prod._launch.tolist(), dtype="datetime64[D]")
    active = prod._core.to_numpy() | ((launch <= month_start) & (launch + np.timedelta64(365, "D") > month_start))
    cat_w = prod.apply(lambda r: state.cat_weights[(r.Department, r.Category)], axis=1).to_numpy()
    pick_w = np.where(active, prod._pop.to_numpy(), 0.0)
    # normalise popularity inside each category so department shares stay as planned
    cat_key = (prod.Department + "|" + prod.Category).to_numpy()
    for k in np.unique(cat_key):
        m = cat_key == k
        tot = pick_w[m].sum()
        pick_w[m] = (pick_w[m] / tot) * cat_w[m][0] if tot > 0 else 0
    pick_w = pick_w / pick_w.sum()

    frames = []
    day_weights = WEEKDAY[[d.weekday() for d in days]].copy()
    for ch_i, channel in enumerate((STORE, ONLINE, CNC)):
        dw = day_weights.copy()
        if month == 11:
            dw[[i for i, d in enumerate(days) if 24 <= d.day <= 28]] *= 1.8
        if month == 12 and channel == STORE:
            dw[[i for i, d in enumerate(days) if d.day == 25]] = 0
            dw[[i for i, d in enumerate(days) if d.day == 26]] *= 1.9
        abv = estimate_abv(state, channel, float(p_disc.mean()), float(lo.mean()), float(hi.mean()))
        # gross up for returns, which come off net sales later
        total_orders = (month_sales * shares[ch_i] / abv / (1 - RETURN_RATE[channel] * 0.95)
                        * (len(days) / full_days if last < full_days else 1.0))
        per_day = rng.poisson(total_orders * dw / dw.sum())
        n_orders = int(per_day.sum())
        if n_orders == 0:
            continue
        day_idx = np.repeat(np.arange(len(days)), per_day)

        if channel == STORE:
            u = rng.random(n_orders)
            cum = np.cumsum(store_w[day_idx], axis=1)
            col = (u[:, None] > cum).sum(axis=1).clip(0, store_w.shape[1] - 1)
            store_key = store_keys[day_idx, col]
            codes = np.array([r[0] for r in STORE_LIST])[col]
            ids = np.empty(n_orders, dtype=object)
            for code in np.unique(codes):
                m = codes == code
                ids[m] = state.next_ids(code, int(m.sum()), 8)
        else:
            store_key = np.full(n_orders, state.web_key)
            ids = state.next_ids("WEB", n_orders, 8)

        # customers: guests, else a customer who had joined by that day (older customers buy more)
        day_off = np.array([(d - START).days for d in days])[day_idx]
        avail = np.searchsorted(state.cust_join, day_off, side="right")
        cust_idx = np.floor(avail * rng.random(n_orders) ** 1.6).astype(np.int64).clip(0, N_CUSTOMERS - 1)
        guest = rng.random(n_orders) < GUEST_SHARE[channel]
        cust_key = np.where(guest, -1, cust_idx + 1)
        np.minimum.at(state.first_order, cust_idx[~guest], day_off[~guest])

        n_lines = 1 + rng.poisson(EXTRA_LINES[channel], n_orders)
        o = np.repeat(np.arange(n_orders), n_lines)
        L = len(o)
        p_idx = rng.choice(len(prod), L, p=pick_w)
        product_key = prod.ProductKey.to_numpy()[p_idx]
        unit_price = prod._price.to_numpy()[p_idx]
        unit_cost = np.round(unit_price * prod._cost_ratio.to_numpy()[p_idx] * state.cost_year[year], 2)
        if channel != STORE:
            unk = rng.random(L) < UNKNOWN_SKU_RATE
            product_key = np.where(unk, -1, product_key)
        qty = 1 + (rng.random(L) < 0.12).astype(np.int64)
        line_day = day_idx[o]
        intensity = prod.Department.map(PROMO_INTENSITY).to_numpy()[p_idx]
        disc_on = rng.random(L) < np.minimum(p_disc[line_day] * intensity, 0.9)
        pct = rng.uniform(lo[line_day], hi[line_day])
        gross = np.round(unit_price * qty, 2)
        discount = np.round(np.where(disc_on, gross * pct, 0.0), 2)

        lines = pd.DataFrame({
            "OrderID": ids[o], "DateKey": np.array([int(d.strftime("%Y%m%d")) for d in days])[line_day],
            "StoreKey": store_key[o], "ProductKey": product_key, "CustomerKey": cust_key[o], "ChannelKey": channel,
            "Quantity": qty, "UnitPrice": unit_price, "DiscountAmount": discount, "_unit_cost": unit_cost,
            "_day": day_off[o],
        })
        # grain is OrderID + SKU: merge the rare repeat of a SKU inside one basket
        lines = (lines.groupby(["OrderID", "ProductKey"], sort=False, as_index=False)
                 .agg({"DateKey": "first", "StoreKey": "first", "CustomerKey": "first", "ChannelKey": "first",
                       "Quantity": "sum", "UnitPrice": "first", "DiscountAmount": "sum", "_unit_cost": "first", "_day": "first"}))

        # returns: their own return-only transactions, 1-28 days later, negative quantities
        ret = lines[rng.random(len(lines)) < RETURN_RATE[channel]].copy()
        ret["_day"] = ret["_day"] + rng.integers(1, 29, len(ret))
        ret = ret[ret["_day"] <= (AS_OF - START).days]
        if len(ret):
            ret_dates = pd.to_datetime(START) + pd.to_timedelta(ret["_day"], unit="D")
            ret["DateKey"] = ret_dates.dt.strftime("%Y%m%d").astype(int).to_numpy()
            frac = 1.0 / ret["Quantity"]
            ret["Quantity"] = -1
            ret["DiscountAmount"] = -np.round(ret["DiscountAmount"] * frac, 2)
            if channel == STORE:
                codes_ret = state.stores.set_index("StoreKey").loc[ret["StoreKey"], "StoreCode"].to_numpy()
                ret_ids = np.empty(len(ret), dtype=object)
                for code in np.unique(codes_ret):
                    m = codes_ret == code
                    ret_ids[m] = state.next_ids(code, int(m.sum()), 8)
            else:
                ret_ids = state.next_ids("WEB-R", len(ret), 7)
            ret["OrderID"] = ret_ids
            lines = pd.concat([lines, ret], ignore_index=True)

        lines["GrossSalesAmount"] = np.round(lines["Quantity"] * lines["UnitPrice"], 2)
        lines["NetSalesAmount"] = np.round(lines["GrossSalesAmount"] - lines["DiscountAmount"], 2)
        lines["CostAmount"] = np.round(lines["Quantity"] * lines["_unit_cost"], 2)
        frames.append(lines)

    out = pd.concat(frames, ignore_index=True)
    # a return is a new transaction: give it the SCD2 store row valid on the day it happens
    s = state.stores
    for code in s.StoreCode[s.StoreCode.duplicated()].unique():
        for _, r in s[s.StoreCode == code].iterrows():
            keys = s.StoreKey[s.StoreCode == code].to_numpy()
            lo_k, hi_k = int(r.EffectiveFrom.strftime("%Y%m%d")), int(min(r.EffectiveTo, AS_OF).strftime("%Y%m%d"))
            m = out.StoreKey.isin(keys) & out.DateKey.between(lo_k, hi_k)
            out.loc[m, "StoreKey"] = r.StoreKey
    return out[["OrderID", "DateKey", "StoreKey", "ProductKey", "CustomerKey", "ChannelKey", "Quantity",
                "UnitPrice", "DiscountAmount", "GrossSalesAmount", "NetSalesAmount", "CostAmount"]]


# --------------------------------------------------------------------------------------------
# Targets: store x month, current store row, summing to the estate target
# --------------------------------------------------------------------------------------------
def build_targets(stores: pd.DataFrame) -> pd.DataFrame:
    rows = []
    current = stores[stores.IsCurrent].set_index("StoreCode")
    for y in range(START.year, DATE_END.year + 1):
        estate = ESTATE_TARGET / (1 + GROWTH) ** (CURRENT_YEAR - y)
        for m in range(1, 13):
            month_start = date(y, m, 1)
            shares = channel_shares(y, m)
            plan = {}
            for code, _, _, _, opened, share, _ in STORE_LIST:
                if opened <= month_start + timedelta(27):
                    plan[code] = share
            total = sum(plan.values())
            for code, share in plan.items():
                rows.append((int(month_start.strftime("%Y%m%d")), int(current.loc[code, "StoreKey"]),
                             round(estate * shares[0] * share / total, 2)))
            rows.append((int(month_start.strftime("%Y%m%d")), int(current.loc["WEB", "StoreKey"]),
                         round(estate * (shares[1] + shares[2]), 2)))
    t = pd.DataFrame(rows, columns=["DateKey", "StoreKey", "SalesTargetAmount"])
    # put the rounding pennies on the WEB line so each month sums exactly
    for dk, grp in t.groupby("DateKey"):
        y = dk // 10000
        want = round(ESTATE_TARGET / (1 + GROWTH) ** (CURRENT_YEAR - y), 2)
        web = grp.index[grp.StoreKey == int(current.loc["WEB", "StoreKey"])][0]
        t.loc[web, "SalesTargetAmount"] = round(t.loc[web, "SalesTargetAmount"] + want - grp.SalesTargetAmount.sum(), 2)
    return t


# --------------------------------------------------------------------------------------------
def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    stores = build_stores()
    products = build_products()
    state = State(stores, products)

    months = [(y, m) for y in range(START.year, AS_OF.year + 1) for m in range(1, 13) if date(y, m, 1) <= AS_OF]
    summary = []
    fact_path = OUT / "fact_sales.csv.gz"
    with gzip.open(fact_path, "wt", encoding="utf-8", newline="", compresslevel=5) as fh:
        for i, (y, m) in enumerate(months):
            lines = month_lines(state, y, m)
            lines.to_csv(fh, index=False, header=(i == 0), float_format="%.2f", lineterminator="\n")
            pos = lines[lines.Quantity > 0]
            baskets = lines.groupby("OrderID").NetSalesAmount.sum()
            summary.append(dict(month=f"{y}-{m:02d}", rows=len(lines), sales=lines.NetSalesAmount.sum(),
                                gross=lines.GrossSalesAmount.sum(), discount=lines.DiscountAmount.sum(),
                                cost=lines.CostAmount.sum(), orders=int((baskets > 0).sum()),
                                returns=int((lines.Quantity < 0).sum()), sale_lines=len(pos)))
            print(f"  {y}-{m:02d}: {len(lines):>9,} rows  net £{lines.NetSalesAmount.sum():>12,.0f}", flush=True)

    first = state.first_order
    has = first != np.iinfo(np.int32).max
    first_dates = np.where(has, (np.datetime64(START) + first.astype("timedelta64[D]")).astype("datetime64[D]").astype(str), "")
    ctype = np.where(rng.random(N_CUSTOMERS) < 0.45, "Loyalty Member", "Registered")
    customers = pd.DataFrame({
        "CustomerKey": np.arange(1, N_CUSTOMERS + 1),
        "CustomerID": [f"C{v:010x}" for v in rng.integers(0, 16 ** 10, N_CUSTOMERS)],
        "CustomerType": ctype,
        "FirstOrderDate": first_dates,
    })
    customers = pd.concat([pd.DataFrame([{"CustomerKey": -1, "CustomerID": "GUEST", "CustomerType": "Guest",
                                          "FirstOrderDate": ""}]), customers], ignore_index=True)

    targets = build_targets(stores)
    dates = build_dates()
    products_out = products[["ProductKey", "SKU", "ProductName", "Department", "Category", "Brand", "Season"]]

    def write(df: pd.DataFrame, name: str) -> None:
        df.to_csv(OUT / name, index=False, float_format="%.2f", lineterminator="\n")

    bools = {"IsLFL": None, "IsCurrent": None, "IsCompleteMonth": None}
    for df in (stores, dates):
        for col in bools:
            if col in df:
                df[col] = np.where(df[col], "true", "false")
    write(dates, "dim_date.csv")
    write(stores, "dim_store.csv")
    write(products_out, "dim_product.csv")
    write(customers, "dim_customer.csv")
    write(CHANNELS, "dim_channel.csv")
    write(targets, "fact_sales_target.csv")
    s = pd.DataFrame(summary)
    s.to_csv(OUT / "_generation_summary.csv", index=False, float_format="%.2f", lineterminator="\n")

    print(f"\nwrote {OUT}")
    print(f"  fact rows {s.rows.sum():,}  customers {N_CUSTOMERS:,}  products {len(products) - 1:,}  stores {len(stores)}")
    s["year"] = s.month.str[:4]
    y = s.groupby("year")[["sales", "gross", "discount", "cost", "orders"]].sum()
    y["GM%"] = (y.sales - y.cost) / y.sales * 100
    y["Disc%"] = y.discount / y.gross * 100
    y["ABV"] = y.sales / y.orders
    print(y.round(2).to_string())


if __name__ == "__main__":
    sys.exit(main())
