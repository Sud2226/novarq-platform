"""Facebook Pages: Reels, videos, photos, albums and Stories. Personal profiles can't be posted to through any Meta API."""
from __future__ import annotations

import time
from urllib.parse import urlencode

import httpx
from sqlalchemy.orm import Session

from ...security import decrypt_token
from ...services import instagram as ig
from ...services.ig_config import resolve
from .. import apps
from . import base
from .base import Adapter, Found, Post, SocialError, Step, caption_of
from .meta import Graph, explain, metrics

PAGE_FIELDS = "id,name,username,link,category,followers_count,picture{url}"


class Facebook(Adapter):
    platform = "facebook"
    scopes = ["pages_show_list", "pages_read_engagement", "pages_manage_posts", "read_insights"]

    # ---------------------------------------------------------------- connecting
    def ready(self, db: Session) -> str:
        return apps.missing(db, "facebook")

    def authorize_url(self, db: Session, state: str, verifier: str, redirect_uri: str) -> str:
        c = apps.load(db, "facebook")
        ask = {"config_id": c.config_id} if c.config_id else {"scope": ",".join(self.scopes)}
        return f"{ig.AUTHORIZE_URL}?" + urlencode({"client_id": c.client_id, "redirect_uri": redirect_uri, "response_type": "code", "state": state, **ask})

    def connect(self, db: Session, code: str, verifier: str, redirect_uri: str) -> list[Found]:
        cfg = resolve(db)
        try:
            with base.http_client() as http:
                t = ig.exchange_code(code, http, cfg, redirect_uri)["access_token"]
                info = ig.token_info(t, http, cfg)
                if info["expires_at"]:  # a personal login lasts hours; Page access made from a long-lived one doesn't expire
                    t = ig._raise_for(http.get(f"{cfg.graph_base}/oauth/access_token", params={"grant_type": "fb_exchange_token", "client_id": cfg.app_id, "client_secret": cfg.app_secret, "fb_exchange_token": t}))["access_token"]
                g = Graph(http, t, cfg.graph_base)
                pages = g.get("me/accounts", fields=f"{PAGE_FIELDS},access_token,tasks", limit=100).get("data") or []
                if not pages:
                    try:  # business logins list their Pages here
                        pages = g.get("me/assigned_pages", fields=f"{PAGE_FIELDS},access_token,tasks", limit=100).get("data") or []
                    except SocialError:
                        pages = []
        except ig.IGError as e:
            raise explain(e) from e
        except httpx.HTTPError as e:
            raise SocialError("Meta couldn't be reached. Try again.", "retry") from e
        if not pages:
            raise SocialError("No Facebook Page was shared. Start again and select your Pages. A personal profile can't be used; you need a Page.")
        out = []
        for p in pages:
            problem = ""
            if "pages_manage_posts" not in info["scopes"]:
                problem = "Publishing permission wasn't given. Connect again and allow managing posts."
            elif p.get("tasks") is not None and not {"CREATE_CONTENT", "PROFILE_PLUS_CREATE_CONTENT", "PROFILE_PLUS_FULL_CONTROL"} & set(p["tasks"]):
                problem = "Your role on this Page doesn't allow creating content. Ask a Page admin for it."
            elif not p.get("access_token"):
                problem = "Meta didn't give access to this Page."
            out.append(Found(str(p["id"]), token=p.get("access_token") or "", scopes=info["scopes"], can_publish=not problem, problem=problem, **self._profile(p)))
        return out

    @staticmethod
    def _profile(p: dict) -> dict:
        return {"name": p.get("name", ""), "handle": p.get("username", ""), "account_type": f"Facebook Page{' · ' + p['category'] if p.get('category') else ''}"[:60], "avatar_url": (((p.get("picture") or {}).get("data") or p.get("picture") or {})).get("url", ""),
                "url": p.get("link") or f"https://www.facebook.com/{p['id']}", "stats": {"followers": p.get("followers_count")}}

    def token(self, db: Session, a) -> str:
        if not a.token_enc:
            raise SocialError("This Page has to be connected again", "reauth")
        return decrypt_token(a.token_enc)

    def profile(self, db: Session, a, token: str) -> None:
        with base.http_client() as http:
            p = self._profile({"id": a.external_id, **Graph(http, token).get(a.external_id, fields=PAGE_FIELDS)})
        a.stats = {**(a.stats or {}), **p.pop("stats")}
        for k, v in p.items():
            setattr(a, k, v)

    def disconnect(self, db: Session, a) -> str:
        super().disconnect(db, a)
        return "Access was deleted here. To withdraw it at Facebook as well, open Facebook, Settings, Business integrations."

    # ---------------------------------------------------------------- publishing
    def step(self, p: Post) -> Step:
        with base.http_client() as http:
            g, m = Graph(http, p.token), p.media[0]
            if p.state.pop("sending", None):  # stopped between asking and hearing back: only a person can tell
                p.save(None)
                raise SocialError("The connection broke while posting. Look at the Page before trying again.", "unclear")
            if p.format == "reel" or (p.format == "story" and m.kind == "video"):
                return self._phased(http, g, p, "video_reels" if p.format == "reel" else "video_stories")
            return {"video": self._video, "image": self._photo, "carousel": self._album, "story": self._photo_story}[p.format](g, p)

    def _send(self, g: Graph, p: Post, path: str, **data) -> dict:
        p.state["sending"] = True
        p.save(None)
        try:
            r = g.post(path, final=True, **data)
        except SocialError as e:
            if e.kind != "unclear":
                p.state.pop("sending", None)
                p.save(None)
            raise
        p.state.pop("sending", None)
        return r

    def _phased(self, http: httpx.Client, g: Graph, p: Post, edge: str) -> Step:
        """Start, let Facebook fetch the file, finish, then watch. Each part is tied to one video id, so repeating is safe."""
        page, st = p.account.external_id, p.state
        if not st.get("video"):
            r = g.post(f"{page}/{edge}", upload_phase="start")
            st["video"], st["upload_url"] = str(r["video_id"]), r["upload_url"]
            p.save(5)
        if not st.get("uploaded"):
            g._run("POST", st["upload_url"], headers={"Authorization": f"OAuth {p.token}", "file_url": p.media[0].public_url()})
            st["uploaded"] = True
            p.save(50)
        if not st.get("finished"):
            f = {"video_state": "PUBLISHED", "description": caption_of(p.fields), "title": p.fields.get("title") or None} if edge == "video_reels" else {}
            r = g.post(f"{page}/{edge}", video_id=st["video"], upload_phase="finish", **f)
            st["finished"], st["post"] = True, str(r.get("post_id") or "")
            p.save(80)
            return Step("processing", 20)
        s = g.get(st["video"], fields="status").get("status") or {}
        for phase in ("uploading_phase", "processing_phase", "publishing_phase"):
            err = (s.get(phase) or {}).get("error") or next(iter((s.get(phase) or {}).get("errors") or []), None)
            if err:
                raise SocialError(f"Facebook couldn't use this file: {err.get('message', 'no reason given')}")
        if s.get("video_status") == "error":
            raise SocialError("Facebook couldn't process this video")
        if (s.get("publishing_phase") or {}).get("status") != "complete" and s.get("video_status") != "ready":
            st["looks"] = st.get("looks", 0) + 1
            if st["looks"] > 60:
                raise SocialError("Facebook is still processing the video after a long time. Look at the Page before trying again.", "unclear")
            return Step("processing", 30)
        return Step("published", external_id=st["video"], permalink=f"https://www.facebook.com/reel/{st['video']}" if edge == "video_reels" else p.account.url)

    def _video(self, g: Graph, p: Post) -> Step:
        st = p.state
        if not st.get("video"):
            st["video"] = str(self._send(g, p, f"{p.account.external_id}/videos", file_url=p.media[0].public_url(), title=p.fields.get("title") or None, description=caption_of(p.fields))["id"])
            p.save(60)
            return Step("processing", 30)
        v = g.get(st["video"], fields="status,permalink_url")
        state = (v.get("status") or {}).get("video_status")
        if state == "error":
            raise SocialError("Facebook couldn't process this video")
        if state != "ready":
            st["looks"] = st.get("looks", 0) + 1
            if st["looks"] <= 90:
                return Step("processing", 60)
        note = ""
        if p.cover:
            try:
                g.post(f"{st['video']}/thumbnails", is_preferred="true", files={"source": ("cover.jpg", p.cover.path.read_bytes(), "image/jpeg")})
            except SocialError as e:
                note = f"The video is up, but Facebook didn't take the thumbnail. ({e})"
        link = v.get("permalink_url") or ""
        return Step("published", external_id=st["video"], permalink=f"https://www.facebook.com{link}" if link.startswith("/") else link, note=note)

    def _done(self, g: Graph, p: Post, post_id: str) -> Step:
        try:
            link = g.get(post_id, fields="permalink_url").get("permalink_url", "")
        except SocialError:
            link = ""
        return Step("published", external_id=post_id, permalink=link or p.account.url)

    def _photo(self, g: Graph, p: Post) -> Step:
        r = self._send(g, p, f"{p.account.external_id}/photos", url=p.media[0].public_url(), message=caption_of(p.fields), alt_text_custom=(p.fields.get("alt_text") or "")[:1000] or None)
        return self._done(g, p, str(r.get("post_id") or r["id"]))

    def _hidden(self, g: Graph, p: Post) -> list[str]:
        """Photos stored on the Page but not shown."""
        ids = p.state.setdefault("photos", [])
        for m in p.media[len(ids):]:
            ids.append(str(g.post(f"{p.account.external_id}/photos", url=m.public_url(), published="false")["id"]))
            p.save(int(80 * len(ids) / len(p.media)))
        return ids

    def _album(self, g: Graph, p: Post) -> Step:
        ids = self._hidden(g, p)
        r = self._send(g, p, f"{p.account.external_id}/feed", message=caption_of(p.fields), **{f"attached_media[{i}]": f'{{"media_fbid":"{x}"}}' for i, x in enumerate(ids)})
        return self._done(g, p, str(r["id"]))

    def _photo_story(self, g: Graph, p: Post) -> Step:
        r = self._send(g, p, f"{p.account.external_id}/photo_stories", photo_id=self._hidden(g, p)[0])
        return Step("published", external_id=str(r.get("post_id") or ""), permalink=p.account.url)

    # ---------------------------------------------------------------- numbers
    def post_stats(self, a, token, external_id, fmt, state) -> dict:
        with base.http_client() as http:
            g = Graph(http, token)
            is_video = fmt in ("reel", "video")
            count = lambda d, k: ((d.get(k) or {}).get("summary") or {}).get("total_count")  # noqa: E731
            if is_video:
                d = g.get(external_id, fields="post_id,views,likes.summary(true).limit(0),comments.summary(true).limit(0)")
                m = metrics(g, f"{external_id}/video_insights", ["blue_reels_play_count", "post_video_avg_time_watched", "post_video_view_time"] if fmt == "reel" else ["total_video_views", "total_video_avg_time_watched", "total_video_view_total_time"])
                post = str(d.get("post_id") or "")
                post = post if "_" in post or not post else f"{a.external_id}_{post}"
                views = next((x for x in (m.get("blue_reels_play_count"), m.get("total_video_views"), d.get("views")) if x is not None), None)
                avg = m.get("post_video_avg_time_watched", m.get("total_video_avg_time_watched"))
            else:
                d, post, views, avg = {}, external_id, None, None
            r, e = {}, {}
            if post:
                r = metrics(g, f"{post}/insights", ["post_media_view", "post_total_media_view_unique"], period="lifetime")
                try:
                    e = g.get(post, fields="shares,reactions.summary(true).limit(0),comments.summary(true).limit(0)")
                except SocialError as x:
                    if x.kind == "retry":
                        raise
        likes, comments = count(e, "reactions"), count(e, "comments")
        likes, comments = likes if likes is not None else count(d, "likes"), comments if comments is not None else count(d, "comments")
        shares = (e.get("shares") or {}).get("count", 0) if e else None
        parts = [x for x in (likes, comments, shares) if x is not None]
        return {"views": views if views is not None else r.get("post_media_view"), "reach": r.get("post_total_media_view_unique"), "likes": likes, "comments": comments, "shares": shares, "engagement": sum(parts) if parts else None,
                **({"average_watch_seconds": round(avg / 1000, 1)} if isinstance(avg, (int, float)) else {})}

    def account_stats(self, a, token) -> dict:
        with base.http_client() as http:
            g = Graph(http, token)
            p = g.get(a.external_id, fields="followers_count")
            since = int(time.time()) - 2 * 86400
            m = metrics(g, f"{a.external_id}/insights", ["page_media_view", "page_total_media_view_unique", "page_post_engagements", "page_video_views"], period="day", since=since)
        return {"followers": p.get("followers_count"), "views_day": m.get("page_media_view"), "reach_day": m.get("page_total_media_view_unique"), "engagement_day": m.get("page_post_engagements"), "video_views_day": m.get("page_video_views")}
