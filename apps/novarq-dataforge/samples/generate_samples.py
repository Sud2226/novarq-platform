"""Generate realistic (synthetic) BFSI sample workbooks for Scenario A and friends.

Deliberate quirks so the engine has something real to do:
* Customer_Master has a title + blank row above the header (report-style export).
* Loan_Details names the key "Cust ID" and writes it lower-case with stray spaces (needs normalized matching).
* Loan account numbers have leading zeros; some loans reference customers that do not exist.
* Payment_Data is one-to-many against loans and contains exact duplicate rows and orphan payments.
* Transaction_Report is a second sheet layout with its own columns.
Usage: python samples/generate_samples.py [out_dir] [--customers N]
"""
from __future__ import annotations

import argparse
import random
from datetime import date, timedelta
from pathlib import Path

import xlsxwriter

STATES = [("MH", "Maharashtra", "Mumbai"), ("KA", "Karnataka", "Bengaluru"), ("DL", "Delhi", "New Delhi"),
          ("TN", "Tamil Nadu", "Chennai"), ("GJ", "Gujarat", "Ahmedabad"), ("TS", "Telangana", "Hyderabad"),
          ("WB", "West Bengal", "Kolkata"), ("UP", "Uttar Pradesh", "Lucknow")]
FIRST = ["Aarav", "Vivaan", "Aditya", "Diya", "Ananya", "Ishaan", "Kavya", "Rohan", "Priya", "Arjun", "Meera", "Sanjay", "Neha", "Rahul", "Pooja"]
LAST = ["Sharma", "Patel", "Iyer", "Reddy", "Gupta", "Nair", "Das", "Kulkarni", "Singh", "Mehta", "Joshi", "Rao"]
PRODUCTS = [("PL", "Personal Loan"), ("HL", "Home Loan"), ("BL", "Business Loan"), ("AL", "Auto Loan"), ("GL", "Gold Loan")]


def pan(r: random.Random) -> str:
    L = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    return "".join(r.choice(L) for _ in range(3)) + "P" + r.choice(L) + f"{r.randint(0, 9999):04d}" + r.choice(L)


def write_sheet(wb, name, headers, rows, title=None, date_cols=(), money_cols=()):
    ws = wb.add_worksheet(name)
    bold = wb.add_format({"bold": True, "bg_color": "#DCE6F1", "border": 1})
    dfmt = wb.add_format({"num_format": "dd-mm-yyyy"})
    mfmt = wb.add_format({"num_format": "#,##0.00"})
    r0 = 0
    if title:
        ws.write(0, 0, title, wb.add_format({"bold": True, "font_size": 14}))
        r0 = 2
    for c, h in enumerate(headers):
        ws.write(r0, c, h, bold)
        ws.set_column(c, c, max(12, len(h) + 2))
    for i, row in enumerate(rows, start=r0 + 1):
        for c, v in enumerate(row):
            if v is None:
                continue
            if isinstance(v, date):
                ws.write_datetime(i, c, v, dfmt)
            elif headers[c] in money_cols:
                ws.write_number(i, c, v, mfmt)
            else:
                ws.write(i, c, v)
    ws.freeze_panes(r0 + 1, 0)


