"""Model -> JSON helpers (kept explicit so the API never leaks tokens)."""
from __future__ import annotations

from .models import Episode, Fact, InstagramAccount, PublishJob, Reel, Series
from .storage import studio_url


def iso(dt):
    return dt.isoformat() if dt else None


def fact(f: Fact) -> dict:
    return {"id": f.id, "year": f.year, "year_end": f.year_end, "category": f.category, "scope": f.scope, "title": f.title,
            "headline": f.headline, "claim": f.claim, "narration": f.narration, "memory_line": f.memory_line, "motif": f.motif,
            "motif_params": f.motif_params, "tags": f.tags, "sources": f.sources, "status": f.status,
            "verification_note": f.verification_note, "source_check": f.source_check, "verified_by": f.verified_by,
            "verified_at": iso(f.verified_at)}


def series(s: Series, with_episodes: bool = False) -> dict:
    out = {"id": s.id, "code": s.code, "title": s.title, "theme": s.theme, "categories": s.categories, "color": s.color,
           "episode_count": len(s.episodes)}
    if with_episodes:
        out["episodes"] = [episode(e) for e in s.episodes]
    return out


def episode(e: Episode) -> dict:
    latest = e.reels[-1] if e.reels else None
    return {"id": e.id, "series_id": e.series_id, "number": e.number, "title": e.title, "brief": e.brief,
            "focus_year": e.focus_year, "year_from": e.year_from, "year_to": e.year_to, "categories": e.categories,
            "fact_ids": e.fact_ids, "language": e.language, "reel_count": len(e.reels),
            "latest_reel": {"id": latest.id, "status": latest.status} if latest else None}


def reel(r: Reel, full: bool = False) -> dict:
    ep = r.episode
    out = {"id": r.id, "episode_id": r.episode_id, "title": r.title, "status": r.status, "duration_s": r.duration_s,
           "video_url": studio_url(r.video_key), "cover_url": studio_url(r.cover_key), "error": r.error,
           "series": {"id": ep.series.id, "code": ep.series.code, "title": ep.series.title, "color": ep.series.color},
           "episode": {"id": ep.id, "number": ep.number, "title": ep.title},
           "created_at": iso(r.created_at), "updated_at": iso(r.updated_at), "stages": r.stages,
           "language": ep.language, "trend_topic_id": r.trend_topic_id, "predicted_score": r.predicted_score}
    if full:
        board = dict(r.storyboard or {})
        for sc in board.get("scenes", []):
            sc["image_url"] = studio_url(sc.get("image_key", ""))
            sc["voice_url"] = studio_url(sc.get("voice_key", ""))
        out.update(script=r.script, storyboard=board, caption=r.caption, hashtags=r.hashtags, fact_ids=r.fact_ids,
                   render_meta=r.render_meta, music_asset_id=r.music_asset_id,
                   approvals=[{"id": a.id, "decision": a.decision, "note": a.note, "decided_by": a.decided_by,
                               "video_key": a.video_key, "decided_at": iso(a.decided_at)} for a in r.approvals])
    return out


def account(a: InstagramAccount) -> dict:
    return {"id": a.id, "ig_user_id": a.ig_user_id, "username": a.username, "account_type": a.account_type,
            "token_expires_at": iso(a.token_expires_at), "scopes": a.scopes, "followers_count": a.followers_count,
            "active": a.active, "connected_at": iso(a.connected_at)}


def publish_job(p: PublishJob, reel_obj: Reel | None = None) -> dict:
    out = {"id": p.id, "reel_id": p.reel_id, "account_id": p.account_id, "scheduled_at": iso(p.scheduled_at),
           "timezone": p.timezone, "status": p.status, "container_id": p.container_id, "media_id": p.media_id,
           "permalink": p.permalink, "attempts": p.attempts, "next_attempt_at": iso(p.next_attempt_at),
           "last_error": p.last_error, "history": p.history, "published_at": iso(p.published_at)}
    if reel_obj is not None:
        out["reel"] = {"id": reel_obj.id, "title": reel_obj.title, "cover_url": studio_url(reel_obj.cover_key),
                       "series_code": reel_obj.episode.series.code, "series_color": reel_obj.episode.series.color}
    return out
