"""Generate a large synthetic payments CSV for scale testing (default 10,000,000 rows).
Usage: python samples/generate_large.py out.csv [rows]"""
import sys

import polars as pl

out = sys.argv[1]
n = int(sys.argv[2]) if len(sys.argv) > 2 else 10_000_000
loans = 1_000_000
df = (pl.LazyFrame({"i": pl.int_range(0, n, eager=True)})
      .with_columns(
          (pl.col("i") % loans).cast(pl.String).str.zfill(10).alias("Loan_Account_No"),
          (pl.date(2023, 1, 1) + pl.duration(days=pl.col("i") % 700)).alias("Payment_Date"),
          ((pl.col("i") * 7919 % 50_000) / 3 + 100).round(2).alias("Amount_Paid"),
          pl.col("i").mod(5).replace_strict({0: "NACH", 1: "UPI", 2: "NEFT", 3: "Cash", 4: "Cheque"}, return_dtype=pl.String).alias("Payment_Mode"),
          ("UTR" + (pl.col("i") + 10**11).cast(pl.String)).alias("UTR_No"))
      .drop("i"))
df.sink_csv(out)
print("wrote", n, "rows to", out)
