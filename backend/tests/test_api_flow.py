"""End-to-end API flow on the bundled sample datasets."""
import io

import pandas as pd

from .conftest import SAMPLES, register, upload


def test_auth_required_and_login(client):
    assert client.get("/api/datasets").status_code == 401
    h, user = register(client, "Login Co")
    r = client.post("/api/auth/login", json={"email": user["email"], "password": "Passw0rd!"})
    assert r.status_code == 200
    assert client.post("/api/auth/login", json={"email": user["email"], "password": "wrong-pass"}).status_code == 401
    me = client.get("/api/auth/me", headers=h).json()
    assert me["role"] == "Owner" and me["organization"]["fiscal_year_start_month"] == 4
    # revoke sessions
    assert client.post("/api/auth/logout-all", headers=h).status_code == 200
    assert client.get("/api/auth/me", headers=h).status_code == 401


def test_full_upload_version_dashboard_export_flow(client, owner):
    h, _ = owner
    up = upload(client, h, SAMPLES / "Sales.xlsx")
    sheet = up["sheets"][0]
    types = {c["name"]: c["semantic_type"] for c in sheet["columns"]}
    assert types["Order Date"] == "date" and types["Revenue"] == "currency" and types["Region"] == "categorical"
    assert sheet["suggested_primary_key"] == ["Order ID"]
    assert len(sheet["preview"]) == 50 and sheet["matches"] == []

    r = client.post(f"/api/uploads/{up['id']}/commit", headers=h, json={"mode": "create", "name": "Sales", "sheet": sheet["name"]})
    assert r.status_code == 200, r.text
    ds = r.json()["dataset"]
    assert ds["current_version"] == 1 and ds["row_count"] == sheet["rows"]
    base_rows = ds["row_count"]

    # second file is recognised as an update of the same dataset
    up2 = upload(client, h, SAMPLES / "Sales_update_Apr2025.xlsx")
    match = up2["sheets"][0]["matches"][0]
    assert match["dataset_id"] == ds["id"] and match["suggested_mode"] == "merge"
    r = client.post(f"/api/uploads/{up2['id']}/commit", headers=h, json={"mode": "merge", "dataset_id": ds["id"]})
    assert r.status_code == 200, r.text
    s = r.json()["version"]["change_summary"]
    assert s["updated"] == 25 and s["duplicates_in_file"] == 5 and s["added"] > 0
    assert s["missing_from_file"] == base_rows - 60 - 25  # retained, not deleted
    assert s["previous_version"] == 1 and s["current_version"] == 2
    assert r.json()["dataset"]["row_count"] == base_rows + s["added"]

    versions = client.get(f"/api/datasets/{ds['id']}/versions", headers=h).json()
    assert [v["version"] for v in versions] == [2, 1]
    cmp = client.get(f"/api/datasets/{ds['id']}/compare?base=1&target=2", headers=h).json()
    assert cmp["added"] == s["added"] and cmp["updated"] == 25 and cmp["removed"] == 0

    # query: revenue by fiscal year, KPI with comparison
    q = client.post(f"/api/datasets/{ds['id']}/query", headers=h, json={
        "dimensions": [{"column": "Order Date", "grain": "fiscal_year"}], "measures": [{"column": "Revenue", "agg": "sum"}]}).json()
    assert [r["Order Date (fiscal year)"] for r in q["rows"]] == ["FY2023-24", "FY2024-25", "FY2025-26"]
    total_v2 = sum(r["Sum of Revenue"] for r in q["rows"])

    # restore v1 creates v3 (history preserved)
    r = client.post(f"/api/datasets/{ds['id']}/versions/1/restore", headers=h)
    assert r.status_code == 200 and r.json()["version"] == 3 and r.json()["row_count"] == base_rows
    q1 = client.post(f"/api/datasets/{ds['id']}/query", headers=h, json={"measures": [{"column": "Revenue"}]}).json()
    assert q1["rows"][0]["Sum of Revenue"] < total_v2

    # calculated field
    r = client.post(f"/api/datasets/{ds['id']}/calculated-fields", headers=h, json={"name": "Gross Profit", "expression": "SUM([Revenue]) - SUM([Cost])"})
    assert r.status_code == 201, r.text
    assert client.post(f"/api/datasets/{ds['id']}/calculated-fields", headers=h, json={"name": "Bad", "expression": "DROP([Revenue])"}).status_code == 400

    # widget data with runtime filters
    wd = client.post("/api/widget-data", headers=h, json={
        "widget_type": "kpi", "config": {"dataset_id": ds["id"], "measures": [{"column": "Gross Profit", "agg": "calc"}], "compare": "previous_year"},
        "runtime": {"date_range": {"start": "2024-04-01", "end": "2025-03-31"}, "filters": [{"column": "Region", "op": "eq", "value": "West"}]}}).json()
    assert wd["rows"][0]["Gross Profit"] > 0 and wd["previous"][0]["Gross Profit"] > 0
    err = client.post("/api/widget-data", headers=h, json={"widget_type": "bar", "config": {"dataset_id": ds["id"]}})
    assert err.status_code == 400 and "dimension" in err.json()["detail"]

    # dashboards: generate, edit, save, reload
    d = client.post("/api/dashboards/generate", headers=h, json={"dataset_id": ds["id"]}).json()
    assert d["widget_count"] >= 6
    for w in d["widgets"]:
        assert client.post("/api/widget-data", headers=h, json={"widget_type": w["widget_type"], "config": w["config"]}).status_code == 200, w
    body = {**d, "name": "Sales cockpit", "pages": ["Overview", "Detail"]}
    body["widgets"] = d["widgets"] + [{"widget_type": "text", "title": "Note", "page_index": 1, "config": {"content": "Hello"}, "layout": {"x": 0, "y": 0, "w": 4, "h": 2}}]
    r = client.put(f"/api/dashboards/{d['id']}", headers=h, json=body)
    assert r.status_code == 200, r.text
    again = client.get(f"/api/dashboards/{d['id']}", headers=h).json()
    assert again["name"] == "Sales cockpit" and len(again["widgets"]) == len(d["widgets"]) + 1 and again["pages"] == ["Overview", "Detail"]
    dup = client.post(f"/api/dashboards/{d['id']}/duplicate", headers=h).json()
    assert dup["name"].endswith("(copy)") and dup["widget_count"] == again["widget_count"]

    # exports
    rt = {"runtime": {"date_range": {"start": "2024-04-01", "end": "2025-03-31"}}}
    x = client.post(f"/api/dashboards/{d['id']}/export/xlsx", headers=h, json=rt)
    assert x.status_code == 200
    sheets = pd.read_excel(io.BytesIO(x.content), sheet_name=None)
    assert "Summary" in sheets and len(sheets) > 3
    p = client.post(f"/api/dashboards/{d['id']}/export/pdf", headers=h, json=rt)
    assert p.status_code == 200 and p.content[:4] == b"%PDF"
    c = client.get(f"/api/datasets/{ds['id']}/export?format=csv&version=2", headers=h)
    assert c.status_code == 200 and c.text.count("\n") == base_rows + s["added"] + 1

    ov = client.get("/api/overview", headers=h).json()
    assert ov["datasets"] == 1 and ov["dashboards"] == 2 and ov["recent_updates"][0]["version"] == 3
    assert any(a["action"] == "dataset.merge" for a in client.get("/api/org/audit", headers=h).json())


