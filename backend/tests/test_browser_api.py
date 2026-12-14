"""Browser (Playwright) and REST API automation against a local test web application."""
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from tests.test_engine import n, e, run

PAGE = b"""<html><body>
<form id="login"><input name="username"><input type="password" name="password">
<button type="button" id="go" onclick="document.getElementById('out').innerText='Welcome '+document.querySelector('[name=username]').value">Login</button></form>
<div id="out"></div>
<table id="orders"><tr><th>order</th><th>amount</th></tr><tr><td>SO-1</td><td>1200</td></tr><tr><td>SO-2</td><td>800</td></tr></table>
</body></html>"""


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/api/orders"):
            body, ctype = b'[{"order": "SO-1", "amount": 1200}, {"order": "SO-2", "amount": 800}]', "application/json"
        else:
            body, ctype = PAGE, "text/html"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def site():
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def _playwright_available():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            p.chromium.launch(args=["--no-sandbox"]).close()
        return True
    except Exception:
        return False


def test_rest_api_node_allowlist(client, admin, site):
    g = {"nodes": [n("start", "trigger.start"), n("api", "http.request", method="GET", url=f"{site}/api/orders"),
                   n("agg", "data.aggregate", rows="{{nodes.api.data}}", sum_fields="amount"),
                   n("end", "end.complete", outputs={"total": "{{nodes.agg.totals.sum_amount}}"})],
         "edges": [e("start", "api"), e("api", "agg"), e("agg", "end")]}
    d = run(client, admin, g)
    assert d["status"] == "failed" and "not allow-listed" in d["error"]
    client.post("/api/v1/applications", headers=admin, json={"name": "Local ERP", "kind": "api", "base_url": site})
    d = run(client, admin, g)
    assert d["status"] == "succeeded", d["error"]
    assert d["outputs"]["total"] == 2000.0


@pytest.mark.skipif(not _playwright_available(), reason="Playwright Chromium not installed")
def test_browser_automation(client, admin, site):
    client.post("/api/v1/applications", headers=admin, json={"name": "Local portal", "kind": "web", "base_url": site})
    cred = client.post("/api/v1/credentials", headers=admin, json={"name": "portal", "username": "bot-user", "secret": "pw123"}).json()
    g = {"nodes": [n("start", "trigger.start"), n("open", "browser.open"), n("nav", "browser.navigate", url=site),
                   n("login", "browser.login", credential_id=cred["id"], username_selector="[name=username]",
                     password_selector="[name=password]", submit_selector="#go"),
                   n("ext", "browser.extract", selectors={"welcome": "#out"}, table_selector="#orders"),
                   n("shot", "browser.screenshot"), n("close", "browser.close"),
                   n("end", "end.complete", outputs={"welcome": "{{nodes.ext.values.welcome}}", "rows": "{{nodes.ext.rows}}",
                                                     "screenshot": "{{nodes.shot.document_id}}"})],
         "edges": [e("start", "open"), e("open", "nav"), e("nav", "login"), e("login", "ext"), e("ext", "shot"),
                   e("shot", "close"), e("close", "end")]}
    d = run(client, admin, g)
    assert d["status"] == "succeeded", d["error"]
    assert d["outputs"]["welcome"] == "Welcome bot-user"
    assert d["outputs"]["rows"] == [{"order": "SO-1", "amount": "1200"}, {"order": "SO-2", "amount": "800"}]
    assert client.get(f"/api/v1/documents/{d['outputs']['screenshot']}/file", headers=admin).content.startswith(b"\x89PNG")
    # navigation outside the allow-list is blocked
    g2 = {"nodes": [n("start", "trigger.start"), n("open", "browser.open"), n("nav", "browser.navigate", url="https://example.org"),
                    n("end", "end.complete")], "edges": [e("start", "open"), e("open", "nav"), e("nav", "end")]}
    d = run(client, admin, g2)
    assert d["status"] == "failed" and "not allow-listed" in d["error"]
