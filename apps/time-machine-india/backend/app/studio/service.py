"""Project operations shared by the API and background jobs."""
from __future__ import annotations

import io
import math
import re
import time
import zipfile
from pathlib import Path

import cv2
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import storage
from ..config import get_settings
from ..db import session_scope
from ..models import Asset, Episode, Reel, ReelStatus, Series
from ..services.providers import images, tts, xai, xai_video
from . import ai, archive, catalog, files, render, research, usage
from .models import BrandProfile, StudioMedia, StudioProject, StudioScene, StudioVersion

SCENE_FIELDS = ["title", "chapter", "duration", "narration", "visual", "image_prompt", "video_prompt", "camera", "lighting", "environment", "characters", "on_screen_text", "text_position", "transition", "audio_direction",
                "archive_query", "image_id", "clip_id", "voice_id"]
DEFAULT_AUDIO = {"music": "uplifting", "music_id": None, "music_volume": 0.6, "voice_volume": 1.0, "voice": "", "voice_name": "", "speed": 1.0, "emotion": "natural", "pronunciation": [], "subtitles": True, "narration_id": None}


class Problem(ValueError):
    """Something the person can fix; shown as is."""


def scenes_of(db: Session, pid: int) -> list[StudioScene]:
    return list(db.scalars(select(StudioScene).where(StudioScene.project_id == pid).order_by(StudioScene.position, StudioScene.id)).all())


def scene_dict(s: StudioScene) -> dict:
    return {k: getattr(s, k) for k in SCENE_FIELDS}


def clean_config(fmt: str, cfg: dict) -> dict:
    c = {"language": "en", "style": "cinematic", "custom_style": "", "audience": "", "tone": "Inspiring", "duration": 30, "platform": "Instagram", "aspect": catalog.FORMATS[fmt]["aspect"], "requirements": "", "auto": False,
         "auto_clips": False, "references": [], "ai_label": True, "resolution": "1k"} | {k: v for k, v in cfg.items() if v is not None}
    if c["language"] not in catalog.LANGUAGES or c["style"] not in catalog.STYLES or c["aspect"] not in catalog.ASPECTS or c["resolution"] not in catalog.RESOLUTIONS:
        raise Problem("Unknown language, style, shape or resolution")
    if not isinstance(c["duration"], (int, float)) or not 5 <= c["duration"] <= get_settings().studio_max_seconds:
        raise Problem(f"Choose a length from 5 to {get_settings().studio_max_seconds} seconds")
    c["duration"] = int(c["duration"])
    return c


def default_brand(db: Session) -> BrandProfile | None:
    return db.scalar(select(BrandProfile).where(BrandProfile.is_default.is_(True)).limit(1))


def look_of(db: Session, p: StudioProject) -> render.Look:
    b = db.get(BrandProfile, p.brand_id) if p.brand_id else None
    size = images.ASPECTS[p.config["aspect"]]
    if b is None:
        return render.Look(size=size)
    logo = db.get(StudioMedia, b.logo_id) if b.logo_id else None
    colors = [*(b.colors or []), "#ffffff", "#a78bfa"]
    return render.Look(size=size, text_color=colors[0], accent=colors[1], logo=str(storage.local_path(logo.key)) if logo else None, logo_position=b.logo_position)


# ------------------------------------------------------------------ versions
def snapshot(db: Session, p: StudioProject, label: str, user: str) -> StudioVersion:
    v = StudioVersion(project_id=p.id, label=label[:160], created_by=user, snapshot={"title": p.title, "config": p.config, "brief": p.brief, "brief_status": p.brief_status, "research": p.research,
                      "research_status": p.research_status, "story": p.story, "audio": p.audio, "render_id": p.render_id, "scenes": [scene_dict(s) for s in scenes_of(db, p.id)]})
    db.add(v)
    db.flush()
    old = db.scalars(select(StudioVersion).where(StudioVersion.project_id == p.id).order_by(StudioVersion.id.desc()).offset(40)).all()
    for x in old:
        db.delete(x)
    return v


