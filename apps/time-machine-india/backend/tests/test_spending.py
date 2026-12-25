"""Every paid call, in every part of the app, ends up in one total."""
from __future__ import annotations

import json
from datetime import timedelta

import numpy as np
import pytest
from sqlalchemy import delete, func, select, text

from app import migrations
from app.config import get_settings
from app.db import engine, session_scope
from app.models import Episode, Reel
from app.services import pipeline
from app.services.providers import images, llm, tts, xai_video
from app.studio import usage
from app.studio.models import AIUsage
from app.trends import ai as trends_ai
from app.trends.util import now


@pytest.fixture
def paid(monkeypatch):
    s = get_settings()
    for k, v in {"llm_provider": "xai", "xai_api_key": "k", "image_provider": "xai", "video_provider": "xai", "tts_provider": "elevenlabs", "elevenlabs_api_key": "sk", "elevenlabs_voice_id": "v", "studio_monthly_budget_usd": 0}.items():
        monkeypatch.setattr(s, k, v)
    with session_scope() as db:
        db.execute(delete(AIUsage))
    return s


def rows(**f):
    with session_scope() as db:
        return db.scalars(select(AIUsage).filter_by(**f)).all()


def test_text_uses_the_cost_the_provider_reports(paid, monkeypatch):
    def fake(system, user, **k):
        llm._cost.set(0.0037)
        if user == "bad":
            raise llm.LLMError("not JSON")
        return {}
    monkeypatch.setattr(llm, "complete_json", fake)
    trends_ai.ask("t", "s", "good")
    with pytest.raises(trends_ai.AIUnavailable):
        trends_ai.ask("t", "s", "bad")
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: {})
    usage.text("s", "u", area="series")
    r = rows(kind="text")
    assert [(x.area, x.status, x.actual_usd, x.estimated_usd) for x in r] == [("trends", "ok", 0.0037, 0.02), ("trends", "failed", 0.0037, 0), ("series", "ok", None, 0.02)]
    with session_scope() as db:
        assert usage.spending(db)["total_usd"] == round(0.0037 * 2 + 0.02, 4)  # an unusable answer was still charged


def test_a_series_reel_is_counted(paid, monkeypatch):
    calls = iter([0.02, images.ImageRefused("no"), 0.02])

    def picture(prompt):
        x = next(calls)
        if isinstance(x, Exception):
            raise x
        return np.zeros((2304, 1296, 3), np.uint8), x
    monkeypatch.setattr(images, "xai_image", picture)
    monkeypatch.setattr(tts, "synthesize", lambda *a, **k: b"mp3")
    monkeypatch.setattr(pipeline.audio, "load_audio", lambda p: np.zeros(44100, np.float32))
    monkeypatch.setattr(xai_video, "animate", lambda *a, **k: xai_video.ClipResult(**{f: {"cost_usd": 0.1}.get(f) for f in xai_video.ClipResult.__dataclass_fields__}))
    monkeypatch.setattr(pipeline.storage, "put", lambda *a, **k: "")
    with session_scope() as db:
        r = Reel(episode_id=db.scalar(select(Episode.id).limit(1)), storyboard={"scenes": [{"idx": i, "kind": "image", "beat": "x", "motif": "memory_card", "palette": "dusk", "image_prompt": "p", "narration": "x" * 100, "duration": 4} for i in range(3)]})
        db.add(r)
        db.flush()
        rid = r.id
    pipeline.stage_images(rid, None), pipeline.stage_voice(rid, None), pipeline.stage_video(rid, None)
    r = rows(area="series")
    assert [x.status for x in r if x.kind == "image"] == ["ok", "failed", "ok"] and sum(x.units for x in r if x.kind == "voice") == 300 and [x.actual_usd for x in r if x.kind == "video"] == [0.1, 0.1]
    with session_scope() as db:
        d = usage.spending(db)
        assert d["total_usd"] == round(0.04 + 0.2 + 300 / 1000 * usage.VOICE_PER_1000, 4) and d["areas"][0]["label"] == "Nostalgia series"
        db.delete(db.get(Reel, rid))


def test_periods_groups_unknown_prices_and_the_studio_limit(client, paid):
    with session_scope() as db:
        for days, area, provider, est, act in [(0, "studio", "xai:grok-imagine-image", 0.02, 0.02), (0, "series", "elevenlabs:eleven_multilingual_v2", 0.5, None), (400, "trends", "xai:grok-4.7", 0.02, 0.01), (0, "studio", "openai:gpt-4o-mini-tts", None, None)]:
            db.add(AIUsage(kind="text", area=area, provider=provider, estimated_usd=est, actual_usd=act, at=now() - timedelta(days=days)))
    d = client.get("/api/studio/spending").json()
    assert (d["total_usd"], d["month_usd"], d["today_usd"], d["last_month_usd"]) == (0.53, 0.52, 0.52, 0) and d["unknown"] == 1 and d["reported_usd"] == 0.03 and d["budget_used_usd"] == 0.02
    assert [(c["label"], round(c["usd"], 2)) for c in d["companies"]] == [("ElevenLabs", 0.5), ("xAI (Grok)", 0.03), ("OpenAI", 0)] and len(d["months"]) == 2
    day = f"{now():%Y-%m-%d}"
    p = client.get(f"/api/studio/spending?from={now() - timedelta(days=2):%Y-%m-%d}&to={day}").json()
    assert p["period_usd"] == 0.52 and p["total_usd"] == 0.53 and "xai:grok-4.7" not in json.dumps(p["services"])
    assert client.get("/api/studio/spending?from=2026-13-45").status_code == 400


def test_bookkeeping_trouble_never_loses_paid_work(paid, monkeypatch):
    monkeypatch.setattr(usage, "session_scope", lambda: (_ for _ in ()).throw(RuntimeError("database away")))
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: {"ok": 1})
    assert usage.text("s", "u", area="series") == {"ok": 1}


def test_older_series_costs_are_copied_in_once(paid):
    with session_scope() as db:
        r = Reel(episode_id=db.scalar(select(Episode.id).limit(1)), stages={"images": {"provider": "procedural,xai:grok-imagine-image", "cost_usd": 0.12}, "video": {"provider": "xai:v", "cost_usd": 0.2}, "voice": {"provider": "none"}})
        db.add(r)
        db.flush()
        rid = r.id
    for _ in range(2):
        migrations.run(engine())
    with engine().begin() as c:
        c.execute(text("DELETE FROM schema_migrations WHERE version = 6"))
    assert migrations.run(engine()) == [6] and migrations.run(engine()) == []
    got = [x for x in rows(unit="stage") if f"reel {rid}," in x.message]
    assert sorted((x.kind, x.provider, x.actual_usd) for x in got) == [("image", "xai:grok-imagine-image", 0.12), ("video", "xai:v", 0.2)]
    with session_scope() as db:
        db.delete(db.get(Reel, rid))
        db.execute(delete(AIUsage))
        assert db.scalar(select(func.count(AIUsage.id))) == 0