def main(out: Path, n_cust: int, seed: int = 7) -> None:
    r = random.Random(seed)
    out.mkdir(parents=True, exist_ok=True)

    branches = []
    for i in range(1, 51):
        st = STATES[i % len(STATES)]
        code = f"BR{i:03d}"
        branches.append([code, f"{st[2]} Branch {i}", f"NOVA0{i:06d}", st[2], st[1], ["North", "South", "East", "West"][i % 4]])

    customers = []
    for i in range(1, n_cust + 1):
        st = STATES[i % len(STATES)]
        dob = date(1960, 1, 1) + timedelta(days=r.randint(0, 15000))
        mobile = str(r.choice([6, 7, 8, 9])) + "".join(str(r.randint(0, 9)) for _ in range(9))
        fn, ln = r.choice(FIRST), r.choice(LAST)
        customers.append([f"CUST-{i:08d}", f"{fn} {ln}", pan(r), mobile, f"{fn.lower()}.{ln.lower()}{i}@example.in",
                          r.choice(branches)[0], r.choice(["Verified", "Verified", "Verified", "Pending", "Rejected"]), dob])

    loans, product_rows = [], [[c, n, r.choice([10.5, 8.4, 14.0, 9.2, 11.75])] for c, n in PRODUCTS]
    for j in range(1, int(n_cust * 1.5) + 1):
        cust = r.randint(1, int(n_cust * 1.03))  # ~3% reference customers that don't exist
        pc = r.choice(PRODUCTS)[0]
        amt = round(r.choice([50_000, 100_000, 250_000, 500_000, 2_500_000]) * r.uniform(0.5, 2.0), -3)
        disb = date(2023, 1, 1) + timedelta(days=r.randint(0, 600))
        loans.append([f"{j:010d}", f"  cust-{cust:08d} ", pc, amt, round(r.uniform(8, 18), 2), r.choice([12, 24, 36, 60, 120, 240]), disb])

    payments = []
    for loan in loans:
        for k in range(r.randint(0, 8)):
            payments.append([loan[0], loan[6] + timedelta(days=30 * (k + 1)), round(loan[3] / loan[5] * r.uniform(0.9, 1.2), 2),
                             r.choice(["NACH", "UPI", "NEFT", "Cash", "Cheque"]), f"UTR{r.randint(10**11, 10**12 - 1)}"])
    for _ in range(max(5, len(payments) // 200)):      # exact duplicates
        payments.append(list(r.choice(payments)))
    for k in range(max(5, len(payments) // 300)):      # orphan payments (loan does not exist)
        payments.append([f"{9_000_000_000 + k:010d}", date(2024, 6, 1), 1000.0, "UPI", f"UTR{r.randint(10**11, 10**12 - 1)}"])
    r.shuffle(payments)

    txns = []
    for t in range(1, len(payments) + 1):
        loan = r.choice(loans)
        txns.append([f"TXN{t:09d}", loan[0], loan[6] + timedelta(days=r.randint(0, 500)), r.choice(["EMI", "Fee", "Prepayment", "Penalty"]),
                     round(r.uniform(100, 50_000), 2), r.choice(["Success", "Success", "Success", "Failed", "Reversed"])])

    def wb(name):
        return xlsxwriter.Workbook(out / name, {"default_date_format": "dd-mm-yyyy"})

    w = wb("Customer_Master.xlsx")
    write_sheet(w, "Customers", ["Customer_ID", "Customer_Name", "PAN", "Mobile_No", "Email", "Branch_Code", "KYC_Status", "Date_Of_Birth"],
                customers, title="NOVARQ Finance Ltd - Customer Master (synthetic data)", date_cols=("Date_Of_Birth",))
    w.close()

    w = wb("Loan_Details.xlsx")
    write_sheet(w, "Loans", ["Loan_Account_No", "Cust ID", "Product_Code", "Loan_Amount", "Interest_Rate", "Tenure_Months", "Disbursement_Date"],
                loans, money_cols=("Loan_Amount",))
    write_sheet(w, "Product_Codes", ["Product_Code", "Product_Name", "Base_Rate"], product_rows)
    w.close()

    w = wb("Payment_Data.xlsx")
    write_sheet(w, "Payments", ["Loan_Account_No", "Payment_Date", "Amount_Paid", "Payment_Mode", "UTR_No"], payments, money_cols=("Amount_Paid",))
    w.close()

    w = wb("Branch_Master.xlsx")
    write_sheet(w, "Branches", ["Branch_Code", "Branch_Name", "IFSC", "City", "State", "Region"], branches)
    w.close()

    w = wb("Transaction_Report.xlsx")
    write_sheet(w, "Transactions", ["Txn_ID", "Loan_Account_No", "Txn_Date", "Txn_Type", "Txn_Amount", "Txn_Status"], txns, money_cols=("Txn_Amount",))
    w.close()
    print(f"wrote 5 workbooks to {out}: customers={len(customers)} loans={len(loans)} payments={len(payments)} branches={len(branches)} txns={len(txns)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", default=str(Path(__file__).parent / "bfsi"))
    ap.add_argument("--customers", type=int, default=2000)
    a = ap.parse_args()
    main(Path(a.out), a.customers)
