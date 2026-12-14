"""Browser automation with Playwright (Chromium, headless).

Playwright's sync API is bound to the thread that started it, while workflow nodes run in separate threads, so each
execution gets one dedicated browser thread that receives commands through a queue.

Guardrails: only allow-listed domains, credentials come from the encrypted vault, nothing attempts to solve or bypass
CAPTCHA/MFA (if detected, the node fails and asks for human-assisted verification), and consequential submits follow
the `browser.submit` approval policy.
"""
import queue
import threading
import uuid
from concurrent.futures import Future
from datetime import datetime, timezone
from urllib.parse import urlparse

from app.core.crypto import decrypt_str

_SESSIONS: dict[str, "BrowserSession"] = {}
_LOCK = threading.Lock()

CAPTCHA_MARKERS = ["g-recaptcha", "h-captcha", "cf-turnstile", "captcha", "one-time password", "verification code",
                   "two-factor", "2-step verification", "authenticator app"]


class BrowserSession:
    def __init__(self):
        self.q: queue.Queue = queue.Queue()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.page = None
        self.thread.start()
        self.call(lambda s: None)  # wait for startup / surface launch errors

    def _loop(self):
        from playwright.sync_api import sync_playwright
        pw = browser = None
        try:
            pw = sync_playwright().start()
            browser = pw.chromium.launch(headless=True, args=["--no-sandbox"])
            context = browser.new_context(accept_downloads=True, viewport={"width": 1366, "height": 900})
            self.page = context.new_page()
            self.page.set_default_timeout(20000)
            startup_error = None
        except Exception as e:  # noqa
            startup_error = e
        while True:
            fn, fut = self.q.get()
            if fn is None:
                break
            if startup_error:
                fut.set_exception(RuntimeError(f"Browser could not start: {startup_error}. "
                                               "Run the worker from the Playwright image (docker compose) or run "
                                               "`playwright install chromium`."))
                continue
            try:
                fut.set_result(fn(self))
            except Exception as e:  # noqa
                fut.set_exception(e)
        try:
            if browser:
                browser.close()
            if pw:
                pw.stop()
        finally:
            fut.set_result(None)

    def call(self, fn, timeout=120):
        fut: Future = Future()
        self.q.put((fn, fut))
        return fut.result(timeout=timeout)

    def close(self):
        fut: Future = Future()
        self.q.put((None, fut))


def _session(ctx, create=False) -> BrowserSession:
    with _LOCK:
        s = _SESSIONS.get(ctx.execution.id)
        if s is None and create:
            s = _SESSIONS[ctx.execution.id] = BrowserSession()
    if s is None:
        s = _session(ctx, create=True)
    return s


def _guard(page):
    html = page.content().lower()
    hit = next((m for m in CAPTCHA_MARKERS if m in html), None)
    if hit:
        raise RuntimeError(f"Human verification detected on page ('{hit}'). NOVARQ does not bypass CAPTCHA/MFA; "
                           "complete the verification manually or use an API integration.")


