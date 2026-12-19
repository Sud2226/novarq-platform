"""Scenario A end to end through the HTTP API: upload five workbooks with different structures,
consolidate into one master, download the Excel output and check it."""
import io
import zipfile

import openpyxl

FILES = ["Customer_Master", "Loan_Details", "Payment_Data", "Branch_Master", "Transaction_Report"]


def _upload(client, samples):
    files = [("files", (f"{f}.xlsx", (samples / f"{f}.xlsx").read_bytes())) for f in FILES]
    r = client.post("/api/datasets/upload", files=files)
    assert r.status_code == 200, r.text
    return r.json()["datasets"]


def _sheets(client):
    return {(s["dataset_name"], s["name"]): s for s in client.get("/api/sheets").json()}


def master_spec(sh):
    return {
        "base": "loan",
        "sources": [
            {"alias": "loan", "sheet_id": sh[("Loan_Details.xlsx", "Loans")]["id"]},
            {"alias": "cust", "sheet_id": sh[("Customer_Master.xlsx", "Customers")]["id"], "columns": ["Customer_ID", "Customer_Name", "PAN", "Mobile_No", "Branch_Code", "KYC_Status"]},
            {"alias": "prod", "sheet_id": sh[("Loan_Details.xlsx", "Product_Codes")]["id"]},
            {"alias": "br", "sheet_id": sh[("Branch_Master.xlsx", "Branches")]["id"], "columns": ["Branch_Code", "Branch_Name", "IFSC", "State"]},
            {"alias": "pay", "sheet_id": sh[("Payment_Data.xlsx", "Payments")]["id"], "dedupe": {"keys": [], "action": "keep_first"},
             "aggregate": {"group_by": ["Loan_Account_No"], "measures": [{"column": "Amount_Paid", "fn": "sum", "alias": "Total_Paid"}]}},
            {"alias": "txn", "sheet_id": sh[("Transaction_Report.xlsx", "Transactions")]["id"], "filters": [{"column": "Txn_Status", "op": "eq", "value": "Success"}],
             "aggregate": {"group_by": ["Loan_Account_No"], "measures": [{"column": "Txn_Amount", "fn": "sum", "alias": "Txn_Total"}]}},
        ],
        "steps": [
            {"type": "join", "source": "cust", "left_on": ["Cust ID"], "right_on": ["Customer_ID"], "how": "left", "cardinality": "m:1", "match_mode": "normalized"},
            {"type": "join", "source": "prod", "left_on": ["Product_Code"], "right_on": ["Product_Code"], "cardinality": "m:1"},
            {"type": "join", "source": "br", "left_on": ["Branch_Code"], "right_on": ["Branch_Code"], "cardinality": "m:1"},
            {"type": "join", "source": "pay", "left_on": ["Loan_Account_No"], "right_on": ["Loan_Account_No"], "cardinality": "1:1"},
            {"type": "join", "source": "txn", "left_on": ["Loan_Account_No"], "right_on": ["Loan_Account_No"], "cardinality": "1:1"},
        ],
        "output": {
            "columns": [{"source": c} for c in ["Loan_Account_No", "Customer_ID", "Customer_Name", "PAN", "Product_Name", "Loan_Amount",
                                                "Disbursement_Date", "Branch_Name", "IFSC", "Total_Paid", "Txn_Total"]] + [{"source": "State", "name": "Branch_State"}],
            "format": "xlsx", "file_name_pattern": "NOVARQ_Loan_Master_YYYYMMDD_HHMM",
        },
    }


def test_scenario_a(client, samples):
    ds = _upload(client, samples)
    assert len(ds) == 5
    assert all(client.get(f"/api/datasets/{d['id']}").json()["status"] == "ready" for d in ds)
    sh = _sheets(client)
    loans = sh[("Loan_Details.xlsx", "Loans")]
    page = client.get(f"/api/sheets/{loans['id']}/rows", params={"limit": 10, "sort": "Loan_Amount", "desc": True}).json()
    assert page["total"] == loans["row_count"] and len(page["rows"]) == 10
    assert page["rows"][0]["Loan_Amount"] >= page["rows"][-1]["Loan_Amount"]
    assert client.get(f"/api/sheets/{loans['id']}/rows", params={"search": "0000000001"}).json()["total"] >= 1

    spec = master_spec(sh)
    pv = client.post("/api/consolidation/preview", json={"spec": spec, "rows": 20}).json()
    assert [c["name"] for c in pv["columns"]][-1] == "Branch_State" and len(pv["rows"]) == 20

    # save as template, run from template
    t = client.post("/api/templates", json={"name": "Loan Master", "config": spec}).json()
    job_id = client.post("/api/consolidation/run", json={"template_id": t["id"]}).json()["job_id"]
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "succeeded", job
    stats = job["result"]["stats"]
    assert job["result"]["rows"] == loans["row_count"]  # left joins on unique right keys never multiply rows
    cust_join = stats["steps"][0]
    assert cust_join["left_unmatched_rows"] > 0 and cust_join["left_matched_rows"] > 0  # normalized match worked, orphans found
    assert any(k.startswith("Duplicates_pay") for k in stats["exception_rows"])
    outs = client.get("/api/outputs", params={"job_id": job_id}).json()
    assert len(outs) == 1 and outs[0]["file_name"].startswith("NOVARQ_Loan_Master_2")
    blob = client.get(f"/api/outputs/{outs[0]['id']}/download").content
    wb = openpyxl.load_workbook(io.BytesIO(blob), read_only=True)
    assert wb.sheetnames[:2] == ["Summary", "Master"]
    rows = list(wb["Master"].iter_rows(values_only=True))
    assert rows[0][-1] == "Branch_State" and len(rows) - 1 == loans["row_count"]
    assert rows[1][0].startswith("0000")  # leading zeros preserved into Excel


