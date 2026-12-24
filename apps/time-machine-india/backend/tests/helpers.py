"""Test helpers: a fake rendered reel and a scripted fake of the Instagram Graph API."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs

import httpx
from sqlalchemy import select

from app import storage
from app.db import session_scope
from app.models import Approval, Episode, InstagramAccount, Reel, ReelStatus, Series
from app.security import encrypt_token


def make_rendered_reel(status: str = ReelStatus.pending_approval.value) -> int:
    with session_scope() as s:
        ep = s.scalar(select(Episode).join(Series).where(Series.code == "S02", Episode.number == 1))
        r = Reel(episode_id=ep.id, title="Test reel", status=status, caption="Caption", hashtags=["#TimeMachineIndia"],
                 render_meta={"spec_check": {"ok": True}}, script={"scenes": []})
        s.add(r)
        s.flush()
        r.video_key, r.cover_key = f"reels/{r.id}/reel_v1.mp4", f"reels/{r.id}/cover_v1.jpg"
        storage.local_path(r.video_key).write_bytes(b"\x00\x00\x00\x18ftypmp42")
        storage.local_path(r.cover_key).write_bytes(b"\xff\xd8\xff")
        return r.id


def approve(reel_id: int) -> int:
    with session_scope() as s:
        r = s.get(Reel, reel_id)
        a = Approval(reel_id=r.id, decision="approved", decided_by="tester", video_key=r.video_key)
        s.add(a)
        r.status = ReelStatus.approved.value
        s.flush()
        return a.id


def make_account(ig_id: str = "17841400000000001") -> int:
    with session_scope() as s:
        a = s.scalar(select(InstagramAccount).where(InstagramAccount.ig_user_id == ig_id))
        if a:
            return a.id
        a = InstagramAccount(ig_user_id=ig_id, username="timemachineindia", account_type="BUSINESS",
                             access_token_enc=encrypt_token("LONG-LIVED-TOKEN"),
                             token_expires_at=datetime.now(timezone.utc) + timedelta(days=50))
        s.add(a)
        s.flush()
        return a.id


class FakeGraph:
    """Implements just enough of graph.facebook.com for publishing tests."""

    def __init__(self, statuses=("IN_PROGRESS", "FINISHED"), fail_create_with: int | None = None, quota=(0, 50)):
        self.calls: list[tuple[str, str, dict]] = []
        self.statuses = list(statuses)
        self.fail_create_with = fail_create_with
        self.quota = quota

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        params = dict(request.url.params)
        if request.method == "POST":
            params.update({k: v[0] for k, v in parse_qs(request.content.decode()).items()})
        self.calls.append((request.method, path, params))
        if params.get("access_token") not in ("LONG-LIVED-TOKEN",) and not path.endswith(("/oauth/access_token", "/debug_token")):
            return httpx.Response(400, json={"error": {"message": "Invalid OAuth access token", "code": 190}})
        if path.endswith("/content_publishing_limit"):
            return httpx.Response(200, json={"data": [{"quota_usage": self.quota[0], "config": {"quota_total": self.quota[1], "quota_duration": 86400}}]})
        if path.endswith("/media") and request.method == "POST":
            if self.fail_create_with:
                return httpx.Response(self.fail_create_with, json={"error": {"message": "Service temporarily unavailable", "code": 2, "is_transient": True}})
            return httpx.Response(200, json={"id": "CONTAINER-1"})
        if path.endswith("/CONTAINER-1"):
            st = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
            return httpx.Response(200, json={"status_code": st, "status": "Error: video too short" if st == "ERROR" else st, "id": "CONTAINER-1"})
        if path.endswith("/media_publish"):
            return httpx.Response(200, json={"id": "MEDIA-99"})
        if path.endswith("/MEDIA-99"):
            return httpx.Response(200, json={"id": "MEDIA-99", "permalink": "https://www.instagram.com/reel/ABC123/"})
        if path.endswith("/MEDIA-99/insights"):
            return httpx.Response(200, json={"data": [{"name": m, "period": "lifetime", "values": [{"value": 10 * (i + 1)}]}
                                                      for i, m in enumerate(params["metric"].split(","))]})
        if path.endswith("/me/assigned_instagram_accounts"):
            return httpx.Response(200, json={"data": [{"id": "17841400000000001", "username": "timemachineindia"}]})
        if path.endswith("/17841400000000001"):
            return httpx.Response(200, json={"id": "17841400000000001", "username": "timemachineindia",
                                             "followers_count": 1200, "media_count": 3})
        if path.endswith("/oauth/access_token"):
            return httpx.Response(200, json={"access_token": "LONG-LIVED-TOKEN", "token_type": "bearer"})
        if path.endswith("/debug_token"):
            return httpx.Response(200, json={"data": {"is_valid": True, "expires_at": 0, "scopes": ["instagram_basic", "instagram_content_publish"]}})
        return httpx.Response(404, json={"error": {"message": f"unmocked {request.method} {path}"}})

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.handler))


def dump(o) -> str:
    return json.dumps(o, indent=1, default=str)
