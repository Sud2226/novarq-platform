"""Social publishing against stand-ins for Google's and Meta's APIs that keep state and check what they are sent."""
from __future__ import annotations

import io
import json
import re
import subprocess
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import cv2
import httpx
import numpy as np
import pytest
from sqlalchemy import func, select

from app import jobs, storage
from app.config import get_settings
from app.db import session_scope
from app.models import InstagramAccount, OAuthState, PublishJob
from app.security import decrypt_token, encrypt_token
from app.services.providers import llm
from app.social import access, engine, ingest, manager, service, stats
from app.social.adapters import base, youtube
from app.social.models import Publication, PublicationStat, PublicationTarget, SocialAccount, SocialAccountStat, SocialNotice, SocialReport
from app.studio import files, render
from app.studio.models import StudioMedia
from app.trends.util import now
from tests.helpers import make_account


class Web:
    """Google and Meta. Remembers uploads so double posting shows up."""

    def __init__(self):
        self.calls, self.videos, self.sessions, self.ig, self.fb = [], {}, {}, {}, {}
        self.fail: dict[str, list] = {}
        self.channels = [("UC1", "Time Machine India"), ("UC2", "Technology")]
        self.next_channel, self.ig_posts, self.fb_posts, self.downloads = 0, [], [], []
        self.pages = [("901", "Time Machine Page", ["CREATE_CONTENT", "MANAGE"]), ("902", "Business Page", ["CREATE_CONTENT"]), ("903", "Read only Page", ["ANALYZE"])]
        self.scope = " ".join(youtube.YouTube.scopes)
        self.quota = 0

    def client(self):
        return httpx.Client(transport=httpx.MockTransport(self))

    def __call__(self, r: httpx.Request) -> httpx.Response:
        host, path, q = r.url.host, r.url.path, dict(r.url.params)
        form = {k: v[0] for k, v in parse_qs(r.content.decode("utf-8", "ignore")).items()} if "urlencoded" in r.headers.get("content-type", "") else {}
        self.calls.append((r.method, f"{host}{path}", {**q, **form}))
        for part, answers in self.fail.items():
            if part in f"{r.method} {host}{path}" and answers:
                x = answers.pop(0)
                if isinstance(x, Exception):
                    raise x
                if x is not None:
                    return x
        if host == "oauth2.googleapis.com":
            return self.google_token(path, form)
        if "youtube" in host or host == "www.googleapis.com":
            return self.youtube(r, path, q)
        return self.meta(r, host, path, {**q, **form})

    # --- Google
    def google_token(self, path, f):
        if path == "/revoke":
            return httpx.Response(200, json={})
        if f["grant_type"] == "refresh_token":
            return httpx.Response(200, json={"access_token": "fresh-" + f["refresh_token"], "expires_in": 3600})
        assert f["code_verifier"] and f["client_secret"] == "GOCSPX-secret-secret"
        c = self.channels[self.next_channel]
        self.next_channel += 1
        return httpx.Response(200, json={"access_token": f"at-{c[0]}", "refresh_token": f"rt-{c[0]}", "expires_in": 3600, "scope": self.scope})

    def youtube(self, r, path, q):
        tok = r.headers.get("authorization", "")
        if path.endswith("/reports"):
            names = q["metrics"].split(",")
            if any("Thumbnail" in n for n in names):
                return httpx.Response(400, json={"error": {"message": "Unknown identifier", "errors": [{"reason": "badRequest"}]}})
            return httpx.Response(200, json={"columnHeaders": [{"name": n} for n in names], "rows": [[7 for _ in names]]})
        if path.endswith("/channels"):
            cid = q.get("id") or tok.split("-")[-1]
            name = dict(self.channels)[cid]
            return httpx.Response(200, json={"items": [{"id": cid, "snippet": {"title": name, "customUrl": "@" + name.replace(" ", "").lower(), "thumbnails": {"default": {"url": "https://yt/a.jpg"}}}, "statistics": {"subscriberCount": "120", "videoCount": "4", "viewCount": "9000"}}]})
        if path.endswith("/upload/youtube/v3/videos") and r.method == "POST":
            sid = f"s{len(self.sessions) + 1}"
            self.sessions[sid] = {"meta": json.loads(r.content), "size": int(r.headers["x-upload-content-length"]), "got": 0}
            return httpx.Response(200, headers={"location": f"https://www.googleapis.com/upload/session/{sid}"})
        if "/upload/session/" in path:
            s = self.sessions.get(path.rsplit("/", 1)[1])
            if s is None:
                return httpx.Response(404)
            rng = r.headers["content-range"]
            if not rng.startswith("bytes */"):
                a, b = map(int, re.match(r"bytes (\d+)-(\d+)/", rng).groups())
                assert a == s["got"] and len(r.content) == b - a + 1
                s["got"] = b + 1
            if s["got"] == s["size"]:
                if "video" not in s:
                    s["video"] = f"v{len(self.videos) + 1}"
                    self.videos[s["video"]] = s["meta"]
                return httpx.Response(200, json={"id": s["video"], "status": s["meta"]["status"]})
            return httpx.Response(308, headers={"range": f"bytes=0-{s['got'] - 1}"} if s["got"] else {})
        if path.endswith("/thumbnails/set"):
            self.videos[q["videoId"]]["thumbnail"] = len(r.content)
            return httpx.Response(200, json={})
        v = self.videos.get(q.get("id"))
        if v is None:
            return httpx.Response(200, json={"items": []})
        return httpx.Response(200, json={"items": [{"id": q["id"], "status": {"uploadStatus": "processed", "privacyStatus": v["status"]["privacyStatus"]}, "snippet": {"publishedAt": "2026-12-20T00:00:00Z"}, "statistics": {"viewCount": "500", "likeCount": "0"}}]})

    # --- Meta
    def err(self, msg, code, status=400, **k):
        return httpx.Response(status, json={"error": {"message": msg, "code": code, **k}})

    def fetch(self, url):
        """Meta downloads from the public address, so the file must be there."""
        key = url.split("/media/", 1)[1]
        assert url.startswith("https://cdn.example.com/media/") and not key.startswith("private") and storage.exists(key), url
        self.downloads.append(key)

    def meta(self, r, host, path, q):
        parts = path.strip("/").split("/")
        if host == "rupload.facebook.com":
            self.fetch(r.headers["file_url"])
            self.fb[parts[-1]]["file"] = True
            return httpx.Response(200, json={"success": True})
        node, edge = (parts + ["", ""])[1:3]
        if path.endswith("/oauth/access_token"):
            return httpx.Response(200, json={"access_token": "user-token", "expires_in": 5000})
        if node == "debug_token":
            return httpx.Response(200, json={"data": {"scopes": ["pages_show_list", "pages_read_engagement", "pages_manage_posts", "read_insights"], "expires_at": int((now() + timedelta(days=1)).timestamp())}})
        if edge == "accounts":
            return httpx.Response(200, json={"data": [{"id": i, "name": n, "access_token": f"page-{i}", "tasks": t, "followers_count": 50, "category": "Media"} for i, n, t in self.pages]})
        if edge == "content_publishing_limit":
            return httpx.Response(200, json={"data": [{"quota_usage": self.quota, "config": {"quota_total": 100}}]})
        if edge == "media" and r.method == "POST":
            cid = f"c{len(self.ig) + 1}"
            for k in ("video_url", "image_url", "cover_url"):
                if q.get(k):
                    self.fetch(q[k])
            self.ig[cid] = {**q, "owner": node, "looks": 0, "status": "IN_PROGRESS" if q.get("video_url") else "FINISHED"}
            return httpx.Response(200, json={"id": cid})
        if edge == "media":
            return httpx.Response(200, json={"data": [{"id": self.ig_posts[-1]["id"], "permalink": "https://www.instagram.com/p/x/"}]})
        if edge == "media_publish":
            c = self.ig[q["creation_id"]]
            assert c["status"] == "FINISHED"
            c["status"] = "PUBLISHED"
            self.ig_posts.append({**c, "id": f"m{len(self.ig_posts) + 1}"})
            return httpx.Response(200, json={"id": self.ig_posts[-1]["id"]})
        if node in self.ig:
            c = self.ig[node]
            c["looks"] += 1
            if c["status"] == "IN_PROGRESS" and c["looks"] > 1:
                c["status"] = "FINISHED"
            return httpx.Response(200, json={"status_code": c["status"], "status": "ok"})
        if edge in ("video_reels", "video_stories"):
            if q["upload_phase"] == "start":
                vid = f"70{len(self.fb) + 1}"
                self.fb[vid] = {"page": node}
                return httpx.Response(200, json={"video_id": vid, "upload_url": f"https://rupload.facebook.com/video-upload/{vid}"})
            v = self.fb[q["video_id"]]
            assert v["file"]
            if not v.get("posted"):
                v["posted"] = True
                self.fb_posts.append({"page": node, "edge": edge, **q})
            return httpx.Response(200, json={"success": True})
        if edge in ("videos", "photos", "feed", "photo_stories"):
            for k in ("file_url", "url"):
                if q.get(k):
                    self.fetch(q[k])
            if q.get("published") == "false":
                return httpx.Response(200, json={"id": f"ph{len(self.calls)}"})
            self.fb_posts.append({"page": node, "edge": edge, **q})
            fid = f"{node}_{len(self.fb_posts)}" if edge != "videos" else f"80{len(self.fb_posts)}"
            self.fb[fid] = {"posted": True}
            return httpx.Response(200, json={"id": fid, "post_id": fid})
        if edge == "thumbnails":
            return httpx.Response(200, json={"success": True})
        if edge in ("insights", "video_insights"):
            names = q["metric"].split(",")
            bad = {"blue_reels_play_count", "ig_reels_avg_watch_time"} & set(names)
            if bad:
                return self.err("invalid metric", 100)
            return httpx.Response(200, json={"data": [{"name": n, "values": [{"value": 0 if n == "comments" else 11}]} for n in names if n != "saved"]})
        if node in self.fb:
            return httpx.Response(200, json={"id": node, "status": {"video_status": "ready", "uploading_phase": {"status": "complete"}, "processing_phase": {"status": "complete"}, "publishing_phase": {"status": "complete"}}, "permalink_url": f"https://www.facebook.com/{node}", "views": 9})
        return httpx.Response(200, json={"id": node, "name": "Acc", "username": "acc", "followers_count": 50, "media_count": 3, "permalink": "https://www.instagram.com/p/x/"})