def test_csv_append_with_new_column_and_mapping(client, owner):
    h, _ = owner
    up = upload(client, h, SAMPLES / "Customers.csv")
    ds = client.post(f"/api/uploads/{up['id']}/commit", headers=h, json={"mode": "create", "name": "Customers"}).json()["dataset"]
    assert next(c for c in ds["columns"] if c["name"] == "Credit Limit")["semantic_type"] == "currency"
    csv = "cust id,Customer Name,Segment,Loyalty Tier\nC-9001,New Co,SME,Gold\nC-1000,Dup,SME,Silver\n"
    up2 = upload(client, h, SAMPLES / "x.csv", name="customers_new.csv", content=csv.encode())
    mapping = {"cust id": "Customer ID", "Customer Name": "Customer Name", "Segment": "Segment", "Loyalty Tier": "Loyalty Tier"}
    r = client.post(f"/api/uploads/{up2['id']}/commit", headers=h, json={"mode": "append", "dataset_id": ds["id"], "mapping": mapping, "primary_key": ["Customer ID"]})
    assert r.status_code == 200, r.text
    s = r.json()["version"]["change_summary"]
    assert s["added"] == 1 and s["duplicates_skipped"] == 1 and s["new_columns"] == ["Loyalty Tier"]


def test_rbac_and_tenant_isolation(client, owner):
    h, _ = owner
    up = upload(client, h, SAMPLES / "Products.xlsx")
    ds = client.post(f"/api/uploads/{up['id']}/commit", headers=h, json={"mode": "create"}).json()["dataset"]
    roles = {r["name"]: r["id"] for r in client.get("/api/org/roles", headers=h).json()}
    r = client.post("/api/org/users", headers=h, json={"email": "viewer@example.com", "full_name": "V", "role_id": roles["Viewer"], "password": "Passw0rd!"})
    assert r.status_code == 201
    vh = {"Authorization": "Bearer " + client.post("/api/auth/login", json={"email": "viewer@example.com", "password": "Passw0rd!"}).json()["access_token"]}
    assert client.get("/api/datasets", headers=vh).status_code == 200
    assert client.post("/api/uploads", headers=vh, files={"file": ("a.csv", b"a\n1\n")}).status_code == 403
    assert client.post("/api/dashboards", headers=vh, json={"name": "x"}).status_code == 403

    other, _ = register(client, "Other Org")
    assert client.get(f"/api/datasets/{ds['id']}", headers=other).status_code == 404
    assert client.post(f"/api/datasets/{ds['id']}/query", headers=other, json={"measures": [{"agg": "count"}]}).status_code == 404
    assert client.post("/api/widget-data", headers=other, json={"widget_type": "kpi", "config": {"dataset_id": ds["id"], "measures": [{"agg": "count"}]}}).status_code == 400
    assert client.post("/api/dashboards", headers=other, json={"name": "x", "widgets": [{"widget_type": "kpi", "dataset_id": ds["id"]}]}).status_code == 400


def test_bad_uploads(client, owner):
    h, _ = owner
    r = client.post("/api/uploads", headers=h, files={"file": ("bad.xlsx", b"not really excel")})
    assert r.status_code == 422
    r = client.post("/api/uploads", headers=h, files={"file": ("empty.csv", b"")})
    assert r.status_code == 400
