"""YouTube channels: Google sign-in, resumable upload, thumbnail, statistics and YouTube Analytics."""
from __future__ import annotations

import base64
import hashlib
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...security import decrypt_token, encrypt_token
from .. import apps
from ..models import SocialAccount
from ..platforms import LIMITS, YOUTUBE_CATEGORIES
from . import base
from .base import Adapter, Found, Post, SocialError, Step

AUTH, TOKEN, REVOKE = "https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token", "https://oauth2.googleapis.com/revoke"
API, UPLOAD, ANALYTICS = "https://www.googleapis.com/youtube/v3", "https://www.googleapis.com/upload/youtube/v3", "https://youtubeanalytics.googleapis.com/v2/reports"
CHUNK = 8 * 1024 * 1024  # a multiple of 256 KB, as Google requires
QUOTA = {"quotaExceeded", "dailyLimitExceeded", "uploadLimitExceeded", "uploadRateLimitExceeded"}


def next_quota_day() -> int:
    """Seconds until the quota resets: midnight in California."""
    n = datetime.now(ZoneInfo("America/Los_Angeles"))
    return int(((n + timedelta(days=1)).replace(hour=0, minute=10, second=0, microsecond=0) - n).total_seconds())


def _check(r: httpx.Response) -> httpx.Response:
    if r.status_code < 400:
        return r
    try:
        err = r.json().get("error", {})
    except ValueError:
        err = {}
    if isinstance(err, str):  # the token endpoint
        text = r.json().get("error_description") or err
        raise SocialError(f"Google no longer accepts this connection: {text}" if err == "invalid_grant" else f"Google refused the sign-in: {text}", "reauth" if err in ("invalid_grant", "unauthorized_client") else "permanent")
    reason, msg = ((err.get("errors") or [{}])[0].get("reason") or ""), err.get("message") or f"HTTP {r.status_code}"
    if reason == "youtubeSignupRequired":
        raise SocialError("This Google account has no YouTube channel. Create one on YouTube, then connect again.")
    if reason in QUOTA:
        raise SocialError("YouTube's daily upload limit is used up. It will be tried again after the limit resets.", "retry", next_quota_day())
    if r.status_code == 401 or reason in ("authError", "insufficientPermissions"):
        raise SocialError(f"YouTube refused access: {msg}", "reauth")
    if r.status_code >= 500 or r.status_code == 429 or reason == "rateLimitExceeded":
        raise SocialError(f"YouTube had a temporary problem: {msg}", "retry")
    raise SocialError(f"YouTube refused this: {msg}")


def call(http: httpx.Client, method: str, url: str, token: str = "", **kw) -> httpx.Response:
    try:
        return _check(http.request(method, url, headers={**({"Authorization": f"Bearer {token}"} if token else {}), **kw.pop("headers", {})}, **kw))
    except httpx.HTTPError as e:
        raise SocialError("YouTube couldn't be reached", "retry") from e


