# Synthetic data: build and test only

**Every row in this folder is invented.** It does not describe any real retailer, store, product or
customer. It exists so the model, measures and report can be built and checked before the real Gold
tables are connected.

Regenerate it (seeded, so the output is identical every time), check it, and point the model at it:

```powershell
python -I etl\generate_synthetic_data.py
python -I etl\check_synthetic_data.py
python -I etl\point_model_at_synthetic.py            # split the fact by year, read from GitHub; --local or --placeholder
```

Close Power BI Desktop before running `point_model_at_synthetic.py`, then open the project and refresh.

## What it contains

| File | Rows | Notes |
|---|---|---|
| `fact_sales_2023.csv.gz` to `fact_sales_2026.csv.gz` | 8,325,706 | Order lines, 1 Jan 2023 to 10 Dec 2026, one file per year. Returns are negative lines on their own return-only transactions |
| `fact_sales_target.csv` | 1,173 | Store × month. Each 2026 month sums to £5,000,000; earlier years are deflated by 3.8% a year |
| `dim_date.csv` | 1,461 | 1 Jan 2023 to 31 Dec 2026, contiguous |
| `dim_store.csv` | 26 | 24 stores, the WEB online store, and a second SCD2 row for Leeds Briggate (North West to Midlands, 1 Jan 2025) |
| `dim_product.csv` | 676 | 675 SKUs over 6 departments and 23 categories, plus the -1 Unknown product |
| `dim_customer.csv` | 180,001 | Pseudonymous IDs, plus the -1 Guest customer |
| `dim_channel.csv` | 3 | Store, Online, Click & Collect |

It follows the confirmed assumptions in `ANSWERS.md`: prices exclude VAT, discounts are £ per line,
Online and Click & Collect sit on the WEB store, and cost is the standard cost for the order's year.

## Shape, so the report has something to say

- Net sales run £4.0M to £5.9M a month, with November and December peaks.
- Gross margin is about 43% in full-price months, about 34% in the January and July sales, and Footwear runs lowest.
- Average basket is about £41 to £44, falling to about £36 in sale months.
- Online and Click & Collect grow faster than stores. In 2026 the new Coventry store, Manchester Arndale,
  Croydon Whitgift, Leeds Briggate and Birmingham Bullring trail their targets the most (86% to 92%, January to November).

The generator writes the whole fact table to `fact_sales.csv.gz` (117 MB). That file is over GitHub's 100 MB
limit, so it is not committed; `point_model_at_synthetic.py` splits it into the yearly files that are.