def replace_scenes(db: Session, p: StudioProject, rows: list[dict]) -> None:
    for s in scenes_of(db, p.id):
        db.delete(s)
    db.flush()
    for i, r in enumerate(rows):
        db.add(StudioScene(project_id=p.id, position=i, warnings=research.warnings(p, r), **{k: r[k] for k in SCENE_FIELDS if k in r}))
    db.flush()


def restore(db: Session, p: StudioProject, v: StudioVersion, user: str) -> None:
    snapshot(db, p, "Before going back", user)
    d = v.snapshot
    for k in ("title", "config", "brief", "brief_status", "research", "research_status", "story", "audio", "render_id"):
        setattr(p, k, d[k])
    replace_scenes(db, p, d["scenes"])


def duplicate(db: Session, p: StudioProject, user: str) -> StudioProject:
    n = StudioProject(title=f"{p.title} (copy)"[:200], topic=p.topic, format=p.format, idea=p.idea, config=dict(p.config), brief=p.brief, brief_status=p.brief_status, research=p.research,
                      research_status=p.research_status, story=p.story, audio=dict(p.audio), brand_id=p.brand_id, created_by=user)
    db.add(n)
    db.flush()
    replace_scenes(db, n, [scene_dict(s) for s in scenes_of(db, p.id)])
    return n


def delete(db: Session, p: StudioProject) -> int:
    """Removes the project and its files, except files another project or a published post still uses."""
    kids, gone = db.scalars(select(StudioProject).where(StudioProject.parent_id == p.id)).all(), 0
    for k in kids:
        k.parent_id = None
    for m in db.scalars(select(StudioMedia).where(StudioMedia.project_id == p.id)).all():
        if files.in_use(db, m.id, p.id):
            m.project_id = None
        else:
            files.remove(db, m)
            gone += 1
    db.flush()
    db.delete(p)
    return gone


# ------------------------------------------------------------------ text steps
def make_brief(pid: int, user: str, answers: str = "", feedback: str = "") -> None:
    with session_scope() as db:
        p = db.get(StudioProject, pid)
        if p.brief.get("fields"):
            snapshot(db, p, "Before a new brief", user)
            db.commit()
        b = ai.brief(db, p, user, answers, feedback)
        p.brief, p.brief_status, p.title = b, "draft", b["title"]
        p.topic = p.topic or b["fields"]["topic"][:120]
        p.research_status = p.research_status if p.research_status == "approved" else "none"


def make_research(pid: int, user: str, say) -> None:
    with session_scope() as db:
        p = db.get(StudioProject, pid)
        r = research.run(db, p, user, say)
        own = [f for f in (p.research or {}).get("facts", []) if f.get("origin") == "person"]
        p.research, p.research_status = {**r, "facts": r["facts"] + own}, "draft"
    say(f"{len(r['facts'])} facts found, each with its source sentence")


def make_story(pid: int, user: str, feedback: str = "", say=lambda m: None) -> None:
    with session_scope() as db:
        p = db.get(StudioProject, pid)
        if scenes_of(db, pid):
            snapshot(db, p, "Before a new story", user)
            db.commit()
        d = ai.story(db, p, user, feedback, say)
        p.story, p.audio = d["story"], {**DEFAULT_AUDIO, **(p.audio or {}), "music": (p.audio or {}).get("music") or d["music_mood"]}
        replace_scenes(db, p, d["scenes"])


def rewrite_scene(scene_id: int, instruction: str, user: str) -> None:
    with session_scope() as db:
        s = db.get(StudioScene, scene_id)
        p, rows = db.get(StudioProject, s.project_id), scenes_of(db, s.project_id)
        snapshot(db, p, f"Before rewriting scene {s.position + 1}", user)
        db.commit()
        new = ai.one_scene(p, [scene_dict(x) for x in rows], rows.index(s), instruction, user)
        for k, v in new.items():
            setattr(s, k, v)
        s.voice_id, s.warnings, s.error = None, research.warnings(p, new), ""  # the old voice says the old words