@pytest.fixture
def web(monkeypatch):
    w = Web()
    monkeypatch.setattr(base, "http_client", w.client)
    monkeypatch.setattr("app.services.instagram.http_client", w.client)
    s = get_settings()
    monkeypatch.setattr(s, "youtube_client_id", "1-a.apps.googleusercontent.com")
    monkeypatch.setattr(s, "youtube_client_secret", "GOCSPX-secret-secret")
    monkeypatch.setattr(jobs, "dispatch", lambda jid: jobs.run_job(jid))
    with session_scope() as db:
        for t in (Publication, SocialAccount, SocialNotice, SocialReport):
            for x in db.scalars(select(t)).all():
                db.delete(x)
        for x in db.scalars(select(InstagramAccount)).all():
            db.delete(x)
    return w


def join(client, platform: str) -> str:
    """The whole browser trip: start, provider, back. Returns where the browser ends up."""
    url = client.post(f"/api/social/connect/{platform}").json()["url"]
    q = parse_qs(urlparse(url).query)
    r = client.get(f"/api/social/callback/{platform}", params={"code": "abc", "state": q["state"][0]}, follow_redirects=False)
    assert r.status_code == 303
    return r.headers["location"]


@pytest.fixture
def six(client, web):
    """Two Instagram accounts, two YouTube channels, two Facebook Pages."""
    make_account("17841400000000901"), make_account("17841400000000902")
    join(client, "youtube"), join(client, "youtube")
    web.pages = web.pages[:2]
    join(client, "facebook")
    items = client.get("/api/social/accounts").json()["items"]
    return {p: [a["id"] for a in items if a["platform"] == p] for p in ("instagram", "youtube", "facebook")}


def video(seconds=6, size=(360, 640), name="clip.mp4") -> int:
    key = files.new_key("mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s={size[0]}x{size[1]}:r=30:d={seconds}", "-f", "lavfi", "-i", f"sine=300:d={seconds}", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(storage.local_path(key))], check=True)
    return row(kind="video", key=key, name=name, mime="video/mp4", width=size[0], height=size[1], duration=float(seconds), size=storage.local_path(key).stat().st_size)


def row(**k) -> int:
    with session_scope() as db:
        m = StudioMedia(origin="uploaded", **k)
        db.add(m)
        db.flush()
        return m.id


def picture(w=1080, h=1350, shade=90) -> int:
    with session_scope() as db:
        return files.save_image(db, np.full((h, w, 3), shade, np.uint8), origin="generated", name="Tea shop", prompt="A tea shop").id


def draft(client, ids, accounts, **k):
    r = client.post("/api/social/publications", json={"source": {"type": "media", "ids": ids}, "account_ids": accounts, "title": "Our tea shop", "text": "How the tea shop began.", **k})
    assert r.status_code == 200, r.text
    p = r.json()
    for t in p["targets"]:
        if t["account"]["platform"] == "youtube":
            client.patch(f"/api/social/targets/{t['target_id']}", json={"fields": {"made_for_kids": False}})
    return client.get(f"/api/social/publications/{p['id']}").json()


def confirm(client, p, when="now", only=None, **k):
    return client.post(f"/api/social/publications/{p['id']}/confirm", json={"confirm": True, "items": [{"target_id": t["target_id"], "when": when, **k} for t in p["targets"] if only is None or t["target_id"] in only]})


