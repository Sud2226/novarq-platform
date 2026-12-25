"""Grok pictures and video clips with a fake xAI client: requests, spending limit, fallbacks, rendering."""
from __future__ import annotations

import base64
import subprocess
from types import SimpleNamespace

import cv2
import grpc
import httpx
import numpy as np
import pytest
from sqlalchemy import select

from app import storage
from app.config import get_settings, provider_status
from app.db import session_scope
from app.models import Episode, Reel, Series
from app.services import pipeline, render
from app.services.providers import images, llm, xai, xai_video


class Rpc(Exception):
    def __init__(self, code):
        self._code = code

    def code(self):
        return self._code


class FakeXai:
    def __init__(self, image_error=None, video_error=None):
        self.images, self.videos = [], []
        self.image_error, self.video_error = image_error, video_error
        self.image = SimpleNamespace(sample=self._sample)
        self.video = SimpleNamespace(generate=self._generate)

    def _sample(self, **kw):
        self.images.append(kw)
        if self.image_error:
            raise self.image_error
        ok, png = cv2.imencode(".png", np.full((1280, 720, 3), (40, 90, 200), np.uint8))
        return SimpleNamespace(base64="data:image/png;base64," + base64.b64encode(png.tobytes()).decode(), cost_usd=0.04)

    def _generate(self, **kw):
        self.videos.append(kw)
        if self.video_error:
            raise self.video_error
        return SimpleNamespace(url=f"https://vid.example.com/{kw['duration']}.mp4", cost_usd=0.03 * kw["duration"])


@pytest.fixture
def grok(monkeypatch, tmp_path):
    s = get_settings()
    for k, v in {"xai_api_key": "xai-test-key-123", "image_provider": "xai", "video_provider": "xai"}.items():
        monkeypatch.setattr(s, k, v)
    fake = FakeXai()
    monkeypatch.setattr(xai, "client", lambda timeout=180: fake)
    clip = tmp_path / "green.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0x00C000:s=720x1280:r=24:d=5",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)], check=True)
    data = clip.read_bytes()
    real = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=data)))
    monkeypatch.setattr(xai_video.httpx, "stream", lambda m, u, **kw: real.stream(m, u))
    return fake


@pytest.fixture
def reel():
    """A scripted, storyboarded reel."""
    with session_scope() as s:
        ep = s.scalar(select(Episode).join(Series).where(Series.code == "S02", Episode.number == 1))
        r = Reel(episode_id=ep.id)
        s.add(r)
        s.flush()
        rid = r.id
    pipeline.stage_script(rid, None)
    pipeline.stage_storyboard(rid, None)
    yield rid
    with session_scope() as s:
        s.delete(s.get(Reel, rid))


def board(rid):
    with session_scope() as s:
        return dict(s.get(Reel, rid).storyboard)


