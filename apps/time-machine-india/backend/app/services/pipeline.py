"""Reel production pipeline: script -> storyboard -> images -> voice -> AI video clips -> render -> caption.

Each stage records status/provider/timing on the reel so the studio shows exactly what ran.
Re-running from any stage is supported (e.g. after editing the script). A new render is saved
as a new version and voids any earlier approval — approval always applies to the exact file.
"""
from __future__ import annotations

import math
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from sqlalchemy import select

from .. import storage
from ..config import get_settings
from ..db import session_scope
from ..jobs import handler, job_log
from ..models import Approval, Asset, Episode, PublishingPolicy, PublishJob, PublishStatus, Reel, ReelStatus
from . import audio, render as rnd, storyboard as sb
from .art import procedural
from .providers import images as img_provider
from .providers import tts, xai_video
from .scriptwriter import ScriptValidationError, write_script
from ..studio import usage

STAGES = ["script", "storyboard", "images", "voice", "video", "render", "caption"]
SPEC = {"width": 1080, "height": 1920, "fps": 30.0, "vcodec": "h264", "acodec": "aac", "sample_rate": 48000}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _stage(reel_id: int, stage: str, **fields) -> None:
    with session_scope() as s:
        reel = s.get(Reel, reel_id)
        st = dict(reel.stages or {})
        st[stage] = {**st.get(stage, {}), **fields}
        reel.stages = st


def _invalidate_approval(reel_id: int, reason: str) -> None:
    """A new render always voids the previous approval and cancels queued posts, whatever the reel's status."""
    with session_scope() as s:
        reel = s.get(Reel, reel_id)
        last = s.scalar(select(Approval).where(Approval.reel_id == reel_id).order_by(Approval.id.desc()).limit(1))
        if last and last.decision == "approved":
            s.add(Approval(reel_id=reel_id, decision="revoked", note=reason, decided_by="system", video_key=reel.video_key))
        for pj in s.scalars(select(PublishJob).where(PublishJob.reel_id == reel_id,
                                                      PublishJob.status.in_([PublishStatus.scheduled.value, PublishStatus.retry_wait.value]))):
            pj.status = PublishStatus.cancelled.value
            pj.history = [*pj.history, {"t": _now(), "event": "cancelled", "detail": reason}]


@handler("generate_reel")
def generate(job_id: int | None, reel_id: int, from_stage: str = "script", **_) -> None:
    start = STAGES.index(from_stage) if from_stage in STAGES else 0
    _invalidate_approval(reel_id, f"Reel regenerated from stage '{STAGES[start]}'")
    with session_scope() as s:
        reel = s.get(Reel, reel_id)
        reel.status, reel.error = ReelStatus.generating.value, ""
        st = dict(reel.stages or {})
        for name in STAGES[start:]:
            st[name] = {"status": "queued"}
        reel.stages = st
        if STAGES[start] == "video" and reel.storyboard:  # an explicit re-run asks for new clips
            reel.storyboard = {**reel.storyboard, "scenes": [_without_clip(sc) for sc in reel.storyboard["scenes"]]}
    current = STAGES[start]
    try:
        for name in STAGES[start:]:
            current = name
            _stage(reel_id, name, status="running", started=_now(), error="")
            job_log(job_id, f"stage {name} started")
            result = STAGE_FUNCS[name](reel_id, job_id) or {}
            _stage(reel_id, name, status=result.pop("status", "done"), finished=_now(), **result)
            job_log(job_id, f"stage {name} {result.get('note', 'done')}")
        with session_scope() as s:
            reel = s.get(Reel, reel_id)
            reel.status = ReelStatus.pending_approval.value
            pol = s.get(PublishingPolicy, 1)
            if pol and pol.mode == "auto_approve" and pol.policy_confirmed_at:
                # Only possible after the editor explicitly confirmed the auto-approval policy in Settings.
                s.add(Approval(reel_id=reel_id, decision="approved", note="auto-approved under confirmed policy",
                               decided_by="policy:auto", video_key=reel.video_key))
                reel.status = ReelStatus.approved.value
    except Exception as e:
        msg = "; ".join(e.errors) if isinstance(e, ScriptValidationError) else f"{type(e).__name__}: {e}"
        _stage(reel_id, current, status="failed", finished=_now(), error=msg)
        with session_scope() as s:
            reel = s.get(Reel, reel_id)
            reel.status, reel.error = ReelStatus.failed.value, f"[{current}] {msg}"
        raise