def settle(client, p, rounds=8):
    """Let the scheduler's clock run."""
    for i in range(rounds):
        engine.tick(now() + timedelta(minutes=3 * (i + 1)))
    return {t["account"]["platform"] + str(t["account"]["id"]): t for t in client.get(f"/api/social/publications/{p['id']}").json()["targets"]}


# ------------------------------------------------------------------ accounts
def test_two_accounts_on_each_platform_connect_and_show(client, web, six):
    assert [len(v) for v in six.values()] == [2, 2, 2]
    d = client.get("/api/social/accounts").json()["items"]
    yt = [a for a in d if a["platform"] == "youtube"]
    assert [a["name"] for a in yt] == ["Time Machine India", "Technology"] and yt[0]["stats"]["followers"] == 120 and yt[0]["status"] == "connected" and [a["is_default"] for a in yt] == [True, False]
    raw = json.dumps(d)
    assert not any(x in raw for x in ("rt-UC", "at-UC", "page-90", "LONG-LIVED"))
    with session_scope() as db:
        a = db.get(SocialAccount, six["youtube"][0])
        assert "rt-UC1" not in a.refresh_enc and decrypt_token(a.refresh_enc) == "rt-UC1"


def test_sign_in_is_single_use_and_tied_to_its_platform(client, web):
    url = client.post("/api/social/connect/youtube").json()["url"]
    q = parse_qs(urlparse(url).query)
    assert q["code_challenge_method"] == ["S256"] and q["access_type"] == ["offline"] and "GOCSPX" not in url
    st = q["state"][0]
    go = lambda p, **k: client.get(f"/api/social/callback/{p}", params=k, follow_redirects=False).headers["location"]  # noqa: E731
    assert "error=" in go("facebook", code="x", state=st)
    assert "connected=Time" in go("youtube", code="x", state=st)
    assert "expired" in go("youtube", code="x", state=st) and "expired" in go("youtube", code="x", state="made-up")
    st2 = parse_qs(urlparse(client.post("/api/social/connect/youtube").json()["url"]).query)["state"][0]
    with session_scope() as db:
        db.get(OAuthState, st2).created_at = now() - timedelta(minutes=20)
    assert "expired" in go("youtube", code="x", state=st2)
    st3 = parse_qs(urlparse(client.post("/api/social/connect/youtube").json()["url"]).query)["state"][0]
    assert "cancelled" in go("youtube", error="access_denied", state=st3)


def test_accounts_that_cant_publish_say_why(client, web):
    join(client, "facebook")
    a = {x["name"]: x for x in client.get("/api/social/accounts").json()["items"]}
    assert a["Read only Page"]["status"] == "limited" and "role on this Page" in a["Read only Page"]["problem"] and a["Business Page"]["can_publish"]
    web.scope = youtube.YouTube.scopes[1]
    assert "connected" in join(client, "youtube")
    a = {x["name"]: x for x in client.get("/api/social/accounts").json()["items"]}
    assert "Upload permission" in a["Time Machine India"]["problem"]
    web.pages = []
    assert "personal+profile" in join(client, "facebook")


def test_disconnect_forgets_access_cancels_plans_and_drops_youtube_numbers(client, web, six):
    aid = six["youtube"][1]
    p = draft(client, [video()], [aid])
    assert confirm(client, p, "at", at=f"{datetime.now() + timedelta(days=2):%Y-%m-%dT%H:%M}").status_code == 200
    stats.refresh(aid)
    r = client.post(f"/api/social/accounts/{aid}/disconnect").json()
    assert "1 planned posts were cancelled" in r["message"] and r["account"]["status"] == "disconnected"
    assert not any("revoke" in c[1] for c in web.calls)  # the other channel would lose access as well
    with session_scope() as db:
        a = db.get(SocialAccount, aid)
        assert a.token_enc == a.refresh_enc == "" and not db.scalar(select(func.count(SocialAccountStat.id)).where(SocialAccountStat.account_id == aid))
    client.post(f"/api/social/accounts/{six['youtube'][0]}/disconnect")
    assert any("revoke" in c[1] for c in web.calls)
    ig = six["instagram"][0]
    client.post(f"/api/social/accounts/{ig}/disconnect")
    with session_scope() as db:
        assert db.get(InstagramAccount, db.get(SocialAccount, ig).ig_id).access_token_enc == ""


def test_google_access_is_renewed_and_a_refused_renewal_asks_for_sign_in(client, web, six):
    aid = six["youtube"][0]
    with session_scope() as db:
        db.get(SocialAccount, aid).expires_at = now() - timedelta(hours=1)
    assert client.post(f"/api/social/accounts/{aid}/refresh").status_code == 200
    with session_scope() as db:
        a = db.get(SocialAccount, aid)
        assert decrypt_token(a.token_enc) == "fresh-rt-UC1"
        a.expires_at = now() - timedelta(hours=1)
    web.fail["oauth2.googleapis.com/token"] = [httpx.Response(400, json={"error": "invalid_grant", "error_description": "Token has been expired or revoked."})]
    assert client.post(f"/api/social/accounts/{aid}/refresh").status_code == 502
    assert client.get("/api/social/accounts").json()["items"][0]
    a = next(x for x in client.get("/api/social/accounts").json()["items"] if x["id"] == aid)
    assert a["status"] == "needs_reauth"
    web.next_channel = 0
    join(client, "youtube")
    assert next(x for x in client.get("/api/social/accounts").json()["items"] if x["id"] == aid)["status"] == "connected"


# ------------------------------------------------------------------ people
def test_people_cannot_see_or_use_each_others_accounts(client, web, monkeypatch):
    who = {"id": "asha", "level": "standard"}
    monkeypatch.setattr("app.social.access.me", lambda r: access.Me(who["id"], who["id"], who["level"]))
    monkeypatch.setattr("app.social.router.me", lambda r: access.Me(who["id"], who["id"], who["level"]))
    join(client, "youtube")
    aid = client.get("/api/social/accounts").json()["items"][0]["id"]
    p = draft(client, [video()], [aid])
    tid = p["targets"][0]["target_id"]
    confirm(client, p, "at", at=f"{datetime.now() + timedelta(days=2):%Y-%m-%dT%H:%M}")
    ig = make_account("17841400000000903")
    with session_scope() as db:
        access.mirror_instagram(db)
        a = db.scalar(select(SocialAccount).where(SocialAccount.ig_id == ig))
        a.owner, a.shared = "asha", False
    who["id"] = "ravi"
    assert client.get("/api/social/accounts").json()["items"] == []
    for m, path, body in [("post", f"accounts/{aid}/refresh", None), ("post", f"accounts/{aid}/disconnect", None), ("patch", f"accounts/{aid}", {"label": "x"}), ("get", f"publications/{p['id']}", None), ("patch", f"targets/{tid}", {"fields": {}}),
                          ("post", f"queue/t{tid}/cancel", None), ("post", f"queue/t{tid}/publish-now", None), ("get", f"analytics?account_id={aid}", None), ("delete", f"publications/{p['id']}", None), ("post", f"connect/youtube?reconnect={aid}", None)]:
        assert client.request(m, f"/api/social/{path}", json=body).status_code == 404, path
    assert client.post("/api/social/publications", json={"source": {"type": "media", "ids": [picture()]}, "account_ids": [aid]}).status_code == 404
    assert client.get("/api/social/queue").json()["items"] == [] and client.get("/api/social/analytics").json()["accounts"] == []
    # the older Instagram screens keep the same rule
    assert client.get("/api/instagram/accounts").json()["accounts"] == [] and client.get("/api/integrations/instagram/status").json()["accounts"] == []
    assert client.delete(f"/api/instagram/accounts/{ig}").status_code == 404 and client.post("/api/integrations/instagram/disconnect", json={"account_id": ig}).status_code == 404
    web.next_channel = 0
    assert "already+connected+by+another" in join(client, "youtube")
    who["id"] = "asha"
    client.patch(f"/api/social/accounts/{aid}", json={"shared": True})
    who["id"] = "ravi"
    assert [a["id"] for a in client.get("/api/social/accounts").json()["items"]] == [aid]  # shared: may post, may not manage
    assert client.post(f"/api/social/accounts/{aid}/disconnect").status_code == 403 and client.patch(f"/api/social/accounts/{aid}", json={"shared": False}).status_code == 403