def _register():
    from app.engine.handlers import handler, _domain_allowed, _owned
    from app.engine.executor import PolicyViolation
    from app.models import Credential, Document
    from app.services import storage
    from app.services.documents import store_document

    def check_url(ctx, url):
        if urlparse(url).scheme not in ("http", "https"):
            raise ValueError("Only http(s) URLs are allowed")
        if not _domain_allowed(ctx, url):
            raise PolicyViolation(f"Domain of {url} is not allow-listed for browser automation")

    @handler("browser.open")
    def b_open(ctx, cfg):
        ctx.employee_allows("browser.open")
        _session(ctx, create=True)
        return {"session": "open"}

    @handler("browser.navigate")
    def b_nav(ctx, cfg):
        url = cfg.get("url") or ""
        check_url(ctx, url)

        def go(s):
            resp = s.page.goto(url, wait_until="domcontentloaded")
            return {"url": s.page.url, "title": s.page.title(), "status": resp.status if resp else None}
        out = _session(ctx).call(go)
        check_url(ctx, out["url"])  # redirects must stay allow-listed
        return out

    @handler("browser.login")
    def b_login(ctx, cfg):
        cred = _owned(ctx, Credential, cfg.get("credential_id"))
        secret = decrypt_str(cred.encrypted_secret)
        cred.last_used_at = datetime.now(timezone.utc)

        def login(s):
            _guard(s.page)
            s.page.fill(cfg.get("username_selector") or "input[name=username]", cred.username or "")
            s.page.fill(cfg.get("password_selector") or "input[type=password]", secret)
            s.page.click(cfg.get("submit_selector") or "button[type=submit]")
            s.page.wait_for_load_state("domcontentloaded")
            _guard(s.page)
            return {"url": s.page.url, "title": s.page.title()}
        return _session(ctx).call(login)

    @handler("browser.fill")
    def b_fill(ctx, cfg):
        fields = cfg.get("fields") or {}
        if isinstance(fields, str):
            import json
            fields = json.loads(fields)

        def fill(s):
            for sel, val in fields.items():
                s.page.fill(sel, "" if val is None else str(val))
            return {"filled": list(fields.keys())}
        return _session(ctx).call(fill)

    @handler("browser.click")
    def b_click(ctx, cfg):
        if cfg.get("is_submit") in (True, "true"):
            ctx.check_policy("browser.submit")

        def click(s):
            _guard(s.page)
            s.page.click(cfg.get("selector"))
            s.page.wait_for_load_state("domcontentloaded")
            return {"url": s.page.url, "title": s.page.title()}
        return _session(ctx).call(click)

    @handler("browser.select")
    def b_select(ctx, cfg):
        return _session(ctx).call(lambda s: {"selected": s.page.select_option(cfg.get("selector"), cfg.get("value"))})

    @handler("browser.upload")
    def b_upload(ctx, cfg):
        doc = _owned(ctx, Document, cfg.get("document_id"))
        data = storage.get(doc.storage_key)

        def up(s):
            s.page.set_input_files(cfg.get("selector"), files=[{"name": doc.filename, "mimeType": doc.content_type,
                                                                 "buffer": data}])
            return {"uploaded": doc.filename}
        return _session(ctx).call(up)

    @handler("browser.download")
    def b_download(ctx, cfg):
        def dl(s):
            with s.page.expect_download() as info:
                s.page.click(cfg.get("selector"))
            d = info.value
            path = d.path()
            return d.suggested_filename, open(path, "rb").read()
        fn, data = _session(ctx).call(dl)
        from app.services.filecheck import ALLOWED, ext_of
        ext = ext_of(fn)
        ctype = ALLOWED.get(ext, ("application/octet-stream",))[0]
        doc = store_document(ctx.db, ctx.org_id, fn, data, ctype, source="workflow")
        return {"document_id": doc.id, "filename": fn, "size_bytes": len(data)}

    @handler("browser.extract")
    def b_extract(ctx, cfg):
        sels = cfg.get("selectors") or {}
        if isinstance(sels, str) and sels:
            import json
            sels = json.loads(sels)
        tsel = cfg.get("table_selector")

        def ex(s):
            out = {"values": {k: (s.page.locator(v).first.inner_text() if s.page.locator(v).count() else None)
                              for k, v in (sels or {}).items()}}
            if tsel:
                rows = s.page.eval_on_selector(tsel, "t => Array.from(t.rows).map(r => Array.from(r.cells).map(c => c.innerText.trim()))")
                out["rows"] = [dict(zip(rows[0], r)) for r in rows[1:]] if rows else []
            return out
        return _session(ctx).call(ex)

    @handler("browser.screenshot")
    def b_shot(ctx, cfg):
        png = _session(ctx).call(lambda s: s.page.screenshot(full_page=True))
        doc = store_document(ctx.db, ctx.org_id, f"screenshot_{uuid.uuid4().hex[:6]}.png", png, "image/png",
                             source="workflow")
        return {"document_id": doc.id}

    @handler("browser.close")
    def b_close(ctx, cfg):
        with _LOCK:
            s = _SESSIONS.pop(ctx.execution.id, None)
        if s:
            s.close()
        return {"closed": True}


def close_for_execution(execution_id: str):
    with _LOCK:
        s = _SESSIONS.pop(execution_id, None)
    if s:
        s.close()


_register()