def _without_clip(scene: dict) -> dict:
    return {k: v for k, v in scene.items() if k not in ("clip_key", "clip_seconds", "clip_engine")}


def _cost_note(costs: list[float]) -> dict:
    return {"cost_usd": round(sum(costs), 4), "note": f"cost ${sum(costs):.2f}"} if costs else {}


# ------------------------------------------------------------------ stages
def stage_script(reel_id: int, job_id: int | None) -> dict:
    with session_scope() as s:
        reel = s.get(Reel, reel_id)
        episode = s.get(Episode, reel.episode_id)
        script, facts, warnings = write_script(s, episode, reel_id)
        reel.script = script
        reel.fact_ids = sorted({fid for sc in script["scenes"] for fid in sc.get("fact_ids", [])})
        reel.title = script.get("title") or episode.title
        reel.caption = script.get("caption", "")
        reel.hashtags = script.get("hashtags", [])
        return {"provider": script.get("engine"), "warnings": warnings, "facts": reel.fact_ids}


def stage_storyboard(reel_id: int, job_id: int | None) -> dict:
    with session_scope() as s:
        reel = s.get(Reel, reel_id)
        ep = s.get(Episode, reel.episode_id)
        reel.storyboard = sb.build(reel.script, ep.series.code, ep.number, ep.language)
        return {"provider": "rules", "scenes": len(reel.storyboard["scenes"])}


def stage_images(reel_id: int, job_id: int | None) -> dict:
    with session_scope() as s:
        board = dict(s.get(Reel, reel_id).storyboard)
    engines, costs, warnings = set(), [], []
    board["scenes"] = [_without_clip(sc) for sc in board["scenes"]]  # clips start on the old pictures
    for sc in board["scenes"]:
        seed = reel_id * 100 + sc["idx"]
        if sc["kind"] == "image":
            img, engine, info = img_provider.scene_image(sc, seed)
            if "cost_usd" in info:
                costs.append(info["cost_usd"])
            if "warning" in info:
                warnings.append(info["warning"])
        else:  # brand scenes are always drawn by the built-in illustrator
            img, engine = procedural.render_scene(sc["motif"], {}, sc["palette"], seed), "procedural"
        key = f"reels/{reel_id}/scene_{sc['idx']:02d}.png"
        cv2.imwrite(str(storage.local_path(key)), img, [cv2.IMWRITE_PNG_COMPRESSION, 1])
        storage.put(key)
        sc["image_key"], sc["image_engine"] = key, engine
        engines.add(engine)
        job_log(job_id, f"image {sc['idx']} via {engine}")
    with session_scope() as s:
        s.get(Reel, reel_id).storyboard = board
    return {"provider": ",".join(sorted(engines)), "warnings": warnings, **_cost_note(costs)}


def stage_voice(reel_id: int, job_id: int | None) -> dict:
    engine = tts.engine_label()
    with session_scope() as s:
        board = dict(s.get(Reel, reel_id).storyboard)
    if engine == "none":
        for sc in board["scenes"]:
            sc.pop("voice_key", None)
            sc.pop("voice_dur", None)
        with session_scope() as s:
            s.get(Reel, reel_id).storyboard = board
        return {"status": "skipped", "provider": "none", "note": "no TTS provider configured; on-screen text carries the story"}
    for sc in board["scenes"]:
        text = sc.get("narration", "").strip()
        if not text:
            continue
        try:
            mp3 = tts.synthesize(text, language=board.get("language", "en"))
        except (tts.TTSError, OSError) as exc:
            usage.record("voice", engine, None, "", units=len(text), unit="character", error=str(exc), area="series")
            raise
        usage.record("voice", engine, None, "", units=len(text), unit="character", estimate=usage.voice_price(len(text)), area="series")
        key = f"reels/{reel_id}/voice_{sc['idx']:02d}.mp3"
        storage.local_path(key).write_bytes(mp3)
        storage.put(key)
        sc["voice_key"] = key
        sc["voice_dur"] = round(len(audio.load_audio(storage.local_path(key))) / audio.SR, 3)
    with session_scope() as s:
        s.get(Reel, reel_id).storyboard = board
    return {"provider": engine}


def _timeline(board: dict) -> list[tuple[float, float]]:
    t, spans = 0.0, []
    for sc in board["scenes"]:
        d = float(sc["duration"])
        if sc.get("voice_dur"):
            d = max(d if sc["beat"] in ("time_transition", "end_card") else 2.6, sc["voice_dur"] + 0.65)
        spans.append((t, t + d))
        t += d
    return spans