def test_a_sign_in_started_by_someone_else_is_refused(client, web):
    st = parse_qs(urlparse(client.post("/api/social/connect/youtube").json()["url"]).query)["state"][0]
    with session_scope() as db, pytest.raises(service.Problem):
        service.take_state(db, "youtube", st, access.Me("other", "Other"))


# ------------------------------------------------------------------ publishing
def test_one_video_goes_to_six_accounts_with_their_own_text(client, web, six):
    p = draft(client, [video(size=(1080, 1920))], sum(six.values(), []))
    assert {t["account"]["platform"]: t["format"] for t in p["targets"]} == {"instagram": "reel", "youtube": "video", "facebook": "reel"}
    ig = [t for t in p["targets"] if t["account"]["platform"] == "instagram"]
    client.patch(f"/api/social/targets/{ig[0]['target_id']}", json={"fields": {"caption": "Only here", "hashtags": ["Tea", "#Pune"]}})
    r = confirm(client, p)
    assert r.status_code == 200, r.text
    done = settle(client, p)
    assert {t["status"] for t in done.values()} == {"published"}, [(k, t["status"], t["error"]) for k, t in done.items()]
    assert len(web.videos) == 2 and len(web.ig_posts) == 2 and len(web.fb_posts) == 2 and {f["page"] for f in web.fb_posts} == {"901", "902"}
    assert "Only here\n\n#Tea #Pune" in [x.get("caption") for x in web.ig_posts] and not any("is_ai_generated" in x for x in web.ig_posts)  # the person's own video
    v = next(iter(web.videos.values()))
    assert v["snippet"]["title"] == "Our tea shop" and v["status"]["selfDeclaredMadeForKids"] is False and v["status"]["privacyStatus"] == "public"
    assert done[f"youtube{six['youtube'][0]}"]["permalink"].startswith("https://www.youtube.com/watch?v=v")
    assert web.downloads and not any(storage.exists(k) for k in web.downloads)  # public copies are gone afterwards
    log = [e["event"] for e in done[f"youtube{six['youtube'][0]}"]["log"]]
    assert log[0] == "queued" and log[-1] == "published"


def test_one_failure_never_stops_the_others(client, web, six):
    web.fail["POST graph.facebook.com/v26.0/901/video_reels"] = [web.err("Bad video", 100)]
    p = draft(client, [video(size=(1080, 1920))], sum(six.values(), []))
    confirm(client, p)
    done = settle(client, p)
    st = {k: t["status"] for k, t in done.items()}
    bad = f"facebook{six['facebook'][0]}"
    assert st.pop(bad) == "failed" and set(st.values()) == {"published"} and "Bad video" in done[bad]["error"]
    assert any("Bad video" in n["text"] for n in client.get("/api/social/notices").json())
    assert client.post(f"/api/social/queue/{done[bad]['id']}/retry").status_code == 200
    assert settle(client, p)[bad]["status"] == "published" and len(web.fb_posts) == 2


def test_images_and_carousels_go_where_they_can(client, web, six):
    p = draft(client, [picture()], sum(six.values(), []))
    assert "youtube" not in [t["account"]["platform"] for t in p["targets"]] and len(p["targets"]) == 4
    r = client.put(f"/api/social/publications/{p['id']}/accounts", json={"account_ids": [six["youtube"][0], six["instagram"][0], six["facebook"][0]]}).json()
    assert "no post type" in r["skipped"][0] and len(r["targets"]) == 2
    confirm(client, r)
    assert {t["status"] for t in settle(client, r).values()} == {"published"} and web.ig_posts[0]["image_url"] and web.ig_posts[0]["is_ai_generated"] == "true"
    c = draft(client, [picture(shade=s) for s in (10, 60, 110)], [six["instagram"][1], six["facebook"][1]])
    assert {t["format"] for t in c["targets"]} == {"carousel"}
    confirm(client, c)
    assert {t["status"] for t in settle(client, c).values()} == {"published"}
    assert len(web.ig_posts[-1]["children"].split(",")) == 3 and [k for k in web.fb_posts[-1] if k.startswith("attached")] == [f"attached_media[{i}]" for i in range(3)]


def test_stories(client, web, six):
    p = draft(client, [picture(1080, 1920)], [six["instagram"][0], six["facebook"][0]])
    for t in p["targets"]:
        assert client.patch(f"/api/social/targets/{t['target_id']}", json={"format": "story"}).status_code == 200
    confirm(client, p)
    assert {t["status"] for t in settle(client, p).values()} == {"published"} and web.ig_posts[0]["media_type"] == "STORIES" and web.fb_posts[0]["edge"] == "photo_stories"


def test_a_long_landscape_video_goes_to_youtube_with_its_thumbnail(client, web, six):
    p = draft(client, [video(200, (640, 360))], [six["youtube"][0], six["facebook"][0]])
    assert {t["format"] for t in p["targets"]} == {"video"}
    client.patch(f"/api/social/publications/{p['id']}", json={"cover_id": picture(1280, 720)})
    confirm(client, p)
    assert {t["status"] for t in settle(client, p).values()} == {"published"} and web.videos["v1"]["thumbnail"] > 1000 and any("thumbnails" in c[1] and "facebook" in c[1] for c in web.calls)