@pytest.fixture(autouse=True)
def offline_script(monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_provider", "offline")


def test_images_use_grok_and_report_cost(grok, reel):
    out = pipeline.stage_images(reel, None)
    scenes = [sc for sc in board(reel)["scenes"] if sc["kind"] == "image"]
    assert {sc["image_engine"] for sc in scenes} == {"xai:grok-imagine-image-2.0"}
    assert len(grok.images) == len(scenes)
    assert grok.images[0]["aspect_ratio"] == "9:16" and "no logos" in grok.images[0]["prompt"]
    assert out["cost_usd"] == pytest.approx(0.04 * len(scenes))
    assert cv2.imread(str(storage.local_path(scenes[0]["image_key"]))).shape == (2304, 1296, 3)


def test_refused_picture_falls_back_but_account_problem_stops(grok, reel):
    grok.image_error = Rpc(grpc.StatusCode.INVALID_ARGUMENT)
    out = pipeline.stage_images(reel, None)
    assert out["provider"] == "procedural" and "built-in illustrator" in out["warnings"][0]
    grok.image_error = Rpc(grpc.StatusCode.PERMISSION_DENIED)
    with pytest.raises(images.ImageError, match="no API credit"):
        pipeline.stage_images(reel, None)


def test_video_stays_within_the_seconds_limit_and_starts_with_the_hook(grok, reel):
    pipeline.stage_images(reel, None)
    out = pipeline.stage_video(reel, None)
    scenes = board(reel)["scenes"]
    assert scenes[0]["beat"] == "hook" and scenes[0]["clip_key"]
    assert 0 < sum(v["duration"] for v in grok.videos) <= 6
    assert grok.videos[0]["image_url"].startswith("data:image/jpeg;base64,")
    assert grok.videos[0]["model"] == "grok-imagine-video-1.5-lite" and grok.videos[0]["resolution"] == "720p"
    assert "cost $" in out["note"]
    n = len(grok.videos)
    pipeline.stage_video(reel, None)  # a retry reuses what was already paid for
    assert len(grok.videos) == n
    pipeline.stage_images(reel, None)  # new pictures drop the old clips
    assert not any("clip_key" in sc for sc in board(reel)["scenes"])


def test_sixty_seconds_covers_every_picture_scene(grok, reel, monkeypatch):
    monkeypatch.setattr(get_settings(), "xai_video_seconds_per_reel", 60)
    pipeline.stage_images(reel, None)
    pipeline.stage_video(reel, None)
    assert all(sc.get("clip_key") for sc in board(reel)["scenes"] if sc["kind"] == "image")
    assert sum(v["duration"] for v in grok.videos) <= 60


def test_failed_clip_keeps_the_camera_move_and_stops_asking(grok, reel, monkeypatch):
    monkeypatch.setattr(get_settings(), "xai_video_seconds_per_reel", 60)
    grok.video_error = Rpc(grpc.StatusCode.RESOURCE_EXHAUSTED)
    pipeline.stage_images(reel, None)
    out = pipeline.stage_video(reel, None)
    assert len(grok.videos) == 1 and "spending limit" in out["warnings"][0]
    assert not any("clip_key" in sc for sc in board(reel)["scenes"])


def test_video_off_is_skipped(reel):
    assert pipeline.stage_video(reel, None)["status"] == "skipped"


def test_clip_frames_crop_and_hold_the_last_frame(tmp_path):
    path = str(tmp_path / "wide.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=640x360:r=24:d=1",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", path], check=True)
    frames = render.VideoFrames(path, render.grade_lut())
    first, last = frames.at(0), frames.at(5)
    assert first.shape == (1920, 1080, 3) and not np.array_equal(first, last)
    last[:] = 0  # callers draw on what they get
    assert frames.at(6).any()


def test_status_and_plain_reasons(grok, monkeypatch):
    st = provider_status()
    assert st["images"] == {"engine": "xai", "model": "grok-imagine-image-2.0"}
    assert st["video_generation"]["configured"] and st["video_generation"]["seconds_per_reel"] == 6
    monkeypatch.setattr(get_settings(), "llm_provider", "xai")
    monkeypatch.setattr(xai, "client", lambda timeout=180: (_ for _ in ()).throw(Rpc(grpc.StatusCode.UNAUTHENTICATED)))
    with pytest.raises(llm.LLMError, match="rejected the API key"):
        llm.complete_json("s", "u")


@pytest.mark.slow
def test_full_reel_shows_the_clip(grok):
    with session_scope() as s:
        ep = s.scalar(select(Episode).join(Series).where(Series.code == "S02", Episode.number == 1))
        r = Reel(episode_id=ep.id)
        s.add(r)
        s.flush()
        rid = r.id
    pipeline.generate(None, rid)
    with session_scope() as s:
        r = s.get(Reel, rid)
        assert r.status == "pending_approval", r.error
        assert r.render_meta["engines"]["video"] == ["xai:grok-imagine-video-1.5-lite"]
        assert all(r.render_meta["spec_check"].values())
        cap = cv2.VideoCapture(str(storage.local_path(r.video_key)))
        scene = r.storyboard["scenes"][0]
        cap.set(cv2.CAP_PROP_POS_MSEC, 1000 * (scene["start"] + scene["end"]) / 2)
        blue, green, red = cap.read()[1][1000, 540]
        assert green > 120 and green > 2 * red  # the green test clip, not the orange still


def test_grok_script_request_is_quick_and_failure_is_reported_once(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "llm_provider", "xai")
    monkeypatch.setattr(s, "xai_api_key", "xai-test-key-123")
    seen = {}

    def create(**kw):
        seen.update(kw)
        return SimpleNamespace(append=lambda m: None, sample=lambda: SimpleNamespace(content='{"status": "OK"}'))

    def client(timeout=180):
        seen["timeout"] = timeout
        return SimpleNamespace(chat=SimpleNamespace(create=create))

    monkeypatch.setattr(xai, "client", client)
    assert llm.complete_json("s", "u") == {"status": "OK"}
    assert seen["reasoning_effort"] == "low" and seen["timeout"] == 600 and seen["response_format"] == "json_object"

    def slow(**kw):
        raise Rpc(grpc.StatusCode.DEADLINE_EXCEEDED)

    monkeypatch.setattr(xai, "client", lambda timeout=180: SimpleNamespace(chat=SimpleNamespace(create=slow)))
    with session_scope() as db:
        ep = db.scalar(select(Episode).join(Series).where(Series.code == "S02", Episode.number == 1))
        script, _, warnings = pipeline.write_script(db, ep, None)
    assert script["engine"] == "offline-template"
    assert warnings == ["LLM call failed: xAI took too long to answer; used the offline writer instead."]
