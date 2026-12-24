from urllib.parse import parse_qs, urlparse

from sqlalchemy import select

from app.db import session_scope
from app.models import InstagramAccount, Reel
from app.services import instagram as ig

from .helpers import FakeGraph, make_account, make_rendered_reel


def test_smoke_endpoints(client):
    assert client.get("/api/health").json()["ok"]
    prov = client.get("/api/system/providers").json()
    assert prov["llm"]["engine"] == "offline" and prov["images"]["engine"] == "procedural"
    assert any("TTS" in w for w in prov["warnings"])
    d = client.get("/api/dashboard").json()
    assert d["kpis"]["verified_facts"] >= 16
    assert d["performance"]["has_data"] in (False, True)
    series = client.get("/api/series").json()
    assert [s["code"] for s in series][:5] == ["S01", "S02", "S03", "S04", "S05"]
    facts = client.get("/api/facts", params={"status": "verified", "category": "technology"}).json()
    assert all(f["sources"] for f in facts)
    tl = client.get("/api/timeline").json()
    assert len(tl["years"]) == 18


def test_auth_token_enforced(client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "studio_api_token", "s3cret")
    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/dashboard", headers={"Authorization": "Bearer s3cret"}).status_code == 200
    assert client.get("/api/health").status_code == 200


def test_fact_edit_requires_reverification(client):
    f = client.post("/api/facts", json={"year": 2006, "category": "technology", "title": "Test fact", "claim": "X happened in 2006.",
                                        "sources": [{"url": "https://example.com/x"}]}).json()
    assert f["status"] == "candidate"
    v = client.post(f"/api/facts/{f['id']}/verify", json={"editor": "QA"}).json()
    assert v["status"] == "verified"
    e = client.patch(f"/api/facts/{f['id']}", json={"claim": "X happened in 2007."}).json()
    assert e["status"] == "candidate"


def test_approve_then_caption_edit_revokes(client):
    rid = make_rendered_reel()
    assert client.post(f"/api/reels/{rid}/approve", json={"editor": "Sudarshan"}).json()["status"] == "approved"
    r = client.patch(f"/api/reels/{rid}", json={"caption": "New caption"}).json()
    assert r["status"] == "pending_approval"
    assert r["approvals"][-1]["decision"] == "revoked"


def test_publish_now_requires_explicit_confirm(client):
    rid = make_rendered_reel()
    acct = make_account()
    client.post(f"/api/reels/{rid}/approve", json={})
    assert client.post(f"/api/reels/{rid}/publish-now", json={"account_id": acct}).status_code == 400


def test_auto_approve_needs_typed_confirmation(client):
    assert client.put("/api/system/policy", json={"mode": "auto_approve"}).status_code == 400
    ok = client.put("/api/system/policy", json={"mode": "auto_approve", "confirm_text": "I approve automatic publishing"}).json()
    assert ok["mode"] == "auto_approve" and ok["policy_confirmed_at"]
    back = client.put("/api/system/policy", json={"mode": "approve_each"}).json()
    assert back["mode"] == "approve_each" and back["policy_confirmed_at"] is None


def test_oauth_connect_and_callback_store_encrypted_token(client, monkeypatch):
    g = FakeGraph()
    monkeypatch.setattr(ig, "http_client", g.client)
    url = client.get("/api/instagram/connect").json()["url"]
    q = parse_qs(urlparse(url).query)
    assert url.startswith("https://www.facebook.com/dialog/oauth?")
    assert q["config_id"] == ["111122223333"] and "scope" not in q and q["response_type"] == ["code"]
    state = q["state"][0]
    r = client.get("/api/instagram/callback", params={"code": "AUTHCODE#_", "state": state}, follow_redirects=False)
    assert r.status_code in (302, 303, 307) and "connected=timemachineindia" in r.headers["location"]
    with session_scope() as s:
        a = s.scalar(select(InstagramAccount).where(InstagramAccount.ig_user_id == "17841400000000001"))
        assert a and "LONG-LIVED-TOKEN" not in a.access_token_enc
        assert a.token_expires_at is None  # this configuration issues tokens that never expire
    replay = client.get("/api/instagram/callback", params={"code": "AUTHCODE", "state": state}, follow_redirects=False)
    assert "error=" in replay.headers["location"]  # state is single-use


def test_script_edit_is_validated(client):
    from app.services.scriptwriter import write_script
    from app.models import Episode, Series

    with session_scope() as s:
        ep = s.scalar(select(Episode).join(Series).where(Series.code == "S02", Episode.number == 1))
        script, facts, _ = write_script(s, ep)
        r = Reel(episode_id=ep.id, status="pending_approval", script=script, fact_ids=[f.id for f in facts])
        s.add(r)
        s.flush()
        rid = r.id
    scenes = [{"narration": sc["narration"], "on_screen_text": sc.get("on_screen_text", ""), "kicker": sc.get("kicker", "")} for sc in script["scenes"]]
    scenes[2]["narration"] = "Priced at just 2,499 rupees."
    resp = client.put(f"/api/reels/{rid}/script", json={"scenes": scenes})
    assert resp.status_code == 422 and "2499" in str(resp.json())


def test_rerun_revokes_approval_and_cancels_schedule(client, monkeypatch):
    from app.routers import reels as reels_router

    monkeypatch.setattr(reels_router, "enqueue", lambda *a, **k: 1)
    rid = make_rendered_reel()
    acct = make_account("17841400000000555")
    client.post(f"/api/reels/{rid}/approve", json={})
    from datetime import datetime, timedelta
    day = (datetime.now() + timedelta(days=5)).strftime("%Y-%m-%d")
    assert client.post(f"/api/reels/{rid}/schedule", json={"account_id": acct, "date": day, "time": "19:30"}).status_code == 200
    with session_scope() as s:  # pretend the reel has a script so it can be re-run from render
        s.get(Reel, rid).script = {"scenes": [{"beat": "hook"}]}
    assert client.post(f"/api/reels/{rid}/run", json={"from_stage": "render"}).status_code == 200
    r = client.get(f"/api/reels/{rid}").json()
    assert r["approvals"][-1]["decision"] == "revoked"
    assert all(p["status"] == "cancelled" for p in r["publish_jobs"])
