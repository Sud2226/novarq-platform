from tests.conftest import register

LINEAR = {"nodes": [{"id": "start", "type": "trigger.start", "position": {"x": 0, "y": 0}, "data": {}},
                    {"id": "set", "type": "logic.set", "position": {"x": 0, "y": 100},
                     "data": {"config": {"values": {"greeting": "hello {{inputs.name}}"}}}},
                    {"id": "end", "type": "end.complete", "position": {"x": 0, "y": 200},
                     "data": {"config": {"outputs": {"msg": "{{nodes.set.greeting}}"}}}}],
          "edges": [{"id": "e1", "source": "start", "target": "set"}, {"id": "e2", "source": "set", "target": "end"}]}


def test_employee_crud_and_status(client, admin):
    r = client.post("/api/v1/employees", headers=admin, json={"name": "Invoice Processing Bot", "skills": ["document.ocr"],
                                                              "responsibilities": ["Process invoices"]})
    assert r.status_code == 201
    e = r.json()
    assert e["status"] == "draft"
    for action, st in (("activate", "active"), ("pause", "paused"), ("deactivate", "inactive")):
        assert client.post(f"/api/v1/employees/{e['id']}/{action}", headers=admin).json()["status"] == st
    u = client.patch(f"/api/v1/employees/{e['id']}", headers=admin, json={"role_title": "AP clerk"}).json()
    assert u["role_title"] == "AP clerk"
    assert client.delete(f"/api/v1/employees/{e['id']}", headers=admin).status_code == 200
    assert client.get(f"/api/v1/employees/{e['id']}", headers=admin).status_code == 404


def test_paused_employee_blocks_runs(client, admin):
    e = client.post("/api/v1/employees", headers=admin, json={"name": "Bot"}).json()
    client.post(f"/api/v1/employees/{e['id']}/pause", headers=admin)
    wf = client.post("/api/v1/workflows", headers=admin, json={"name": "WW", "digital_employee_id": e["id"],
                                                               "graph": LINEAR}).json()
    assert client.post(f"/api/v1/workflows/{wf['id']}/run", headers=admin, json={}).status_code == 409


def test_save_versions_and_run(client, admin):
    wf = client.post("/api/v1/workflows", headers=admin, json={"name": "Hello", "input_params": [
        {"name": "name", "default": "world"}]}).json()
    assert wf["version"] == 1
    r = client.put(f"/api/v1/workflows/{wf['id']}/graph", headers=admin, json={"graph": LINEAR})
    assert r.status_code == 200 and r.json()["version"] == 2
    assert len(client.get(f"/api/v1/workflows/{wf['id']}/versions", headers=admin).json()) == 2
    ex = client.post(f"/api/v1/workflows/{wf['id']}/run", headers=admin, json={"inputs": {"name": "NOVARQ"}}).json()
    detail = client.get(f"/api/v1/executions/{ex['id']}", headers=admin).json()
    assert detail["status"] == "succeeded", detail
    assert detail["outputs"]["msg"] == "hello NOVARQ"
    assert detail["node_status"] == {"start": "succeeded", "set": "succeeded", "end": "succeeded"}
    assert any(l["node_key"] == "set" and l["status"] == "succeeded" for l in detail["logs"])


def test_invalid_graphs_rejected(client, admin):
    wf = client.post("/api/v1/workflows", headers=admin, json={"name": "Bad"}).json()
    cyc = {"nodes": LINEAR["nodes"], "edges": LINEAR["edges"] + [{"id": "e3", "source": "end", "target": "set"}]}
    r = client.put(f"/api/v1/workflows/{wf['id']}/graph", headers=admin, json={"graph": cyc})
    assert r.status_code == 422 and "cycle" in str(r.json())
    bad = {"nodes": [{"id": "x", "type": "os.exec", "position": {"x": 0, "y": 0}}], "edges": []}
    assert client.put(f"/api/v1/workflows/{wf['id']}/graph", headers=admin, json={"graph": bad}).status_code == 422


def test_schedule_requires_cron_and_webhook_trigger(client, admin):
    assert client.post("/api/v1/workflows", headers=admin, json={"name": "SS", "trigger_type": "schedule"}).status_code == 422
    wf = client.post("/api/v1/workflows", headers=admin, json={"name": "Hook", "trigger_type": "webhook",
                                                               "graph": LINEAR}).json()
    client.post(f"/api/v1/workflows/{wf['id']}/status/active", headers=admin)
    r = client.post(wf["webhook_path"], json={"inputs": {"name": "webhook"}})
    assert r.status_code == 202
    d = client.get(f"/api/v1/executions/{r.json()['execution_id']}", headers=admin).json()
    assert d["status"] == "succeeded" and d["outputs"]["msg"] == "hello webhook"
    assert client.post("/api/v1/hooks/not-a-token", json={}).status_code == 404
