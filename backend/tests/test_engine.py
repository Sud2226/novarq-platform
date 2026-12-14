"""Engine semantics: if/else, parallel, loop, retry + error handling, approval pause/resume, policies."""
from tests.conftest import register


def n(id, type, **config):
    return {"id": id, "type": type, "position": {"x": 0, "y": 0}, "data": {"label": id, "config": config}}


def e(s, t, h=None):
    d = {"id": f"{s}-{t}-{h}", "source": s, "target": t}
    if h:
        d["sourceHandle"] = h
    return d


def run(client, h, graph, inputs=None, **wf):
    w = client.post("/api/v1/workflows", headers=h, json={"name": "Test", "graph": graph, **wf}).json()
    ex = client.post(f"/api/v1/workflows/{w['id']}/run", headers=h, json={"inputs": inputs or {}}).json()
    return client.get(f"/api/v1/executions/{ex['id']}", headers=h).json()


def test_if_else(client, admin):
    g = {"nodes": [n("start", "trigger.start"), n("c", "logic.condition", left="{{inputs.amount}}", operator=">", right="10000"),
                   n("big", "logic.set", values={"path": "big"}), n("small", "logic.set", values={"path": "small"}),
                   n("end", "end.complete", outputs={"big": "{{nodes.big.path}}", "small": "{{nodes.small.path}}"})],
         "edges": [e("start", "c"), e("c", "big", "true"), e("c", "small", "false"), e("big", "end"), e("small", "end")]}
    d = run(client, admin, g, {"amount": "25,000"})
    assert d["status"] == "succeeded"
    assert d["node_status"]["big"] == "succeeded" and d["node_status"]["small"] == "skipped"
    d = run(client, admin, g, {"amount": "500"})
    assert d["node_status"]["big"] == "skipped" and d["outputs"]["small"] == "small"


def test_parallel_join(client, admin):
    g = {"nodes": [n("start", "trigger.start"), n("p", "logic.parallel"), n("a", "logic.delay", seconds=1),
                   n("b", "logic.delay", seconds=1), n("j", "logic.join"), n("end", "end.complete")],
         "edges": [e("start", "p"), e("p", "a"), e("p", "b"), e("a", "j"), e("b", "j"), e("j", "end")]}
    d = run(client, admin, g)
    assert d["status"] == "succeeded"
    assert d["duration_ms"] < 1900, "branches should run concurrently"
    assert any("parallel" in l["message"] for l in d["logs"])


def test_loop(client, admin):
    g = {"nodes": [n("start", "trigger.start"), n("loop", "logic.loop", items="{{inputs.items}}"),
                   n("body", "logic.set", values={"double": "{{item}}-{{index}}"}),
                   n("end", "end.complete", outputs={"n": "{{nodes.loop.iterations}}"})],
         "edges": [e("start", "loop"), e("loop", "body", "body"), e("loop", "end", "done")]}
    d = run(client, admin, g, {"items": ["a", "b", "c"]})
    assert d["status"] == "succeeded", d["error"]
    assert d["outputs"]["n"] == 3
    assert [r["body"]["double"] for r in d["node_outputs"]["loop"]["results"]] == ["a-0", "b-1", "c-2"]


def test_retry_then_error_branch(client, admin):
    g = {"nodes": [n("start", "trigger.start"),
                   n("bad", "document.extract_text", document_id="missing", retries=2, retry_delay_seconds=0),
                   n("handler", "logic.set", values={"handled": True}), n("end", "end.complete")],
         "edges": [e("start", "bad"), e("bad", "handler", "error"), e("handler", "end")]}
    d = run(client, admin, g)
    assert d["status"] == "succeeded"
    assert d["node_status"]["bad"] == "failed" and d["node_status"]["handler"] == "succeeded"
    attempts = [l for l in d["logs"] if l["node_key"] == "bad" and l["status"] == "failed"]
    assert len(attempts) == 3


def test_failure_without_handler_fails_execution(client, admin):
    g = {"nodes": [n("start", "trigger.start"), n("bad", "document.extract_text", document_id="missing", retries=0),
                   n("end", "end.complete")], "edges": [e("start", "bad"), e("bad", "end")]}
    d = run(client, admin, g)
    assert d["status"] == "failed" and "not found" in d["error"]
    assert d["node_status"]["end"] == "skipped"


def test_approval_pause_and_resume(client, admin):
    g = {"nodes": [n("start", "trigger.start"), n("ap", "approval.request", title="OK?", approver_role="approver"),
                   n("yes", "end.complete", status_message="approved"), n("no", "end.complete", status_message="rejected")],
         "edges": [e("start", "ap"), e("ap", "yes", "approved"), e("ap", "no", "rejected")]}
    d = run(client, admin, g)
    assert d["status"] == "waiting_approval"
    appr = client.get("/api/v1/approvals", headers=admin).json()
    a = next(x for x in appr if x["execution_id"] == d["id"])
    r = client.post(f"/api/v1/approvals/{a['id']}/decide", headers=admin, json={"decision": "reject", "comment": "no"})
    assert r.status_code == 200
    d2 = client.get(f"/api/v1/executions/{d['id']}", headers=admin).json()
    assert d2["status"] == "succeeded" and d2["outputs"]["message"] == "rejected"
    assert client.post(f"/api/v1/approvals/{a['id']}/decide", headers=admin, json={"decision": "approve"}).status_code == 409


def test_policy_blocks_unapproved_posting(client, admin):
    g = {"nodes": [n("start", "trigger.start"),
                   n("post", "db.update", action="post_vendor_invoice",
                     params={"fields": {"invoice_number": "X1", "total_amount": "100"}}),
                   n("end", "end.complete")], "edges": [e("start", "post"), e("post", "end")]}
    d = run(client, admin, g)
    assert d["status"] == "failed" and "requires a human approval" in d["error"]


def test_employee_permission_allowlist(client, admin):
    emp = client.post("/api/v1/employees", headers=admin, json={
        "name": "Restricted", "permissions": {"allowed_actions": ["document.*"]}}).json()
    client.post(f"/api/v1/employees/{emp['id']}/activate", headers=admin)
    g = {"nodes": [n("start", "trigger.start"), n("send", "email.send", outbound_id="x"), n("end", "end.complete")],
         "edges": [e("start", "send"), e("send", "end")]}
    d = run(client, admin, g, digital_employee_id=emp["id"])
    assert d["status"] == "failed" and "not permitted" in d["error"]


def test_template_injection_is_not_evaluated(client, admin):
    g = {"nodes": [n("start", "trigger.start"), n("s", "logic.set", values={"v": "{{inputs.x}}"}),
                   n("end", "end.complete", outputs={"v": "{{nodes.s.v}}"})],
         "edges": [e("start", "s"), e("s", "end")]}
    d = run(client, admin, g, {"x": "{{__import__('os').system('id')}}"})
    assert d["status"] == "succeeded"
    assert d["outputs"]["v"] == "{{__import__('os').system('id')}}"
