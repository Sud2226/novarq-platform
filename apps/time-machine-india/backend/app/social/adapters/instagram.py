"""Instagram professional accounts through the content publishing API. Connection and tokens reuse the existing integration."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ...models import InstagramAccount
from ...services import instagram as ig
from ...services.ig_config import resolve
from .. import access
from . import base
from .base import Adapter, Post, SocialError, Step, caption_of
from .meta import Graph, explain, metrics


class Instagram(Adapter):
    platform = "instagram"
    scopes = ["instagram_basic", "instagram_content_publish", "instagram_manage_insights"]

    def ready(self, db: Session) -> str:
        cfg = resolve(db)
        return "" if cfg.ready else "Set up the Meta app under Settings, Integrations, Instagram first."

    def token(self, db: Session, a) -> str:
        from ...services.publisher import PublishBlocked, ensure_fresh_token

        row = db.get(InstagramAccount, a.ig_id)
        if row is None or not row.active or not row.access_token_enc:
            raise SocialError("This Instagram account is disconnected", "reauth")
        try:
            with ig.http_client() as http:
                return ensure_fresh_token(row, http)
        except PublishBlocked as e:
            raise SocialError(str(e), "reauth") from e
        except ig.IGError as e:
            raise explain(e) from e

    def profile(self, db: Session, a, token: str) -> None:
        from ...services.ig_integration import apply_profile

        row = db.get(InstagramAccount, a.ig_id)
        with base.http_client() as http:
            apply_profile(row, Graph(http, token).get(a.external_id, fields=ig.PROFILE_FIELDS))
        row.last_error, row.reauth_required = "", False
        access.sync_instagram(a, row)

    def disconnect(self, db: Session, a) -> str:
        from ...routers.publishing import disconnect_account

        row = db.get(InstagramAccount, a.ig_id)
        disconnect_account(db, row)
        return ""

    def step(self, post: Post) -> Step:
        with base.http_client() as http:
            return self._step(post, Graph(http, post.token))

    def _step(self, p: Post, g: Graph) -> Step:
        me, st = p.account.external_id, p.state
        if not st.get("container"):
            used = (g.get(f"{me}/content_publishing_limit", fields="quota_usage,config").get("data") or [{}])[0]
            total = (used.get("config") or {}).get("quota_total")
            if total and (used.get("quota_usage") or 0) >= total:
                raise SocialError(f"Instagram's own limit is reached ({used['quota_usage']} of {total} posts in 24 hours)", "retry", 3600)
            ai = "true" if p.ai_generated else None
            if p.format == "carousel":
                kids = st.setdefault("children", [])
                for m in p.media[len(kids):]:
                    kids.append(str(g.post(f"{me}/media", image_url=m.public_url(), is_carousel_item="true")["id"]))
                    p.save(None)
                st["container"] = str(g.post(f"{me}/media", media_type="CAROUSEL", children=",".join(kids), caption=caption_of(p.fields), is_ai_generated=ai)["id"])
            else:
                m = p.media[0]
                src = {"video_url" if m.kind == "video" else "image_url": m.public_url()}
                if p.format == "reel":
                    src |= {"media_type": "REELS", "caption": caption_of(p.fields), "share_to_feed": "false" if p.fields.get("share_to_feed") is False else "true", "cover_url": p.cover.public_url() if p.cover else None}
                elif p.format == "story":
                    src |= {"media_type": "STORIES"}
                else:
                    src |= {"caption": caption_of(p.fields), "alt_text": (p.fields.get("alt_text") or "")[:1000] or None}
                st["container"] = str(g.post(f"{me}/media", is_ai_generated=ai, **src)["id"])
            p.save(None)
            return Step("processing", 20 if p.media[0].kind == "video" else 5)
        s = g.get(st["container"], fields="status_code,status")
        code = s.get("status_code")
        if code == "PUBLISHED":  # an earlier answer was lost
            found = next(iter(g.get(f"{me}/media", fields="id,permalink", limit=1).get("data") or []), {})
            return Step("published", external_id=str(found.get("id", "")), permalink=found.get("permalink", ""))
        if code == "EXPIRED":
            st.clear()
            p.save(None)
            return Step("processing", 5)
        if code == "ERROR":
            raise SocialError(f"Instagram couldn't use this file: {s.get('status', 'no reason given')}")
        if code != "FINISHED":
            st["looks"] = st.get("looks", 0) + 1
            if st["looks"] > 60:
                raise SocialError("Instagram is still processing the file after a long time", "permanent")
            return Step("processing", 30)
        mid = str(g.post(f"{me}/media_publish", creation_id=st["container"])["id"])  # the container can be posted once, so a repeat is safe
        try:
            link = g.get(mid, fields="permalink").get("permalink", "")
        except SocialError:
            link = ""
        return Step("published", external_id=mid, permalink=link)

    def post_stats(self, a, token, external_id, fmt, state) -> dict:
        names = ["views", "reach", "likes", "comments", "shares", "saved", "total_interactions"]
        if fmt == "reel":
            names += ["ig_reels_avg_watch_time"]
        if fmt == "story":
            names = ["views", "reach", "shares", "total_interactions"]
        with base.http_client() as http:
            m = metrics(Graph(http, token), f"{external_id}/insights", names)
        out = {"views": m.get("views"), "reach": m.get("reach"), "likes": m.get("likes"), "comments": m.get("comments"), "shares": m.get("shares"), "saves": m.get("saved"), "engagement": m.get("total_interactions")}
        w = m.get("ig_reels_avg_watch_time")
        return {**out, "average_watch_seconds": round(w / 1000, 1)} if w is not None else out

    def account_stats(self, a, token) -> dict:
        with base.http_client() as http:
            g = Graph(http, token)
            p = g.get(a.external_id, fields="followers_count,media_count")
            m = metrics(g, f"{a.external_id}/insights", ["views", "reach", "total_interactions"], period="day", metric_type="total_value")
        return {"followers": p.get("followers_count"), "posts": p.get("media_count"), "views_day": m.get("views"), "reach_day": m.get("reach"), "engagement_day": m.get("total_interactions")}