def _final_spans(board: dict) -> list[tuple[float, float]]:
    """Scene times as rendered: within the 60 s limit, compressing scene lengths proportionally."""
    spans = _timeline(board)
    duration = spans[-1][1]
    if duration > 60.0:
        k = 59.5 / duration
        spans = [(a * k, b * k) for a, b in spans]
    return spans


def stage_video(reel_id: int, job_id: int | None) -> dict:
    """Animate scene pictures with AI video, opening scene first, until the per-reel seconds are used up.

    Clips are optional: if one fails, its scene keeps the camera move and the reel still completes.
    """
    cfg = get_settings()
    with session_scope() as s:
        board = dict(s.get(Reel, reel_id).storyboard)
    if not xai_video.enabled():
        board["scenes"] = [_without_clip(sc) for sc in board["scenes"]]
        with session_scope() as s:
            s.get(Reel, reel_id).storyboard = board
        return {"status": "skipped", "provider": "none", "note": "AI video is off; every scene uses camera moves", "warnings": []}
    left, made, costs, warnings = cfg.xai_video_seconds_per_reel, 0, [], []
    for sc, (a, b) in zip(board["scenes"], _final_spans(board)):
        if sc["kind"] != "image":
            continue
        # Whole seconds, long enough to cover the fade into the next scene.
        seconds = math.ceil(b - a + rnd.TRANSITION)
        if sc.get("clip_key") and sc.get("clip_seconds", 0) >= seconds and storage.local_path(sc["clip_key"]).exists():
            left -= sc["clip_seconds"]  # already paid for (e.g. a retry, or a new voiceover)
            made += 1
            continue
        for name in ("clip_key", "clip_seconds", "clip_engine"):  # too short now: never freeze on its last frame
            sc.pop(name, None)
        if seconds > min(left, cfg.xai_video_max_duration_seconds):
            continue
        key = f"reels/{reel_id}/clip_{sc['idx']:02d}.mp4"
        try:
            clip = xai_video.animate(sc.get("image_prompt", ""), storage.local_path(sc["image_key"]), storage.local_path(key), seconds)
        except xai_video.VideoGenerationError as exc:
            usage.record("video", xai_video.engine_label(), None, "", units=seconds, unit="second", error=str(exc), area="series")
            warnings.append(f"scene {sc['idx'] + 1}: {exc}; used a camera move")
            job_log(job_id, f"video {sc['idx']} failed: {exc}")
            break  # don't keep paying for, or waiting on, a service that is failing
        storage.put(key)
        sc["clip_key"], sc["clip_seconds"], sc["clip_engine"] = key, seconds, xai_video.engine_label()
        left -= seconds
        made += 1
        usage.record("video", xai_video.engine_label(), None, "", units=seconds, unit="second", estimate=usage.clip_price(seconds), actual=clip.cost_usd, area="series")
        if clip.cost_usd is not None:
            costs.append(clip.cost_usd)
        job_log(job_id, f"video {sc['idx']}: {seconds}s via {xai_video.engine_label()}")
        with session_scope() as s:  # keep each paid clip even if a later step fails
            s.get(Reel, reel_id).storyboard = {**board, "scenes": [dict(x) for x in board["scenes"]]}
    with session_scope() as s:
        s.get(Reel, reel_id).storyboard = board
    used = cfg.xai_video_seconds_per_reel - left
    if not made and not warnings:
        warnings.append(f"no scene fits in XAI_VIDEO_SECONDS_PER_REEL={cfg.xai_video_seconds_per_reel}; used camera moves")
    note = f"{made} clip(s), {used}s of video" + (f", cost ${sum(costs):.2f}" if costs else "")
    return {"provider": xai_video.engine_label(), "warnings": warnings, **_cost_note(costs), "note": note}