def test_interrupted_youtube_upload_continues_and_never_posts_twice(client, web, six, monkeypatch):
    monkeypatch.setattr(youtube, "CHUNK", 256 * 1024)
    p = draft(client, [video(20, (1080, 1920))], [six["youtube"][0]])
    web.fail["PUT www.googleapis.com/upload/session"] = [None, httpx.ReadTimeout("slow")]
    confirm(client, p)
    t = settle(client, p, 1)[f"youtube{six['youtube'][0]}"]
    assert t["status"] in ("queued", "processing", "uploading", "published")
    assert settle(client, p)[f"youtube{six['youtube'][0]}"]["status"] == "published" and len(web.sessions) == 1 and len(web.videos) == 1
    # the answer to the very last piece is lost
    q = draft(client, [video(3, (1080, 1920), "b.mp4")], [six["youtube"][0]])
    real, state = Web.youtube, {"lost": False}

    def lose(self, r, path, qs):
        out = real(self, r, path, qs)
        if "/upload/session/" in path and out.status_code == 200 and not state["lost"]:
            state["lost"] = True
            raise httpx.ReadTimeout("lost")
        return out
    monkeypatch.setattr(Web, "youtube", lose)
    confirm(client, q)
    assert settle(client, q)[f"youtube{six['youtube'][0]}"]["status"] == "published" and len(web.videos) == 2


def test_an_unclear_facebook_answer_is_never_repeated_blindly(client, web, six):
    p = draft(client, [picture()], [six["facebook"][0]])
    web.fail["POST graph.facebook.com/v26.0/901/photos"] = [httpx.ReadTimeout("no answer")]
    confirm(client, p)
    t = next(iter(settle(client, p).values()))
    assert t["status"] == "failed" and t["unclear"] and "may or may not" in t["error"] and web.fb_posts == []
    assert client.post(f"/api/social/queue/{t['id']}/retry", json={}).status_code == 409
    assert client.post(f"/api/social/queue/{t['id']}/retry", json={"checked": True}).status_code == 200
    assert next(iter(settle(client, p).values()))["status"] == "published" and len(web.fb_posts) == 1


def test_temporary_trouble_is_retried_with_a_limit(client, web, six, monkeypatch):
    p = draft(client, [picture()], [six["instagram"][0]])
    web.fail["17841400000000901/media"] = [web.err("Please retry", 2, 500) for _ in range(9)]
    confirm(client, p)
    t = next(iter(settle(client, p, 0).values()))
    assert t["status"] == "queued" and t["attempts"] == 1 and t["next_attempt_at"] and "Please retry" in t["error"]
    for h in range(1, 12):
        engine.tick(now() + timedelta(hours=8 * h))
    t = next(iter(settle(client, p, 0).values()))
    assert t["status"] == "failed" and t["attempts"] == 5 and len([1 for c in web.calls if c[0] == "POST" and c[1].endswith("901/media")]) == 5


def test_a_refused_token_waits_for_sign_in_and_then_goes_on(client, web, six):
    p = draft(client, [picture()], [six["facebook"][0]])
    web.fail["901/photos"] = [web.err("Session expired", 190, 401)]
    confirm(client, p)
    t = next(iter(settle(client, p).values()))
    assert t["status"] == "needs_reauth" and len([n for n in client.get("/api/social/notices").json() if "sign in" in n["text"].lower()]) == 1
    assert client.post(f"/api/social/queue/{t['id']}/retry").status_code == 409
    join(client, "facebook")
    assert client.post(f"/api/social/queue/{t['id']}/retry").status_code == 200
    assert next(iter(settle(client, p).values()))["status"] == "published"


def test_a_worker_crash_is_recovered_without_a_second_post(client, web, six, monkeypatch):
    p = draft(client, [picture()], [six["instagram"][0]])
    tid = p["targets"][0]["target_id"]
    monkeypatch.setattr(jobs, "dispatch", lambda jid: None)  # the worker dies before doing anything
    confirm(client, p)
    with session_scope() as db:
        assert db.get(PublicationTarget, tid).claimed_at and not engine.claim(tid)
    monkeypatch.setattr(jobs, "dispatch", lambda jid: jobs.run_job(jid))
    engine.tick(now() + timedelta(minutes=5))
    assert web.ig_posts == []
    for i in range(3):
        engine.tick(now() + timedelta(minutes=40 + 3 * i))
    assert len(web.ig_posts) == 1
    # Instagram published, but the answer was lost: found again instead of posted again
    with session_scope() as db:
        t = db.get(PublicationTarget, tid)
        t.status, t.external_id, t.state, t.next_attempt_at = "processing", "", {"container": "c1"}, now()
    engine.tick(now() + timedelta(minutes=1))
    with session_scope() as db:
        assert db.get(PublicationTarget, tid).external_id == "m1" and len(web.ig_posts) == 1


# ------------------------------------------------------------------ planning
def test_different_times_for_different_accounts_and_nothing_goes_early(client, web, six):
    p = draft(client, [picture()], six["instagram"] + six["facebook"])
    t = p["targets"]
    day = datetime.now(timezone.utc).astimezone(engine.utc(now()).tzinfo) + timedelta(days=1)
    r = client.post(f"/api/social/publications/{p['id']}/confirm", json={"confirm": True, "items": [{"target_id": t[0]["target_id"], "when": "at", "at": f"{day:%Y-%m-%d}T09:00", "timezone": "Asia/Kolkata"}, {"target_id": t[1]["target_id"], "when": "at", "at": f"{day:%Y-%m-%d}T21:30", "timezone": "Asia/Kolkata"}, {"target_id": t[2]["target_id"], "when": "queue"}]})
    assert r.status_code == 200, r.text
    got = r.json()["targets"]
    assert [x["status"] for x in got] == ["scheduled", "scheduled", "scheduled", "draft"] and got[0]["local"].endswith("09:00") and got[1]["local"].endswith("21:30") and got[2]["local"][-5:] in ("10:00", "19:30")
    assert engine.tick()["claimed"] == [] and web.ig_posts == []
    assert client.post(f"/api/social/queue/{got[2]['id']}/publish-now").status_code == 200
    engine.tick(engine.utc(datetime.fromisoformat(got[0]["scheduled_at"])) + timedelta(minutes=1))
    assert len(web.ig) == 1 and len(web.fb_posts) == 1
    cal = client.get(f"/api/social/calendar?from={day:%Y-%m-%d}&to={day + timedelta(days=1):%Y-%m-%d}").json()
    assert got[1]["id"] in [i["id"] for i in cal["items"]] and cal["items"][0]["account"]["name"]
    assert client.post(f"/api/social/queue/{got[1]['id']}/reschedule", json={"at": f"{day + timedelta(days=1):%Y-%m-%d}T08:00"}).json()["local"].endswith("08:00")
    assert client.post(f"/api/social/queue/{got[1]['id']}/reschedule", json={"at": "2020-01-01T08:00"}).status_code == 400
    assert client.post(f"/api/social/queue/{got[1]['id']}/cancel").json()["status"] == "cancelled"


def test_nothing_is_sent_without_confirmation(client, web, six):
    p = draft(client, [picture()], [six["instagram"][0]])
    r = client.post(f"/api/social/publications/{p['id']}/confirm", json={"items": [{"target_id": p["targets"][0]["target_id"], "when": "now"}]})
    assert r.status_code == 400
    with session_scope() as db:
        t = db.get(PublicationTarget, p["targets"][0]["target_id"])
        t.status, t.next_attempt_at = "queued", now()
    engine.tick()
    assert web.ig == {} and "never confirmed" in client.get(f"/api/social/publications/{p['id']}").json()["targets"][0]["error"]


