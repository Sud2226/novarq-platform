"""End-to-end: generate one complete reel with the built-in engines and check the Instagram spec.

Takes ~1 minute on 2 CPU cores. Skip with:  pytest -m "not slow"
"""
import pytest
from sqlalchemy import select

from app import storage
from app.db import session_scope
from app.models import Episode, Reel, Series
from app.services.pipeline import generate
from app.services.render import probe


@pytest.mark.slow
def test_generate_one_complete_reel():
    with session_scope() as s:
        ep = s.scalar(select(Episode).join(Series).where(Series.code == "S02", Episode.number == 1))
        r = Reel(episode_id=ep.id)
        s.add(r)
        s.flush()
        rid = r.id
    generate(None, rid)
    with session_scope() as s:
        r = s.get(Reel, rid)
        assert r.status == "pending_approval", r.error
        assert all(v.get("status") in ("done", "skipped") for v in r.stages.values()), r.stages
        meta = probe(str(storage.local_path(r.video_key)))
        assert (meta["width"], meta["height"], meta["fps"]) == (1080, 1920, 30.0)
        assert 30 <= meta["duration"] <= 60
        assert meta["vcodec"] == "h264" and meta["pix_fmt"] == "yuv420p"
        assert meta["acodec"] == "aac" and meta["sample_rate"] == 48000
        assert storage.exists(r.cover_key)
        assert r.caption and "#TimeMachineIndia" in r.hashtags
        first_nostalgia = next(sc for sc in r.storyboard["scenes"] if sc["beat"] == "nostalgia")
        assert first_nostalgia["start"] < 10  # hook (<=3.4s) + time transition land the first memory early
