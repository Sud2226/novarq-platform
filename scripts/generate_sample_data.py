"""Generate demo datasets for NOVARQ INSIGHT (deterministic)."""
import random
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "sample_data")
OUT.mkdir(parents=True, exist_ok=True)
rng = random.Random(42)

BRANCHES = {"Mumbai": "West", "Pune": "West", "Delhi": "North", "Jaipur": "North", "Bengaluru": "South", "Chennai": "South", "Hyderabad": "South", "Kolkata": "East"}
PRODUCTS = [
    ("P-101", "Smart Meter X1", "Hardware", 4200), ("P-102", "Gateway Pro", "Hardware", 9800), ("P-103", "Sensor Pack", "Hardware", 1500),
    ("P-201", "Analytics Suite", "Software", 18000), ("P-202", "Mobile App Licence", "Software", 2400), ("P-203", "API Add-on", "Software", 6000),
    ("P-301", "Installation", "Services", 3500), ("P-302", "Annual Maintenance", "Services", 7200), ("P-303", "Training", "Services", 5000),
]
CHANNELS = ["Direct", "Partner", "Online"]
CUSTOMERS = [f"C-{1000 + i}" for i in range(120)]
SEGMENTS = ["SME", "Mid-market", "Enterprise", "Government"]


def orders(start: date, end: date, first_id: int):
    rows, oid, d = [], first_id, start
    while d <= end:
        growth = 1 + (d - start).days / 900
        for _ in range(rng.randint(2, int(6 * growth))):
            pid, pname, cat, price = rng.choice(PRODUCTS)
            branch = rng.choice(list(BRANCHES))
            qty = rng.randint(1, 12)
            unit = round(price * rng.uniform(0.9, 1.1), 2)
            disc = rng.choice([0, 0, 0, 0.05, 0.1])
            rev = round(qty * unit * (1 - disc), 2)
            rows.append({
                "Order ID": f"SO-{oid}", "Order Date": d, "Customer ID": rng.choice(CUSTOMERS), "Branch": branch, "Region": BRANCHES[branch],
                "Product ID": pid, "Product": pname, "Category": cat, "Channel": rng.choice(CHANNELS), "Quantity": qty,
                "Unit Price": unit, "Discount": disc, "Revenue": rev, "Cost": round(rev * rng.uniform(0.45, 0.7), 2),
                "Status": rng.choices(["Delivered", "Shipped", "Cancelled"], [85, 10, 5])[0],
            })
            oid += 1
        d += timedelta(days=1)
    return pd.DataFrame(rows)


sales = orders(date(2023, 4, 1), date(2025, 3, 31), 100001)
sales.to_excel(OUT / "Sales.xlsx", index=False, sheet_name="Sales")

# An update file: new orders for April 2025, some corrected rows, and a few duplicates.
new = orders(date(2025, 4, 1), date(2025, 4, 30), int(sales["Order ID"].str[3:].astype(int).max()) + 1)
changed = sales.sample(25, random_state=7).copy()
changed["Status"] = "Delivered"
changed["Revenue"] = (changed["Revenue"] * 1.05).round(2)
dups = new.head(5)
update = pd.concat([sales.tail(60), changed, new, dups], ignore_index=True)  # overlap + changes + new + dup
update.to_excel(OUT / "Sales_update_Apr2025.xlsx", index=False, sheet_name="Sales")

cust = pd.DataFrame({
    "Customer ID": CUSTOMERS,
    "Customer Name": [f"{rng.choice(['Apex', 'Nova', 'Zenith', 'Orbit', 'Vertex', 'Prime'])} {rng.choice(['Industries', 'Traders', 'Labs', 'Retail', 'Infra'])} {i}" for i in range(len(CUSTOMERS))],
    "Segment": [rng.choice(SEGMENTS) for _ in CUSTOMERS],
    "City": [rng.choice(list(BRANCHES)) for _ in CUSTOMERS],
    "Onboarded On": [(date(2021, 1, 1) + timedelta(days=rng.randint(0, 1200))).strftime("%d/%m/%Y") for _ in CUSTOMERS],
    "Credit Limit": [f"₹{rng.randint(5, 80) * 10000:,}" for _ in CUSTOMERS],
})
cust.loc[rng.sample(range(len(cust)), 4), "Segment"] = ""
cust.to_csv(OUT / "Customers.csv", index=False)

prod = pd.DataFrame(PRODUCTS, columns=["Product ID", "Product", "Category", "List Price"])
prod.to_excel(OUT / "Products.xlsx", index=False)
print(f"Wrote sample data to {OUT}: Sales={len(sales)} rows, update={len(update)} rows")