def test_the_same_content_twice_needs_a_clear_yes(client, web, six):
    pic = picture()
    a = draft(client, [pic], [six["instagram"][0]])
    confirm(client, a)
    settle(client, a)
    b = draft(client, [pic], [six["instagram"][0], six["instagram"][1]])
    t = {x["account"]["id"]: x for x in b["targets"]}
    assert "was posted to" in t[six["instagram"][0]]["review"]["duplicate"] and not t[six["instagram"][1]]["review"]["duplicate"]
    assert confirm(client, b).status_code == 409 and len(web.ig_posts) == 1
    assert client.get(f"/api/social/publications/{b['id']}").json()["confirmed_at"] is None  # all or nothing
    assert confirm(client, b, allow_duplicate=True).status_code == 200


def test_checks_before_publishing(client, web, six):
    p = draft(client, [video(size=(640, 360))], six["instagram"][:1] + six["youtube"][:1] + six["facebook"][:1])
    t = {x["account"]["platform"]: x for x in p["targets"]}
    tid = t["youtube"]["target_id"]
    assert client.patch(f"/api/social/targets/{t['facebook']['target_id']}", json={"format": "reel"}).json()["review"]["errors"][0].startswith("The shape 640 x 360")
    assert any("Looks best" in w for w in t["instagram"]["review"]["warnings"])
    for f, word in [({"title": ""}, "title"), ({"title": "x" * 101}, "limit is 100"), ({"title": "a <b>"}, "< or >"), ({"title": "ok", "made_for_kids": None}, "children"), ({"made_for_kids": False, "tags": ["x" * 90] * 7}, "500")]:
        assert word in " ".join(client.patch(f"/api/social/targets/{tid}", json={"fields": f}).json()["review"]["errors"]), f
    assert confirm(client, p).status_code == 409 and web.sessions == {}
    assert client.patch(f"/api/social/targets/{t['instagram']['target_id']}", json={"fields": {"caption": "x" * 2300}}).json()["review"]["errors"]
    assert client.patch(f"/api/social/targets/{t['instagram']['target_id']}", json={"format": "image"}).status_code == 400


def test_own_daily_limit_and_platform_quota(client, web, six):
    aid = six["instagram"][0]
    client.patch(f"/api/social/accounts/{aid}", json={"daily_limit": 1})
    a, b = draft(client, [picture()], [aid]), draft(client, [picture(shade=20)], [aid])
    confirm(client, a)
    settle(client, a)
    r = confirm(client, b)
    assert r.status_code == 409 and "its limit" in r.json()["detail"]
    client.patch(f"/api/social/accounts/{aid}", json={"daily_limit": 5})
    web.quota = 100
    confirm(client, b)
    t = next(iter(settle(client, b, 1).values()))
    assert t["status"] == "queued" and "Instagram's own limit" in t["error"]


def test_other_shapes_are_made_without_cropping(client, web, six):
    p = draft(client, [video(4, (640, 360))], [six["facebook"][0]])
    tid = p["targets"][0]["target_id"]
    r = client.post(f"/api/social/targets/{tid}/fit", json={"aspect": "9:16"}).json()
    assert client.get(f"/api/social/jobs/{r['job_id']}").json()["status"] == "done"
    t = client.get(f"/api/social/publications/{p['id']}").json()["targets"][0]
    assert t["format"] == "reel" and (t["override"][0]["width"], t["override"][0]["height"]) == (1080, 1920) and not t["review"]["errors"] and abs(t["override"][0]["duration"] - 4) < 0.2
    img = np.zeros((900, 1600, 3), np.uint8)
    img[:, :200], img[:, -200:] = (0, 0, 255), (0, 255, 0)
    out = ingest.fit_image(img, "9:16")
    mid = out[960]
    assert out.shape == (1920, 1080, 3) and mid[10, 2] > 200 and mid[-10, 1] > 200  # both edges are still there
    assert not client.patch(f"/api/social/targets/{tid}", json={"use_original": True}).json()["override"]