def stage_render(reel_id: int, job_id: int | None) -> dict:
    with session_scope() as s:
        reel = s.get(Reel, reel_id)
        board = dict(reel.storyboard)
        version = int((reel.render_meta or {}).get("version", 0)) + 1
        music_key = None
        if reel.music_asset_id:
            music_key = s.get(Asset, reel.music_asset_id).key
    spans = _final_spans(board)
    duration = spans[-1][1]
    clips: list[rnd.Clip] = []
    voice_clips, rewind_at, end_at = [], None, None
    for sc, (a, b) in zip(board["scenes"], spans):
        img = cv2.imread(str(storage.local_path(sc["image_key"])), cv2.IMREAD_COLOR)
        clip = rnd.Clip(image=img, start=a, end=b, camera=sc.get("camera", "drift"), transition=sc.get("transition", "crossfade"),
                        kind=sc["kind"], video=str(storage.local_path(sc["clip_key"])) if sc.get("clip_key") else None)
        if sc["kind"] == "portal":
            clip.data = {"from_year": datetime.now().year, "to_year": int(board.get("target_year") or 2000),
                         "rewind": rnd.headline_layer("REWIND")}
            rewind_at = max(0.0, a - 0.2)
        elif sc["kind"] == "end":
            clip.data = {"layers": rnd.endcard_layers(board.get("next_label", "COMING NEXT"), board.get("tagline", ""))}
            end_at = a + 0.3
        else:
            if sc.get("headline"):
                clip.headline = rnd.headline_layer(sc["headline"], sc.get("kicker", ""))
            if sc.get("subtitle"):
                clip.subtitle = rnd.subtitle_layer(sc["subtitle"])
        if sc.get("voice_key"):
            voice_clips.append((a + 0.18, audio.load_audio(storage.local_path(sc["voice_key"]))))
        clips.append(clip)
    music = None
    music_engine = "procedural-original"
    if music_key:
        mono = audio.load_audio(storage.local_path(music_key))
        music = np.stack([mono, mono], axis=1) * 0.6
        music_engine = f"licensed-asset:{music_key}"
    mix = audio.build_mix(duration, [a for a, _ in spans], voice_clips, rewind_at, end_at, seed=reel_id, music=music)
    with tempfile.TemporaryDirectory() as tmp:
        wav = str(Path(tmp) / "mix.wav")
        audio.write_wav(wav, mix)
        key = f"reels/{reel_id}/reel_v{version}.mp4"
        out = storage.local_path(key)
        nostalgia_first = next((a for (a, _), sc in zip(spans, board["scenes"]) if sc["beat"] == "nostalgia"), 1.0)
        from ..studio.render import one_at_a_time

        with one_at_a_time():
            res = rnd.render(clips, wav, str(out), board.get("brand_label", ""), cover_at=nostalgia_first + 1.0)
    cover_key = f"reels/{reel_id}/cover_v{version}.jpg"
    Path(res.cover_path).rename(storage.local_path(cover_key))
    storage.put(key)
    storage.put(cover_key)
    meta = rnd.probe(str(out))
    checks = {
        "resolution_1080x1920": meta["width"] == 1080 and meta["height"] == 1920,
        "fps_30": abs(meta["fps"] - 30) < 0.01,
        "duration_30_60s": 30 <= meta["duration"] <= 60.5,
        "h264": meta["vcodec"] == "h264",
        "aac_48k": meta["acodec"] == "aac" and meta["sample_rate"] == 48000,
        "under_300mb": meta["size_mb"] < 300,
    }
    for sc, (a, b) in zip(board["scenes"], spans):
        sc["start"], sc["end"] = round(a, 2), round(b, 2)
    with session_scope() as s:
        reel = s.get(Reel, reel_id)
        reel.storyboard = board
        reel.video_key, reel.cover_key, reel.duration_s = key, cover_key, meta["duration"]
        reel.render_meta = {"version": version, "probe": meta, "spec_check": checks, "music": music_engine,
                            "engines": {"images": sorted({sc.get("image_engine", "") for sc in board["scenes"]}),
                                        "video": sorted({sc["clip_engine"] for sc in board["scenes"] if sc.get("clip_engine")}),
                                        "voice": tts.engine_label()}}
        s.add(Asset(kind="video", key=key, reel_id=reel_id, label=f"render v{version}"))
    if not all(checks.values()):
        raise RuntimeError(f"Render failed spec checks: {[k for k, v in checks.items() if not v]}")
    return {"provider": f"opencv+ffmpeg ({music_engine})", "note": f"v{version} {meta['duration']:.1f}s {meta['size_mb']}MB"}


def stage_caption(reel_id: int, job_id: int | None) -> dict:
    with session_scope() as s:
        reel = s.get(Reel, reel_id)
        if not reel.caption:
            reel.caption = reel.script.get("caption", "")
        if not reel.hashtags:
            reel.hashtags = reel.script.get("hashtags", [])
        return {"provider": reel.script.get("engine", ""), "chars": len(reel.caption)}


STAGE_FUNCS = {"script": stage_script, "storyboard": stage_storyboard, "images": stage_images,
               "voice": stage_voice, "video": stage_video, "render": stage_render, "caption": stage_caption}
