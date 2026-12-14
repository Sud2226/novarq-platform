from tests.conftest import register, add_user, SAMPLES, import_eml
from app.services.gstin import validate_gstin, make_gstin


def upload(client, h, name, ctype="application/pdf", data=None):
    if data is None:
        data = open(SAMPLES / name, "rb").read()
    return client.post("/api/v1/documents", headers=h, files={"file": (name, data, ctype)})


def test_gstin_checksum():
    g = make_gstin("27AABCK1234M1Z")
    assert validate_gstin(g)[0]
    bad = g[:-1] + ("A" if g[-1] != "A" else "B")
    assert validate_gstin(bad) == (False, "GSTIN checksum invalid")
    assert validate_gstin("XX")[0] is False


def test_upload_ocr_and_manual_correction(client, admin):
    r = upload(client, admin, "invoice_kaveri_KPS-2026-1187.pdf")
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["doc_type"] == "invoice" and d["status"] == "processed"
    f = {x["key"]: x for x in d["fields"]}
    assert f["invoice_number"]["value"] == "KPS/2026/1187" and f["invoice_number"]["bbox"]
    assert d["ocr"]["tables"][0]["rows"][1][1].startswith("Corrugated")
    assert f["vendor_name"]["low_confidence"] is True  # heuristic field is flagged for review
    # break the total -> validation flags it; fix -> validation passes
    r = client.patch(f"/api/v1/documents/{d['id']}/fields/{f['total_amount']['id']}", headers=admin, json={"value": "99999"})
    ff = {x["key"]: x for x in r.json()["fields"]}
    assert ff["total_amount"]["is_valid"] is False and ff["total_amount"]["corrected"]
    r = client.patch(f"/api/v1/documents/{d['id']}/fields/{f['total_amount']['id']}", headers=admin, json={"value": "38255.60"})
    assert {x["key"]: x for x in r.json()["fields"]}["total_amount"]["is_valid"] is True
    r = client.post(f"/api/v1/documents/{d['id']}/review", headers=admin)
    assert r.json()["status"] == "reviewed"
    events = [e["event"] for e in r.json()["history"]]
    assert events.count("field_corrected") == 2 and "reviewed" in events
    assert client.get(f"/api/v1/documents/{d['id']}/pages/1", headers=admin).headers["content-type"] == "image/png"
    # duplicate upload detected
    d2 = upload(client, admin, "invoice_kaveri_KPS-2026-1187.pdf").json()
    assert d2["duplicate_of_id"] == d["id"]
    full = client.get(f"/api/v1/documents/{d2['id']}", headers=admin).json()
    assert any(x["type"] == "identical_file" for x in full["duplicates"])
    cmp = client.get(f"/api/v1/documents/{d['id']}/compare/{d2['id']}", headers=admin).json()
    assert cmp["fields"] and all(x["match"] for x in cmp["fields"] if x["key"] != "total_amount")


def test_upload_validation(client, admin):
    assert upload(client, admin, "fake.pdf", data=b"MZ\x90\x00 not a pdf").status_code == 415
    assert upload(client, admin, "script.exe", "application/octet-stream", data=b"MZ").status_code == 415
    r = upload(client, admin, "stock_levels.csv", "text/csv")
    assert r.status_code == 201 and r.json()["ocr"]["tables"][0]["rows"][0] == ["sku", "item", "qty", "reorder_level"]


def test_files_encrypted_at_rest(client, admin):
    import os
    from pathlib import Path
    d = upload(client, admin, "invoice_kaveri_KPS-2026-1187.pdf").json()
    from app.core.db import SessionLocal
    from app.models import Document
    db = SessionLocal()
    key = db.get(Document, d["id"]).storage_key
    db.close()
    raw = (Path(os.environ["STORAGE_PATH"]) / key).read_bytes()
    assert raw.startswith(b"NVQENC1:") and b"%PDF" not in raw


def test_credentials_never_returned(client, admin):
    r = client.post("/api/v1/credentials", headers=admin, json={"name": "Portal", "username": "bot", "secret": "S3cr3t!"})
    assert r.status_code == 201 and "S3cr3t" not in r.text
    assert "S3cr3t" not in client.get("/api/v1/credentials", headers=admin).text


def test_copilot(client):
    h, _ = register(client)
    import_eml(client, h, "email_support.eml")
    r = client.post("/api/v1/copilot/messages", headers=h, json={"message": "Read today's customer emails and identify pending requests"}).json()
    assert r["tool"] == "pending_emails" and r["result"]["pending"][0]["urgent"] is True
    r = client.post("/api/v1/copilot/messages", headers=h, json={"message": "Create a bot that processes all incoming purchase invoices"}).json()
    assert r["tool"] == "create_workflow" and r["proposal"]["args"]["plan"]["template_key"] == "invoice_automation"
    plan = r["proposal"]["args"]["plan"]
    assert plan["approval_gates"] and plan["missing_configuration"]
    c = client.post("/api/v1/copilot/confirm", headers=h, json=r["proposal"]).json()
    wf = client.get(f"/api/v1/workflows/{c['result']['workflow_id']}", headers=h).json()
    assert wf["status"] == "draft" and len(wf["graph"]["nodes"]) > 10
    upload(client, h, "invoice_kaveri_KPS-2026-1187.pdf")
    upload(client, h, "invoice_kaveri_KPS-2026-1187.pdf")
    r = client.post("/api/v1/copilot/messages", headers=h, json={"message": "Find duplicate invoices"}).json()
    assert r["result"]["duplicate_invoice_numbers"][0]["invoice_number"] == "KPS/2026/1187"
    r = client.post("/api/v1/copilot/messages", headers=h, json={"message": "Generate the monthly sales report"}).json()
    assert "proposal" in r and "result" not in r  # write action waits for confirmation
    c = client.post("/api/v1/copilot/confirm", headers=h, json=r["proposal"]).json()
    assert c["result"]["filename"].endswith(".xlsx")
    viewer, _ = add_user(client, h, "viewer")
    assert client.post("/api/v1/copilot/messages", headers=viewer, json={"message": "hi"}).status_code == 403
    logs = client.get("/api/v1/audit-logs?action=copilot", headers=h).json()
    assert logs["total"] >= 3