# ------------------------------------------------------------------ AI
def test_ai_writes_different_text_and_flags_invented_numbers(client, web, six, monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_provider", "xai")
    monkeypatch.setattr(get_settings(), "xai_api_key", "xai-test-key-123")
    seen = []

    def fake(system, user, max_tokens=0, client=None, images=None):
        seen.append(user)
        return {"instagram": {"caption": "Chai first.", "hashtags": ["#Chai", "Pune Food"]}, "youtube": {"title": "How a <tea> shop began", "description": "The story of a tea shop with 9000 customers.", "tags": ["tea shop", "pune"], "hashtags": ["#tea"], "category": "19"},
                "facebook": {"title": "Our shop", "caption": "Remember your first chai?", "hashtags": ["#Memories"]}, "thumbnail_text": "ONE CUP"}
    monkeypatch.setattr(llm, "complete_json", fake)
    p = draft(client, [video(size=(1080, 1920))], [six["instagram"][0], six["youtube"][0], six["facebook"][0]])
    j = client.post(f"/api/social/publications/{p['id']}/write", json={"wish": "Warm"}).json()["job_id"]
    assert client.get(f"/api/social/jobs/{j}").json()["status"] == "done"
    q = client.get(f"/api/social/publications/{p['id']}").json()
    t = {x["account"]["platform"]: x for x in q["targets"]}
    assert t["instagram"]["fields"]["caption"] == "Chai first." and t["instagram"]["fields"]["hashtags"] == ["#Chai", "#PuneFood"] and t["facebook"]["fields"]["caption"] != t["instagram"]["fields"]["caption"]
    assert t["youtube"]["fields"]["title"] == "How a tea shop began" and t["youtube"]["fields"]["category"] == "19" and t["youtube"]["fields"]["made_for_kids"] is False and "9000" in t["youtube"]["review"]["warnings"][0] and "Warm" in seen[0]
    assert q["source"]["thumbnail_text"] == "ONE CUP"
    monkeypatch.setattr(get_settings(), "llm_provider", "offline")
    assert client.post(f"/api/social/publications/{p['id']}/write", json={}).status_code == 409


def test_manager_waits_for_enough_results_and_uses_only_real_ones(client, web, six):
    aid = six["instagram"][0]

    def add(n, views, hour, fmt="reel"):
        with session_scope() as db:
            for i in range(n):
                p = Publication(owner="studio", title=f"Post {hour} {i}", kind="video", media=[1], source={}, fingerprint=f"{hour}{i}{views}", confirmed_at=now())
                db.add(p)
                at = (now() - timedelta(days=5 + 7 * i)).replace(hour=hour, minute=0)
                p.targets.append(PublicationTarget(account_id=aid, format=fmt, status="published", published_at=at, scheduled_at=at, external_id="x", fields={}, state={}, stats={"views": views, "saves": None}, stats_at=now()))
    add(3, 100, 4)
    m = client.get("/api/social/manager").json()
    b = next(a for a in m["accounts"] if a["id"] == aid)["best_times"]
    assert not b["ready"] and b["reason"] == "Needs 8 posts with results; there are 3"
    add(5, 900, 14), add(1, 5, 9), add(2, 50, 4, "story")
    m = client.get("/api/social/manager").json()
    b = next(a for a in m["accounts"] if a["id"] == aid)["best_times"]
    assert b["ready"] and b["slots"][0]["average_views"] == 900 and b["slots"][0]["from"] == "18:00"  # 14:00 UTC is 19:30 in India
    assert any(u["views"] == 5 for u in m["under"]) and m["formats"][0]["best"] == "Reel" and m["repurpose"][0]["missing"] == ["Facebook", "YouTube"]
    o = client.get("/api/social/analytics?days=90").json()
    acc = next(a for a in o["accounts"] if a["id"] == aid)
    assert acc["totals"]["views"] == 3 * 100 + 5 * 900 + 5 + 100 and acc["totals"]["saves"] is None  # unknown stays unknown
    monday = datetime(2026, 12, 28, 3, 0, tzinfo=timezone.utc)
    assert manager.weekly(monday) >= 1 and manager.weekly(monday) == 0 and manager.weekly(monday + timedelta(days=1)) == 0
    assert any("weekly report" in n["text"] for n in client.get("/api/social/notices").json())


def test_numbers_come_from_the_platforms_and_missing_ones_stay_missing(client, web, six):
    p = draft(client, [video(size=(1080, 1920))], [six["instagram"][0], six["youtube"][0], six["facebook"][0]])
    confirm(client, p)
    settle(client, p)
    r = client.post("/api/social/analytics/refresh").json()
    assert client.get(f"/api/social/jobs/{r['job_id']}").json()["status"] == "done"
    o = client.get("/api/social/analytics").json()
    m = {x["platform"]: x["metrics"] for x in o["posts"]}
    assert m["youtube"]["views"] == 500 and m["youtube"]["likes"] == 0 and m["youtube"]["comments"] is None and m["youtube"]["watch_minutes"] == 7 and m["youtube"]["click_rate"] is None
    assert m["instagram"]["views"] == 11 and m["instagram"]["comments"] == 0 and m["instagram"]["saves"] is None and m["facebook"]["views"] == 9
    with session_scope() as db:
        assert db.scalar(select(func.count(PublicationStat.id))) >= 3
        a = db.get(SocialAccount, six["youtube"][0])
        a.last_sync_at = now() - timedelta(days=31)
    stats.housekeeping(now() + timedelta(hours=7))
    with session_scope() as db:  # refreshed just now, so it may stay
        assert engine.utc(db.get(SocialAccount, six["youtube"][0]).last_sync_at) > now() - timedelta(minutes=5)


# ------------------------------------------------------------------ files, older reels, long videos
def test_large_uploads_arrive_in_pieces_and_continue(client, web, monkeypatch):
    path = storage.local_path(_key(video(5, (640, 360))))
    data = path.read_bytes()
    assert client.post("/api/social/uploads", json={"name": "a.mp4", "size": len(data)}).status_code == 400
    assert client.post("/api/social/uploads", json={"name": "a.mp4", "size": 10**13, "rights": True}).status_code == 400
    u = client.post("/api/social/uploads", json={"name": "../a.mp4", "size": len(data), "rights": True}).json()["id"]
    half = len(data) // 2
    assert client.put(f"/api/social/uploads/{u}?offset=0", content=data[:half]).json()["received"] == half
    assert client.post(f"/api/social/uploads/{u}/finish").status_code == 409
    assert client.put(f"/api/social/uploads/{u}?offset=0", content=data[:half]).json()["received"] == half  # repeated piece changes nothing
    assert client.put(f"/api/social/uploads/{u}?offset={half}", content=data[half:]).json()["received"] == len(data)
    j = client.get(f"/api/social/jobs/{client.post(f'/api/social/uploads/{u}/finish').json()['job_id']}").json()
    assert j["status"] == "done" and j["media_id"]
    c = client.get("/api/social/content").json()["items"]
    assert any(x.get("media_id") == j["media_id"] and x["group"] == "videos" for x in c)
    v = client.post("/api/social/uploads", json={"name": "x.mp4", "size": 20, "rights": True}).json()["id"]
    client.put(f"/api/social/uploads/{v}?offset=0", content=b"not a video at all!!")
    assert client.get(f"/api/social/jobs/{client.post(f'/api/social/uploads/{v}/finish').json()['job_id']}").json()["status"] == "failed"
    assert client.put("/api/social/uploads/..%2f..%2fetc?offset=0", content=b"x").status_code in (400, 404, 405)


def _key(mid):
    with session_scope() as db:
        return db.get(StudioMedia, mid).key


def test_series_reels_share_the_queue_and_the_duplicate_check(client, web, six):
    from tests.helpers import approve, make_rendered_reel
    from tests.test_publishing import _schedule

    rid = make_rendered_reel()
    assert client.post("/api/social/publications", json={"source": {"type": "reel", "id": rid}}).status_code == 400  # not approved
    approve(rid)
    with session_scope() as db:
        ig = db.get(SocialAccount, six["instagram"][0]).ig_id
        from app.models import Reel

        r = db.get(Reel, rid)
        storage.put(r.video_key, storage.local_path(_key(video(5, (1080, 1920)))))
    j = _schedule(rid, ig, minutes=3000)
    q = client.get("/api/social/queue").json()
    x = next(i for i in q["items"] if i["id"] == f"p{j}")
    assert x["status"] == "scheduled" and x["link"] == f"/reels/{rid}"
    p = draft(client, [], [six["instagram"][0], six["youtube"][0]], source={"type": "reel", "id": rid})
    t = {i["account"]["platform"]: i for i in p["targets"]}
    assert "already scheduled" in t["instagram"]["review"]["duplicate"] and not t["youtube"]["review"]["duplicate"] and p["cover"] is None
    assert client.post(f"/api/social/queue/p{j}/reschedule", json={"at": f"{datetime.now() + timedelta(days=4):%Y-%m-%dT%H:%M}"}).status_code == 200
    assert client.post(f"/api/social/queue/p{j}/cancel").status_code == 200
    with session_scope() as db:
        assert db.get(PublishJob, j).status == "cancelled"


def test_media_in_a_post_cannot_be_deleted(client, web, six):
    pic = picture()
    draft(client, [pic], [six["instagram"][0]])
    assert client.delete(f"/api/studio/media/{pic}").status_code == 409


def test_long_videos_are_joined_from_parts_with_chapters(tmp_path, monkeypatch):
    monkeypatch.setattr(render, "PART", 4)
    img = str(tmp_path / "a.jpg")
    cv2.imwrite(img, np.full((360, 640, 3), 120, np.uint8))
    tone = str(tmp_path / "v.wav")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=400:d=12", tone], check=True)
    shots = [render.Shot(i * 2.0, i * 2.0 + 2, image=img, chapter=f"Part {i // 2}", text=f"T{i}") for i in range(6)]
    assert [len(g) for g in render.parts(shots)] == [2, 2, 2]
    out = str(tmp_path / "long.mp4")
    seen = []
    render.render_any(shots, render.Look(size=(640, 360)), [(0.0, tone)], out, music="calm", progress=seen.append)
    assert all(render.check(out, (640, 360), 12).values()) and (tmp_path / "long.jpg").exists() and seen == sorted(seen)
    assert "-inf" not in subprocess.run(["ffmpeg", "-i", out, "-ss", "9", "-t", "1", "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr


def test_long_stories_are_written_chapter_by_chapter(client, monkeypatch):
    from tests.test_studio import AI, scene

    a, s = AI(), get_settings()
    for k, v in {"llm_provider": "xai", "xai_api_key": "xai-test-key-123"}.items():
        monkeypatch.setattr(s, k, v)
    monkeypatch.setattr(jobs, "dispatch", lambda jid: jobs.run_job(jid))

    def text(system, user, **k):
        if "Plan a long video" in user:
            return {"concept": "c", "hook": "h", "narrative": "n", "ending": "e", "continuity": {}, "music_mood": "calm", "chapters": [{"title": f"Chapter {i}", "seconds": 50 + i, "covers": "x"} for i in range(6)], "caption": "cap", "hashtags": []}
        if "Write only chapter" in user:
            a.prompts.append(user)
            return {"scenes": [scene(i, duration=8) for i in range(9)]}
        return a.text(system, user, **k)
    monkeypatch.setattr(llm, "complete_json", text)
    p = client.post("/api/studio/projects", json={"idea": "The story of tea", "format": "reel", "config": {"duration": 600, "aspect": "16:9", "platform": "YouTube"}}).json()
    client.post(f"/api/studio/projects/{p['id']}/brief/approve")
    j = client.post(f"/api/studio/projects/{p['id']}/story", json={}).json()["job_id"]
    assert client.get(f"/api/studio/jobs/{j}").json()["status"] == "done"
    q = client.get(f"/api/studio/projects/{p['id']}").json()
    assert q["length"] == 600 and len(q["scenes"]) == 54 and q["scenes"][0]["chapter"] == "Chapter 0" and q["scenes"][-1]["chapter"] == "Chapter 5" and "The chapter before ended" in a.prompts[2]


def test_youtube_chapter_list_uses_real_times(client, web, six):
    v = video(30, (640, 360))
    with session_scope() as db:
        db.get(StudioMedia, v).meta = {"chapters": [{"at": 0, "title": "Start"}, {"at": 75, "title": "Middle"}, {"at": 3700, "title": "End"}]}
    p = draft(client, [v], [six["youtube"][0]])
    assert "0:00 Start\n1:15 Middle\n1:01:40 End" in p["targets"][0]["fields"]["description"]


# ------------------------------------------------------------------ settings
def test_app_settings_never_return_the_secret(client, web, monkeypatch):
    monkeypatch.setattr(get_settings(), "youtube_client_id", "")
    monkeypatch.setattr(get_settings(), "youtube_client_secret", "")
    assert "Google client" in client.get("/api/social/options").json()["connect"]["youtube"] and client.post("/api/social/connect/youtube").status_code == 409
    assert client.put("/api/social/apps/youtube", json={"client_id": "nonsense", "client_secret": "GOCSPX-secret-secret"}).status_code == 422
    r = client.put("/api/social/apps/youtube", json={"client_id": "9-z.apps.googleusercontent.com", "client_secret": "GOCSPX-secret-secret"})
    assert r.status_code == 200 and "GOCSPX" not in r.text and r.json()["has_secret"] and r.json()["redirect_uri"].endswith("/api/social/callback/youtube")
    assert client.put("/api/social/apps/facebook", json={"config_id": "https://www.facebook.com/dialog/oauth?config_id=1234567890"}).json()["config_id"] == "1234567890"
    with session_scope() as db:
        from app.social.models import SocialApp

        assert "GOCSPX" not in db.get(SocialApp, "youtube").secret_enc
        db.delete(db.get(SocialApp, "youtube")), db.delete(db.get(SocialApp, "facebook"))


def test_keys_rotate_for_social_tokens(monkeypatch, client, web):
    from app.security import rotate_secrets

    join(client, "youtube")
    s = get_settings()
    monkeypatch.setattr(s, "app_secret_key_previous", s.app_secret_key)
    monkeypatch.setattr(s, "app_secret_key", "a-new-key")
    rotate_secrets()
    monkeypatch.setattr(s, "app_secret_key_previous", "")
    with session_scope() as db:
        a = db.scalar(select(SocialAccount).where(SocialAccount.platform == "youtube"))
        assert decrypt_token(a.refresh_enc) == "rt-UC1"
        for x in db.scalars(select(SocialAccount)).all():
            db.delete(x)
    assert encrypt_token("x") and io


def test_on_the_platform_each_domain_keeps_its_own_sign_in(client, web, monkeypatch):
    from tests.test_platform_auth import _jwks, _pass
    from app import security
    from app.platform_auth import Verifier

    s = get_settings()
    monkeypatch.setattr(s, "platform_app", "timemachine")
    monkeypatch.setattr(s, "app_base_path", "/timemachine")
    monkeypatch.setattr(security, "_platform_verifier", Verifier(jwks=_jwks()))
    h = {"x-platform-assertion": _pass("standard"), "host": "novarq-ai.tech"}
    url = client.post("/api/social/connect/youtube", headers=h).json()["url"]
    q = parse_qs(urlparse(url).query)
    assert q["redirect_uri"] == ["https://novarq-ai.tech/timemachine/api/social/callback/youtube"]
    params = {"code": "abc", "state": q["state"][0]}
    r = client.get("/api/social/callback/youtube", params=params, headers={"host": "novarq-ai.tech"}, follow_redirects=False)
    assert "Sign+in+to+the+platform" in r.headers["location"]  # the gateway's pass is missing
    r = client.get("/api/social/callback/youtube", params=params, headers=h, follow_redirects=False)
    assert r.headers["location"].startswith("https://novarq-ai.tech/timemachine/accounts?connected=")
    assert client.get("/api/social/callback/youtube", params=params, headers={**h, "x-platform-assertion": _pass("read_only")}, follow_redirects=False).status_code == 403
    items = client.get("/api/social/accounts", headers=h).json()["items"]
    assert items and items[0]["mine"]
    assert files.link(5).startswith("/timemachine/api/studio/files/5?")
    assert client.put("/api/social/apps/youtube", json={}, headers=h).status_code == 403


def test_two_first_requests_at_once_register_an_account_once(client, web):
    from concurrent.futures import ThreadPoolExecutor

    make_account("17841400000000955")
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: client.get("/api/social/accounts").status_code, range(16)))
    assert set(codes) == {200} and len(client.get("/api/social/accounts").json()["items"]) == 1