# ------------------------------------------------------------------ pictures
def prompt_for(p: StudioProject, s: StudioScene) -> str:
    """Scene prompt plus the shared look, so people, places and period stay the same from scene to scene."""
    c, cont = p.config, (p.story or {}).get("continuity", {})
    parts = [s.image_prompt or s.visual, f"Characters: {s.characters}." if s.characters else "", f"Setting: {s.environment}." if s.environment else "", f"Lighting: {s.lighting}." if s.lighting else "",
             f"Style: {catalog.STYLES[c['style']][1]}{'; ' + c['custom_style'] if c.get('custom_style') else ''}."]
    keep = "; ".join(f"{k}: {cont[k]}" for k in ("characters", "locations", "period", "treatment") if cont.get(k))
    if keep:
        parts.append(f"Keep consistent with the other scenes. {keep}.")
    if p.format in ("carousel", "story"):
        parts.append("Leave a large calm area for text.")
    return " ".join(x for x in parts if x) + " " + images.NO_TEXT


def reference_bytes(db: Session, ids: list[int]) -> list[bytes]:
    out = []
    for i in ids:
        m = db.get(StudioMedia, i)
        if m and m.kind == "image" and m.meta.get("role") != "logo":
            img = cv2.imread(str(storage.local_path(m.key)), cv2.IMREAD_COLOR)
            k = min(1.0, 1536 / max(img.shape[:2]))
            out.append(cv2.imencode(".jpg", cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes())
    return out[:5]


def paid_image(prompt: str, aspect: str, resolution: str, refs: list[bytes], pid: int | None, user: str):
    """One picture, tried twice when the provider is briefly unavailable; every attempt is recorded."""
    usage.check_budget()
    label = images.engine_label()
    for attempt in (1, 2):
        try:
            img, usd = images.create(prompt, aspect, resolution, refs or None)
        except images.ImageError as e:
            usage.record("image", label, pid, user, error=str(e))
            if attempt == 1 and any(x in str(e) for x in ("unavailable", "too long", "HTTP 5")):
                time.sleep(4)
                continue
            raise
        usage.record("image", label, pid, user, estimate=usage.image_price(), actual=usd)
        return img, usd
    raise AssertionError


def make_images(pid: int, user: str, say, only: list[int] | None = None, missing: bool = True) -> int:
    """Scene pictures. A refused scene is marked and the rest continue; an account problem stops at once."""
    with session_scope() as db:
        p = db.get(StudioProject, pid)
        todo = [(s.id, s.position, prompt_for(p, s)) for s in scenes_of(db, pid) if (s.id in only if only else not (missing and s.image_id))]
        refs, aspect, res = reference_bytes(db, p.config.get("references") or []), p.config["aspect"], p.config["resolution"]
    done = 0
    for n, (sid, pos, prompt) in enumerate(todo, 1):
        say(f"picture {n} of {len(todo)}")
        try:
            img, usd = paid_image(prompt, aspect, res, refs, pid, user)
        except images.ImageRefused as e:
            with session_scope() as db:
                db.get(StudioScene, sid).error = f"Picture: {e}"
            continue
        with session_scope() as db:
            s = db.get(StudioScene, sid)
            if s is None:
                continue
            m = files.save_image(db, img, origin="generated", project_id=pid, scene_id=sid, provider=images.engine_label(), prompt=prompt, created_by=user, name=f"Scene {pos + 1}")
            s.image_id, s.clip_id, s.error = m.id, None, ""  # an old clip would show the old picture
        done += 1
    if todo and not done:
        raise Problem("No picture could be made. The reason is shown on each scene.")
    return done


def clip_seconds(s: StudioScene, voice: float | None) -> int:
    return min(get_settings().xai_video_max_duration_seconds, math.ceil(max(s.duration, (voice or 0) + 0.35) + render.FADE))


def make_clips(pid: int, user: str, say, only: list[int] | None = None) -> int:
    """Real generated video from each scene's picture. Scenes without a clip keep a camera move and are labelled so."""
    if not xai_video.enabled():
        raise Problem("AI video is off. Set VIDEO_PROVIDER=xai on the server, or keep the camera moves.")
    with session_scope() as db:
        p = db.get(StudioProject, pid)
        todo = []
        for s in scenes_of(db, pid):
            if (s.id in only) if only else (s.image_id and not s.clip_id):
                img, voice = db.get(StudioMedia, s.image_id) if s.image_id else None, db.get(StudioMedia, s.voice_id) if s.voice_id else None
                if img is None:
                    raise Problem(f"Scene {s.position + 1} needs a picture first")
                todo.append((s.id, s.position, s.video_prompt or s.visual, str(storage.local_path(img.key)), clip_seconds(s, voice.duration if voice else None), img.id))
        aspect = p.config["aspect"]
    size, shape = images.ASPECTS[aspect], "3:4" if aspect == "4:5" else aspect
    done = 0
    for n, (sid, pos, prompt, path, secs, image_id) in enumerate(todo, 1):
        say(f"video clip {n} of {len(todo)}, {secs} seconds")
        usage.check_budget()
        key = files.new_key("mp4")
        try:
            got = xai_video.animate(prompt, path, storage.local_path(key), secs, aspect=shape, size=size if aspect != "4:5" else (1080, 1440))
        except xai_video.VideoGenerationError as e:
            usage.record("video", xai_video.engine_label(), pid, user, units=secs, unit="second", error=str(e))
            with session_scope() as db:
                db.get(StudioScene, sid).error = f"Video: {e}"
            if e.__cause__ is not None and xai.is_account_error(e.__cause__):
                raise Problem(str(e)) from e
            continue
        usage.record("video", xai_video.engine_label(), pid, user, units=secs, unit="second", estimate=usage.clip_price(secs), actual=got.cost_usd)
        storage.put(key)
        info = files.probe(storage.local_path(key))
        with session_scope() as db:
            s = db.get(StudioScene, sid)
            if s is None:
                continue
            m = StudioMedia(kind="video", origin="generated", key=key, mime="video/mp4", project_id=pid, scene_id=sid, provider=xai_video.engine_label(), prompt=prompt, duration=info["duration"], parent_id=image_id,
                            width=info["video"]["width"], height=info["video"]["height"], size=storage.local_path(key).stat().st_size, created_by=user, name=f"Scene {pos + 1} clip")
            db.add(m)
            db.flush()
            s.clip_id, s.error = m.id, ""
        done += 1
    if todo and not done:
        raise Problem("No clip could be made. The reason is shown on each scene.")
    return done


def say_as(text: str, rules: list[dict]) -> str:
    for r in rules or []:
        if r.get("word") and r.get("say"):
            text = re.sub(rf"(?<!\w){re.escape(r['word'])}(?!\w)", lambda _m, r=r: r["say"], text, flags=re.I)
    return text


def make_voices(pid: int, user: str, say, only: list[int] | None = None) -> int:
    engine = tts.engine_label()
    if engine == "none":
        raise Problem("Connect a voice provider (ElevenLabs), or upload your own narration.")
    with session_scope() as db:
        p = db.get(StudioProject, pid)
        a, language = {**DEFAULT_AUDIO, **(p.audio or {})}, p.config["language"]
        todo = [(s.id, s.position, say_as(s.narration, a["pronunciation"])) for s in scenes_of(db, pid) if s.narration.strip() and (s.id in only if only else not s.voice_id)]
    for n, (sid, pos, text) in enumerate(todo, 1):
        say(f"voice {n} of {len(todo)}")
        usage.check_budget()
        try:
            data = tts.synthesize(text, language=language, voice=a["voice"], speed=a["speed"], emotion=a["emotion"])
        except (tts.TTSError, OSError) as e:
            usage.record("voice", engine, pid, user, units=len(text), unit="character", error=str(e))
            raise Problem(str(e)) from e
        usage.record("voice", engine, pid, user, units=len(text), unit="character", estimate=usage.voice_price(len(text)))
        key = files.new_key("mp3")
        storage.local_path(key).write_bytes(data)
        storage.put(key)
        with session_scope() as db:
            s = db.get(StudioScene, sid)
            if s is None:
                continue
            m = StudioMedia(kind="audio", origin="generated", key=key, mime="audio/mpeg", project_id=pid, scene_id=sid, provider=engine, prompt=text, duration=files.probe(storage.local_path(key))["duration"], size=len(data),
                            created_by=user, name=f"Scene {pos + 1} voice", meta={"voice": a["voice_name"] or a["voice"], "speed": a["speed"], "emotion": a["emotion"]})
            db.add(m)
            db.flush()
            s.voice_id = m.id
    return len(todo)


# ------------------------------------------------------------------ assembly
def note_for(p: StudioProject, m: StudioMedia | None) -> str:
    """On-screen honesty: photo credits always; an AI label on generated visuals unless switched off."""
    if m is None:
        return ""
    if m.origin == "archive":
        return f"Photo: {m.meta.get('author', '')}, {m.meta.get('license', '')}"
    return "AI-generated visual" if m.origin == "generated" and p.config.get("ai_label", True) else ""


def make_video(pid: int, user: str, say) -> int:
    with session_scope() as db:
        p = db.get(StudioProject, pid)
        rows, a = scenes_of(db, pid), {**DEFAULT_AUDIO, **(p.audio or {})}
        if not rows:
            raise Problem("Add at least one scene first")
        lacking = [str(s.position + 1) for s in rows if not s.image_id and not s.clip_id]
        if lacking:
            raise Problem(f"These scenes have no picture or clip yet: {', '.join(lacking)}")
        own = db.get(StudioMedia, a["narration_id"]) if a["narration_id"] else None
        items = []
        for s in rows:
            img, clip, voice = (db.get(StudioMedia, i) if i else None for i in (s.image_id, s.clip_id, s.voice_id))
            items.append((scene_dict(s) | {"voice_seconds": voice.duration if voice and not own else None}, img, clip, voice if not own else None))
        spans = render.timeline([x[0] for x in items])
        shots, voices, caps = [], [], []
        for (d, img, clip, voice), (t0, t1) in zip(items, spans):
            spoken = voice.duration if voice else t1 - t0 - 0.3
            lines = render.captions(d["narration"], t0 + 0.12, spoken) if a["subtitles"] and d["narration"].strip() else []
            caps += lines
            if voice:
                voices.append((t0 + 0.12, str(storage.local_path(voice.key))))
            still = str(storage.local_path(img.key)) if img and not clip else None
            shots.append(render.Shot(t0, t1, image=still, clip=str(storage.local_path(clip.key)) if clip else None, camera=d["camera"], transition=d["transition"], text=d["on_screen_text"], text_position=d["text_position"],
                                     captions=lines, note=note_for(p, clip or img), chapter=d["chapter"]))
        if own:
            voices = [(0.0, str(storage.local_path(own.key)))]
        music = db.get(Asset, a["music_id"]) if a["music_id"] else None
        look, title = look_of(db, p), p.title
        music_file = str(storage.local_path(music.key)) if music else None
        credits = sorted({archive.credit(m.meta) for _, m, c, _ in items if m and not c and m.origin == "archive"})
        snapshot_label = f"Video made {time.strftime('%d %b %H:%M')}"
    key = files.new_key("mp4")
    out = storage.local_path(key)
    say("waiting for a free slot")
    with render.one_at_a_time():
        cover = render.render_any(shots, look, voices, str(out), music=a["music"], music_file=music_file, music_volume=a["music_volume"], voice_volume=a["voice_volume"], progress=lambda pct: say(f"assembling the video: {pct}%"))
        checks = render.check(str(out), look.size, round(spans[-1][1] * render.FPS) / render.FPS)
    chapters = [{"at": round(s.start, 1), "title": s.chapter} for i, s in enumerate(shots) if s.chapter and (i == 0 or s.chapter != shots[i - 1].chapter)]
    bad = [k for k, ok in checks.items() if not ok and k != "no_black_frames"]
    if bad:
        raise RuntimeError(f"The finished video failed these checks: {', '.join(bad)}")
    cover_key = files.new_key("jpg")
    Path(cover).rename(storage.local_path(cover_key))
    storage.put(key), storage.put(cover_key)
    with session_scope() as db:
        p = db.get(StudioProject, pid)
        m = StudioMedia(kind="render", origin="render", key=key, mime="video/mp4", project_id=pid, width=look.size[0], height=look.size[1], duration=spans[-1][1], size=out.stat().st_size, created_by=user, name=title,
                        meta={"cover_key": cover_key, "checks": checks, "srt": render.srt(caps), "chapters": chapters, "credits": credits, "clips": sum(1 for s in shots if s.clip), "stills": sum(1 for s in shots if not s.clip)})
        db.add(m)
        db.flush()
        p.render_id = m.id
        snapshot(db, p, snapshot_label, user)
        return m.id


def slide(db: Session, p: StudioProject, s: StudioScene, look: render.Look):
    img = db.get(StudioMedia, s.image_id) if s.image_id else None
    if img is None:
        raise Problem(f"Slide {s.position + 1} has no picture yet")
    src = cv2.imread(str(storage.local_path(img.key)), cv2.IMREAD_COLOR)
    layers = [{"text": s.on_screen_text, "size": "large", "position": s.text_position}, {"text": s.narration, "size": "small", "position": s.text_position}]
    return render.compose(src, look.size, layers, look, note_for(p, img))


def export_slides(pid: int, user: str, say) -> int:
    """Finished slides with typeset text, as one ZIP and as separate pictures."""
    with session_scope() as db:
        count = len(scenes_of(db, pid))
    if not count:
        raise Problem("Add at least one slide first")
    say(f"setting the text on {count} slides")
    with session_scope() as db:
        p = db.get(StudioProject, pid)
        look, ids, credits, buf = look_of(db, p), [], [], io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
            for i, s in enumerate(scenes_of(db, pid), 1):
                m = files.save_image(db, slide(db, p, s, look), origin="composed", project_id=pid, scene_id=s.id, created_by=user, name=f"Slide {i}", parent_id=s.image_id)
                ids.append(m.id)
                z.write(storage.local_path(m.key), f"slide_{i:02d}.jpg")
                src = db.get(StudioMedia, s.image_id)
                if src.origin == "archive":
                    credits.append(archive.credit(src.meta))
            text = "\n\n".join(x for x in [p.story.get("caption", ""), " ".join(p.story.get("hashtags", [])), "Photo credits: " + "; ".join(credits) if credits else ""] if x)
            z.writestr("caption.txt", text)
        key = files.new_key("zip")
        storage.local_path(key).write_bytes(buf.getvalue())
        storage.put(key)
        m = StudioMedia(kind="export", origin="render", key=key, mime="application/zip", project_id=pid, size=len(buf.getvalue()), created_by=user, name=f"{p.title} slides", meta={"slides": ids, "credits": credits})
        db.add(m)
        db.flush()
        p.render_id = m.id
        return m.id


# ------------------------------------------------------------------ image studio
def image_prompt(prompt: str, o: dict) -> str:
    bits = [prompt.strip(), f"Style: {catalog.STYLES[o['style']][1]}{'; ' + o['custom_style'] if o.get('custom_style') else ''}."]
    bits += [f"{n}: {o[k]}." for n, k in (("Lighting", "lighting"), ("Colour palette", "palette"), ("Composition", "composition")) if o.get(k)]
    return " ".join(bits) + " " + images.NO_TEXT


def generate_images(pid: int | None, prompt: str, o: dict, user: str, say, edit_of: int | None = None) -> list[int]:
    """1 to 4 pictures from a request, or an edit of one picture."""
    with session_scope() as db:
        refs = reference_bytes(db, [edit_of] if edit_of else o.get("references") or [])
    full = f"Edit this picture: {prompt.strip()} Keep everything else the same. {images.NO_TEXT}" if edit_of else image_prompt(prompt, o)
    ids, last = [], None
    for n in range(o["count"]):
        say(f"picture {n + 1} of {o['count']}")
        try:
            img, _ = paid_image(full + (f" Variation {n + 1}: a clearly different framing." if n and not edit_of else ""), o["aspect"], o["resolution"], refs, pid, user)
        except images.ImageRefused as e:
            last = e
            continue
        with session_scope() as db:
            m = files.save_image(db, img, origin="generated", project_id=pid, provider=images.engine_label(), prompt=prompt, parent_id=edit_of, created_by=user, name=prompt[:80], meta={"options": o})
            ids.append(m.id)
    if not ids:
        raise Problem(str(last or "No picture could be made"))
    return ids


# ------------------------------------------------------------------ approval and publishing
def send_to_approval(db: Session, p: StudioProject, caption: str, hashtags: list[str], user: str) -> Reel:
    """Hand the finished vertical video to the existing approval queue, calendar and Instagram publishing."""
    m = db.get(StudioMedia, p.render_id) if p.render_id else None
    if m is None or m.kind != "render":
        raise Problem("Make the video first")
    if p.config["aspect"] != "9:16":
        raise Problem("Instagram Reels need the vertical 9:16 shape. Duplicate the project and change its shape.")
    if not 3 <= (m.duration or 0) <= 180:
        raise Problem("Instagram Reels must be 3 to 180 seconds long")
    credits = m.meta.get("credits") or []
    full = caption.strip() + ("\n\nPhotos: " + "; ".join(credits) if credits else "")
    if len(full) + len(" ".join(hashtags)) > 2200 or len(hashtags) > 30:
        raise Problem("The caption, credits and hashtags are longer than Instagram's 2,200 characters or 30 hashtags")
    ser = db.scalar(select(Series).where(Series.code == "ST"))
    if ser is None:
        ser = Series(code="ST", title="Studio projects", theme="Videos made in the universal studio", categories=[], color="#8b5cf6")
        db.add(ser)
        db.flush()
    old = db.get(Reel, p.reel_id) if p.reel_id else None
    if old and old.status in (ReelStatus.pending_approval.value, ReelStatus.rejected.value):
        reel = old
    else:
        n = (db.scalar(select(func.max(Episode.number)).where(Episode.series_id == ser.id)) or 0) + 1
        ep = Episode(series_id=ser.id, number=n, title=p.title, brief=f"Studio project {p.id}", categories=[], fact_ids=[], language=p.config["language"])
        db.add(ep)
        db.flush()
        reel = Reel(episode_id=ep.id)
        db.add(reel)
        db.flush()
    v = int((reel.render_meta or {}).get("version", 0)) + 1
    reel.video_key, reel.cover_key = f"reels/{reel.id}/reel_v{v}.mp4", f"reels/{reel.id}/cover_v{v}.jpg"  # Instagram downloads these, so they leave the private area
    storage.put(reel.video_key, storage.local_path(m.key))
    storage.put(reel.cover_key, storage.local_path(m.meta["cover_key"]))
    reel.title, reel.caption, reel.hashtags, reel.duration_s, reel.status, reel.error = p.title, full, hashtags, m.duration, ReelStatus.pending_approval.value, ""
    reel.render_meta = {"version": v, "studio_project": p.id, "spec_check": m.meta["checks"] | {"vertical_1080x1920": [m.width, m.height] == [1080, 1920]}, "music": p.audio.get("music", ""), "engines": {"images": [], "voice": tts.engine_label()}}
    p.reel_id = reel.id
    db.flush()
    return reel


def temp_voice(text: str, a: dict, language: str, user: str, pid: int | None) -> bytes:
    usage.check_budget()
    engine = tts.engine_label()
    if engine == "none":
        raise Problem("Connect a voice provider (ElevenLabs) to preview voices.")
    try:
        data = tts.synthesize(say_as(text, a.get("pronunciation") or []), language=language, voice=a.get("voice", ""), speed=a.get("speed", 1.0), emotion=a.get("emotion", ""))
    except tts.TTSError as e:
        usage.record("voice", engine, pid, user, units=len(text), unit="character", error=str(e))
        raise Problem(str(e)) from e
    usage.record("voice", engine, pid, user, units=len(text), unit="character", estimate=usage.voice_price(len(text)))
    return data