def test_cardinality_error_and_bad_column(client, samples):
    sh = _sheets(client)
    spec = master_spec(sh)
    spec["sources"][4].pop("aggregate")  # payments are 1:m now
    spec["steps"][3]["on_violation"] = "error"
    spec["output"]["columns"] = None
    r = client.post("/api/consolidation/run", json={"spec": spec})
    job = client.get(f"/api/jobs/{r.json()['job_id']}").json()
    assert job["status"] == "failed" and "declared 1:1" in job["error"]
    spec["steps"][0]["left_on"] = ["Nope"]
    r = client.post("/api/consolidation/preview", json={"spec": spec})
    assert r.status_code == 400 and "Nope" in r.json()["detail"]


def test_append_and_csv_output(client, samples):
    import polars as pl
    sh = _sheets(client)
    pay = sh[("Payment_Data.xlsx", "Payments")]["id"]
    spec = {"base": "a", "sources": [{"alias": "a", "sheet_id": pay, "row_range": {"start": 2, "end": 101}},
                                      {"alias": "b", "sheet_id": pay, "row_range": {"start": 102, "end": 151}}],
            "steps": [{"type": "append", "source": "b"}], "output": {"format": "csv"}}
    job_id = client.post("/api/consolidation/run", json={"spec": spec}).json()["job_id"]
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "succeeded" and job["result"]["rows"] == 150
    o = client.get("/api/outputs", params={"job_id": job_id}).json()[0]
    df = pl.read_csv(io.BytesIO(client.get(f"/api/outputs/{o['id']}/download").content), infer_schema=False)
    assert df.height == 150 and set(df["Source_Name"].unique()) == {"a", "b"}


def test_zip_upload_and_version_tracking(client, samples):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.write(samples / "Branch_Master.xlsx", "inbox/Branch_Master.xlsx")
        z.writestr("inbox/notes.pdf", b"%PDF")  # unsupported -> skipped
        z.writestr("inbox/extra.csv", "a,b\n1,2\n")
    r = client.post("/api/datasets/upload", files=[("files", ("bundle.zip", buf.getvalue()))]).json()
    names = {d["name"]: d for d in r["datasets"]}
    assert set(names) == {"bundle.zip", "Branch_Master.xlsx", "extra.csv"}
    assert names["Branch_Master.xlsx"]["version"] == 2  # second Branch_Master upload
    r = client.post("/api/datasets/upload", files=[("files", ("x.exe", b"MZ"))]).json()
    assert r["errors"] and not r["datasets"]


def test_job_recovery_no_duplicate_outputs(client, samples):
    """Scenario J (core mechanism): a job fails after committing the master; retry resumes from the
    checkpoint and produces exactly one output."""
    sh = _sheets(client)
    spec = master_spec(sh)
    from app.core import jobs
    from app.core.db import SessionLocal
    with SessionLocal() as db:
        j = jobs.Job(kind="consolidate", tenant_id="default", params={"spec": spec, "name": "recovery", "_fail_after_master": True}, status="queued")
        db.add(j); db.commit(); jid = j.id
    jobs.run_inline(jid)
    job = client.get(f"/api/jobs/{jid}").json()
    assert job["status"] == "failed" and "master_committed" in job["checkpoint_stages"]
    with SessionLocal() as db:  # clear the injected fault, as an operator fixing the cause would
        j = db.get(jobs.Job, jid); p = dict(j.params); p.pop("_fail_after_master"); j.params = p; db.commit()
    assert client.post(f"/api/jobs/{jid}/retry").status_code == 200
    job = client.get(f"/api/jobs/{jid}").json()
    assert job["status"] == "succeeded" and job["attempts"] == 2
    assert any("Resuming" in l["msg"] for l in job["logs"])
    assert len(client.get("/api/outputs", params={"job_id": jid}).json()) == 1
    client.post(f"/api/jobs/{jid}/retry")  # not allowed on succeeded job
    assert len(client.get("/api/outputs", params={"job_id": jid}).json()) == 1


def test_templates_crud_and_dashboard(client, samples):
    t = client.get("/api/templates").json()[0]
    d = client.post(f"/api/templates/{t['id']}/duplicate").json()
    cfg = d["config"]; cfg["output"]["format"] = "parquet"
    u = client.put(f"/api/templates/{d['id']}", json={"name": d["name"], "config": cfg, "change_note": "parquet"}).json()
    assert u["version"] == 2 and u["output_format"] == "parquet"
    exp = client.get(f"/api/templates/{d['id']}/export").content
    imp = client.post("/api/templates/import", files=[("file", ("t.json", exp))]).json()
    assert imp["config"]["output"]["format"] == "parquet"
    assert client.delete(f"/api/templates/{imp['id']}").status_code == 200
    dash = client.get("/api/dashboard").json()
    assert dash["total_files"] >= 5 and dash["consolidation_runs"] >= 1 and dash["unmatched_records"] > 0
    assert any(a["action"] == "consolidation.completed" for a in client.get("/api/audit").json())