class YouTube(Adapter):
    platform = "youtube"
    scopes = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly", "https://www.googleapis.com/auth/yt-analytics.readonly"]

    # ---------------------------------------------------------------- connecting
    def ready(self, db: Session) -> str:
        return apps.missing(db, "youtube")

    def authorize_url(self, db: Session, state: str, verifier: str, redirect_uri: str) -> str:
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        return f"{AUTH}?" + urlencode({"client_id": apps.load(db, "youtube").client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": " ".join(self.scopes), "access_type": "offline",
                                       "prompt": "consent select_account", "state": state, "code_challenge": challenge, "code_challenge_method": "S256"})

    def connect(self, db: Session, code: str, verifier: str, redirect_uri: str) -> list[Found]:
        c = apps.load(db, "youtube")
        with base.http_client() as http:
            t = call(http, "POST", TOKEN, data={"code": code, "client_id": c.client_id, "client_secret": c.secret, "redirect_uri": redirect_uri, "grant_type": "authorization_code", "code_verifier": verifier}).json()
            granted = (t.get("scope") or "").split()
            if self.scopes[1] not in granted:
                raise SocialError("Permission to see the channel wasn't given. Start again and tick every box Google shows.")
            items = call(http, "GET", f"{API}/channels", t["access_token"], params={"part": "snippet,statistics,status", "mine": "true"}).json().get("items") or []
        if not items:
            raise SocialError("This Google account has no YouTube channel. Create one on YouTube, then connect again.")
        up = self.scopes[0] in granted
        problem = "" if up and t.get("refresh_token") else "Upload permission wasn't given. Connect again and tick every box." if not up else "Google didn't give lasting access. Connect again."
        exp = datetime.now(timezone.utc) + timedelta(seconds=int(t.get("expires_in") or 3600))
        return [Found(i["id"], token=t["access_token"], refresh=t.get("refresh_token", ""), expires_at=exp, scopes=granted, can_publish=not problem, problem=problem, **self._profile(i)) for i in items]

    @staticmethod
    def _profile(i: dict) -> dict:
        sn, st, long_ok = i.get("snippet", {}), i.get("statistics", {}), (i.get("status") or {}).get("longUploadsStatus")
        num = lambda k: int(st[k]) if k in st else None  # noqa: E731
        return {"name": sn.get("title", ""), "handle": (sn.get("customUrl") or "").lstrip("@"), "account_type": "YouTube channel", "avatar_url": ((sn.get("thumbnails") or {}).get("default") or {}).get("url", ""),
                "url": f"https://www.youtube.com/channel/{i['id']}",
                "stats": {"followers": None if st.get("hiddenSubscriberCount") else num("subscriberCount"), "posts": num("videoCount"), "views": num("viewCount"), "long_uploads": long_ok}}

    def token(self, db: Session, a: SocialAccount) -> str:
        exp = a.expires_at.replace(tzinfo=timezone.utc) if a.expires_at and a.expires_at.tzinfo is None else a.expires_at
        if a.token_enc and exp and exp > datetime.now(timezone.utc) + timedelta(minutes=5):
            return decrypt_token(a.token_enc)
        if not a.refresh_enc:
            raise SocialError("This channel has to be connected again", "reauth")
        c = apps.load(db, "youtube")
        with base.http_client() as http:
            t = call(http, "POST", TOKEN, data={"client_id": c.client_id, "client_secret": c.secret, "refresh_token": decrypt_token(a.refresh_enc), "grant_type": "refresh_token"}).json()
        a.token_enc, a.expires_at = encrypt_token(t["access_token"]), datetime.now(timezone.utc) + timedelta(seconds=int(t.get("expires_in") or 3600))
        if t.get("refresh_token"):
            a.refresh_enc = encrypt_token(t["refresh_token"])
        return t["access_token"]

    def profile(self, db: Session, a: SocialAccount, token: str) -> None:
        with base.http_client() as http:
            items = call(http, "GET", f"{API}/channels", token, params={"part": "snippet,statistics,status", "id": a.external_id}).json().get("items") or []
        if not items:
            raise SocialError("YouTube no longer shows this channel", "reauth")
        p = self._profile(items[0])
        a.stats = {**(a.stats or {}), **p.pop("stats")}
        for k, v in p.items():
            setattr(a, k, v)

    def disconnect(self, db: Session, a: SocialAccount) -> str:
        """Google withdraws access for the whole Google account at once, so only do that for the last channel."""
        others = db.scalar(select(func.count(SocialAccount.id)).where(SocialAccount.platform == "youtube", SocialAccount.active.is_(True), SocialAccount.owner == a.owner, SocialAccount.id != a.id)) or 0
        blob, note = a.refresh_enc or a.token_enc, ""
        super().disconnect(db, a)
        a.stats = {}
        if others:
            return "Access was deleted here. To withdraw it at Google as well, open myaccount.google.com/connections."
        if blob:
            try:
                with base.http_client() as http:
                    call(http, "POST", REVOKE, data={"token": decrypt_token(blob)})
            except Exception:  # noqa: BLE001 - our copy is gone either way
                note = "Access was deleted here, but Google didn't confirm. You can also remove it at myaccount.google.com/connections."
        return note

    # ---------------------------------------------------------------- publishing
    def check(self, fmt, media, f):
        errors, warnings = super().check(fmt, media, f)
        title, desc, tags = (f.get("title") or "").strip(), f.get("description") or "", f.get("tags") or []
        if not title:
            errors.append("YouTube needs a title")
        if len(title) > LIMITS["youtube"]["title"]:
            errors.append(f"The title has {len(title)} characters; the limit is 100")
        if any(c in title + desc for c in "<>"):
            errors.append("YouTube doesn't allow < or > in the title or description")
        if len(desc.encode()) > LIMITS["youtube"]["description"]:
            errors.append("The description is longer than YouTube's 5,000 bytes")
        if sum(len(t) + (2 if " " in t else 0) + 1 for t in tags) > LIMITS["youtube"]["tags"]:
            errors.append("The tags together are longer than 500 characters")
        if f.get("made_for_kids") not in (True, False):
            errors.append("Say whether this video is made for children. YouTube requires it")
        if str(f.get("category") or "22") not in YOUTUBE_CATEGORIES:
            errors.append("Choose a category")
        if f.get("privacy", "public") not in ("public", "unlisted", "private"):
            errors.append("Choose who can see it")
        m = media[0]
        if m.seconds and m.seconds > 900:
            warnings.append("Videos over 15 minutes need a phone-verified channel")
        return errors, warnings

    def step(self, p: Post) -> Step:
        with base.http_client() as http:
            if not p.state.get("video"):
                self._upload(http, p)
                return Step("processing", 20)
            return self._finish(http, p)

    def _upload(self, http: httpx.Client, p: Post) -> None:
        m, st = p.media[0], p.state
        if not st.get("session"):
            f = p.fields
            body = {"snippet": {"title": f["title"].strip(), "description": f.get("description") or "", "tags": f.get("tags") or [], "categoryId": str(f.get("category") or "22"), **({"defaultLanguage": f["language"]} if f.get("language") else {})},
                    "status": {"privacyStatus": f.get("privacy", "public"), "selfDeclaredMadeForKids": bool(f.get("made_for_kids")), "containsSyntheticMedia": bool(p.ai_generated), "embeddable": f.get("embeddable") is not False}}
            r = call(http, "POST", f"{UPLOAD}/videos", p.token, params={"uploadType": "resumable", "part": "snippet,status", "notifySubscribers": "false" if f.get("notify") is False else "true"}, json=body,
                     headers={"X-Upload-Content-Length": str(m.size), "X-Upload-Content-Type": "video/mp4"})
            st["session"], st["sent"] = encrypt_token(r.headers["location"]), 0
            p.save(0)
            sent = 0
        else:
            sent = self._ask(http, p)
            if sent is None:
                return
        url = decrypt_token(st["session"])
        with open(m.path, "rb") as fh:
            while sent < m.size:
                fh.seek(sent)
                data = fh.read(CHUNK)
                try:
                    r = http.put(url, content=data, headers={"Content-Range": f"bytes {sent}-{sent + len(data) - 1}/{m.size}", "Content-Type": "video/mp4"}, timeout=300)
                except httpx.HTTPError as e:
                    raise SocialError("The upload to YouTube was interrupted. It continues from where it stopped.", "retry") from e
                if self._answer(r, p):
                    return
                sent = int(r.headers["range"].rsplit("-", 1)[1]) + 1 if r.headers.get("range") else 0
                st["sent"] = sent
                p.save(int(100 * sent / m.size))

    def _answer(self, r: httpx.Response, p: Post) -> bool:
        """True when YouTube has the whole file."""
        if r.status_code in (200, 201):
            v = r.json()
            p.state["video"], p.state["privacy"] = v["id"], (v.get("status") or {}).get("privacyStatus")
            p.state.pop("session", None)
            p.save(100)
            return True
        if r.status_code == 308:
            return False
        if r.status_code in (404, 410):  # the session expired before the file was complete, so nothing was posted
            p.state.pop("session", None)
            p.save(0)
            raise SocialError("YouTube closed the upload. It starts again.", "retry")
        _check(r)
        return False

    def _ask(self, http: httpx.Client, p: Post) -> int | None:
        """After an interruption: how much arrived? None when the whole video did, so it is never sent twice."""
        try:
            r = http.put(decrypt_token(p.state["session"]), headers={"Content-Range": f"bytes */{p.media[0].size}", "Content-Length": "0"})
        except httpx.HTTPError as e:
            raise SocialError("YouTube couldn't be reached", "retry") from e
        if self._answer(r, p):
            return None
        return int(r.headers["range"].rsplit("-", 1)[1]) + 1 if r.headers.get("range") else 0

    def _finish(self, http: httpx.Client, p: Post) -> Step:
        vid, st = p.state["video"], p.state
        items = call(http, "GET", f"{API}/videos", p.token, params={"part": "status,processingDetails", "id": vid}).json().get("items") or []
        status = items[0].get("status", {}) if items else {}
        up = status.get("uploadStatus")
        if up in ("failed", "rejected", "deleted"):
            raise SocialError(f"YouTube didn't accept the video: {status.get('failureReason') or status.get('rejectionReason') or up}")
        st["looks"] = st.get("looks", 0) + 1
        if up != "processed" and st["looks"] < 90:
            return Step("processing", 30 if st["looks"] < 10 else 120, external_id=vid, permalink=f"https://youtu.be/{vid}")
        notes = []
        if p.cover and not st.get("thumbnail"):
            try:
                call(http, "POST", f"{UPLOAD}/thumbnails/set", p.token, params={"videoId": vid}, content=p.cover.path.read_bytes(), headers={"Content-Type": "image/jpeg"})
            except SocialError as e:
                notes.append(f"The video is up, but the thumbnail wasn't accepted. Custom thumbnails need a phone-verified channel. ({e})")
            st["thumbnail"] = True
            p.save(100)
        want, got = p.fields.get("privacy", "public"), status.get("privacyStatus")
        if got and got != want:
            notes.append(f"YouTube set the video to {got} instead of {want}. Check the channel's settings on YouTube.")
        return Step("published", external_id=vid, permalink=f"https://www.youtube.com/watch?v={vid}", note=" ".join(notes))

    # ---------------------------------------------------------------- numbers
    def _report(self, http: httpx.Client, token: str, names: list[str], start: str, **params) -> dict:
        q = {"ids": "channel==MINE", "startDate": start, "endDate": f"{datetime.now(timezone.utc):%Y-%m-%d}", **params}
        out: dict = dict.fromkeys(names)

        def ask(ns: list[str]) -> None:
            d = call(http, "GET", ANALYTICS, token, params={**q, "metrics": ",".join(ns)}).json()
            if d.get("rows"):
                out.update({h["name"]: v for h, v in zip(d["columnHeaders"], d["rows"][0]) if h["name"] in out})
        try:
            ask(names)
        except SocialError as e:
            if e.kind != "permanent" or len(names) == 1:
                if e.kind == "permanent":
                    return out
                raise
            for n in names:
                try:
                    ask([n])
                except SocialError as x:
                    if x.kind == "retry":
                        raise
        return out

    def post_stats(self, a, token, external_id, fmt, state) -> dict:
        with base.http_client() as http:
            items = call(http, "GET", f"{API}/videos", token, params={"part": "statistics,snippet", "id": external_id}).json().get("items") or []
            if not items:
                raise SocialError("This video is no longer on YouTube")
            s, start = items[0].get("statistics", {}), items[0]["snippet"]["publishedAt"][:10]
            r = {}
            if self.scopes[2] in (a.scopes or []):
                r = self._report(http, token, ["estimatedMinutesWatched", "averageViewDuration", "subscribersGained", "shares"], start, filters=f"video=={external_id}")
                r |= self._report(http, token, ["videoThumbnailImpressions", "videoThumbnailImpressionsClickRate"], start, filters=f"video=={external_id}")
        num = lambda k: int(s[k]) if k in s else None  # noqa: E731
        return {"views": num("viewCount"), "likes": num("likeCount"), "comments": num("commentCount"), "shares": r.get("shares"), "watch_minutes": r.get("estimatedMinutesWatched"), "average_watch_seconds": r.get("averageViewDuration"),
                "subscribers_gained": r.get("subscribersGained"), "impressions": r.get("videoThumbnailImpressions"), "click_rate": r.get("videoThumbnailImpressionsClickRate")}

    def account_stats(self, a, token) -> dict:
        with base.http_client() as http:
            items = call(http, "GET", f"{API}/channels", token, params={"part": "snippet,statistics,status", "id": a.external_id}).json().get("items") or []
            if not items:
                raise SocialError("YouTube no longer shows this channel", "reauth")
            s = self._profile(items[0])["stats"]
            r = {}
            if self.scopes[2] in (a.scopes or []):
                r = self._report(http, token, ["views", "estimatedMinutesWatched", "averageViewDuration", "subscribersGained"], f"{datetime.now(timezone.utc) - timedelta(days=28):%Y-%m-%d}")
        return {"followers": s["followers"], "posts": s["posts"], "views": s["views"], "views_28": r.get("views"), "watch_minutes_28": r.get("estimatedMinutesWatched"), "average_watch_seconds_28": r.get("averageViewDuration"), "subscribers_gained_28": r.get("subscribersGained")}
