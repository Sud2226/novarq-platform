"""Private media: random names, signed expiring links, and uploads that are decoded and rewritten before use."""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import re
import secrets
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import storage
from ..config import get_settings
from .models import BrandProfile, StudioMedia, StudioProject, StudioScene, StudioVersion

PREFIX = "private/studio"  # never served from /media
LIMITS = {"image": 20, "video": 150, "audio": 50, "document": 10}  # MB
LINK_SECONDS = 12 * 3600
MAX_PIXELS = 50_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class UploadError(ValueError):
    pass


def new_key(ext: str) -> str:
    return f"{PREFIX}/{secrets.token_hex(2)}/{secrets.token_urlsafe(18)}.{ext}"


def _sign(media_id: int, exp: int) -> str:
    s = get_settings()
    secret = s.app_secret_key or s.studio_api_token or "development-only"
    return hmac.new(secret.encode(), f"studio-media:{media_id}:{exp}".encode(), hashlib.sha256).hexdigest()[:40]


def link(media_id: int | None, download: bool = False) -> str:
    if not media_id:
        return ""
    exp = (int(time.time()) // 3600 + 1) * 3600 + LINK_SECONDS  # same link for an hour, so browsers can cache it
    s = get_settings()
    # On the platform the app answers on several domains and each has its own sign-in, so the link stays on the one in use.
    base = s.app_base_path.rstrip("/") if s.platform_app else s.api_public_url.rstrip("/")
    return f"{base}/api/studio/files/{media_id}?exp={exp}&sig={_sign(media_id, exp)}{'&download=1' if download else ''}"


def valid(media_id: int, exp: int, sig: str) -> bool:
    return exp > time.time() and hmac.compare_digest(_sign(media_id, exp), sig)


def probe(path: Path) -> dict:
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_streams", "-show_format", "-of", "json", str(path)], check=True, capture_output=True, text=True, timeout=60).stdout
        d = json.loads(out)
    except (subprocess.SubprocessError, ValueError) as e:
        raise UploadError("This file couldn't be read") from e
    v = next((s for s in d.get("streams", []) if s["codec_type"] == "video" and s.get("disposition", {}).get("attached_pic") != 1), None)
    a = next((s for s in d.get("streams", []) if s["codec_type"] == "audio"), None)
    return {"duration": float(d.get("format", {}).get("duration") or 0), "video": v, "audio": a, "format": d.get("format", {}).get("format_name", "")}


def save_image(db: Session, img: np.ndarray, *, origin: str, **fields) -> StudioMedia:
    key = new_key("jpg")
    path = storage.local_path(key)
    if not cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, 94]):
        raise UploadError("The picture couldn't be saved")
    storage.put(key)
    m = StudioMedia(kind="image", origin=origin, key=key, mime="image/jpeg", width=img.shape[1], height=img.shape[0], size=path.stat().st_size, **fields)
    db.add(m)
    db.flush()
    return m


def _document_text(data: bytes, name: str) -> str:
    if data[:5] == b"%PDF-":
        from pypdf import PdfReader
        from pypdf.errors import PyPdfError

        try:
            r = PdfReader(io.BytesIO(data))
            if r.is_encrypted:
                raise UploadError("This PDF is password protected")
            return "\n".join((p.extract_text() or "") for p in r.pages[:60])
        except (PyPdfError, ValueError, KeyError) as e:
            raise UploadError("This PDF couldn't be read") from e
    if data[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                info = z.getinfo("word/document.xml")
                if info.file_size > 20_000_000:
                    raise UploadError("This document is too large")
                xml = z.read(info).decode("utf-8", "ignore")
        except (KeyError, zipfile.BadZipFile) as e:
            raise UploadError("Use a PDF, Word (.docx), text or Markdown file") from e
        import html

        return html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"</w:p>", "\n", xml)))
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise UploadError("Use a PDF, Word (.docx), text or Markdown file") from e
    if "\x00" in text:
        raise UploadError("Use a PDF, Word (.docx), text or Markdown file")
    return text


def guess(data: bytes, name: str) -> str:
    head, ext = data[:16], name.rsplit(".", 1)[-1].lower()
    if head[:3] == b"\xff\xd8\xff" or head[:8] == b"\x89PNG\r\n\x1a\n" or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"):
        return "image"
    if head[:3] == b"ID3" or head[:4] in (b"OggS", b"fLaC") or (head[:4] == b"RIFF" and head[8:12] == b"WAVE") or (head[4:8] == b"ftyp" and ext in ("m4a", "aac")) or (head[0:1] == b"\xff" and len(head) > 1 and head[1] & 0xE0 == 0xE0):
        return "audio"
    if head[4:8] == b"ftyp" or head[:4] == b"\x1aE\xdf\xa3":
        return "video"
    return "document"


def _convert(data: bytes, args: list[str], ext: str) -> str:
    key = new_key(ext)
    with tempfile.NamedTemporaryFile(suffix=".bin") as f:
        f.write(data)
        f.flush()
        try:
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-protocol_whitelist", "file", "-i", f.name, *args, str(storage.local_path(key))], check=True, capture_output=True, timeout=600)
        except subprocess.SubprocessError as e:
            storage.local_path(key).unlink(missing_ok=True)
            raise UploadError("This file couldn't be converted. Try MP4 or MP3.") from e
    return key


def ingest(db: Session, data: bytes, name: str, *, role: str, user: str, project_id: int | None = None, scene_id: int | None = None) -> StudioMedia:
    """Check by content, not by name; decode and write a clean copy, which drops hidden data such as location."""
    if not data:
        raise UploadError("This file is empty")
    kind, name = guess(data, name), re.sub(r"[^\w .()-]", "", name)[:160] or "file"
    if len(data) > LIMITS[kind] * 1_000_000:
        raise UploadError(f"This {kind} is larger than {LIMITS[kind]} MB")
    common = {"name": name, "created_by": user, "project_id": project_id, "scene_id": scene_id, "meta": {"role": role}}
    if kind == "image":
        try:
            im = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
            im.load()
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as e:
            raise UploadError("This picture couldn't be read") from e
        im.thumbnail((4096, 4096))
        if role == "logo":  # keeps transparency
            key = new_key("png")
            im.convert("RGBA").save(storage.local_path(key), "PNG")
            storage.put(key)
            m = StudioMedia(kind="image", origin="uploaded", key=key, mime="image/png", width=im.width, height=im.height, size=storage.local_path(key).stat().st_size, **common)
            db.add(m)
            db.flush()
            return m
        flat = Image.new("RGB", im.size, (255, 255, 255))
        rgba = im.convert("RGBA")
        flat.paste(rgba, mask=rgba.split()[3])
        return save_image(db, cv2.cvtColor(np.asarray(flat), cv2.COLOR_RGB2BGR), origin="uploaded", **common)
    if kind == "document":
        text = _document_text(data, name).strip()
        if len(text) < 5:
            raise UploadError("No readable text was found in this document")
        key = new_key("txt")
        storage.local_path(key).write_text(text[:200_000], encoding="utf-8")
        storage.put(key)
        m = StudioMedia(kind="document", origin="uploaded", key=key, mime="text/plain; charset=utf-8", size=len(text), **{**common, "meta": {"role": role, "text": text[:30_000]}})
    elif kind == "video":
        key = _convert(data, ["-t", "180", "-vf", "scale='min(1920,iw)':'min(1920,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,fps=30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                              "-pix_fmt", "yuv420p", "-c:a", "aac", "-map_metadata", "-1", "-movflags", "+faststart"], "mp4")
        p = probe(storage.local_path(key))
        if not p["video"]:
            storage.local_path(key).unlink(missing_ok=True)
            raise UploadError("There is no picture in this video")
        storage.put(key)
        m = StudioMedia(kind="video", origin="uploaded", key=key, mime="video/mp4", width=p["video"]["width"], height=p["video"]["height"], duration=p["duration"], size=storage.local_path(key).stat().st_size, **common)
    else:
        key = _convert(data, ["-t", "2400", "-vn", "-ac", "2", "-ar", "48000", "-b:a", "192k", "-map_metadata", "-1"], "mp3")
        storage.put(key)
        m = StudioMedia(kind="audio", origin="uploaded", key=key, mime="audio/mpeg", duration=probe(storage.local_path(key))["duration"], size=storage.local_path(key).stat().st_size, **common)
    db.add(m)
    db.flush()
    return m


def in_use(db: Session, media_id: int, without_project: int | None = None) -> bool:
    q = select(StudioScene.id).where(or_(StudioScene.image_id == media_id, StudioScene.clip_id == media_id, StudioScene.voice_id == media_id))
    if without_project:
        q = q.where(StudioScene.project_id != without_project)
    if db.scalar(q.limit(1)) or db.scalar(select(BrandProfile.id).where(BrandProfile.logo_id == media_id).limit(1)):
        return True
    others = select(StudioProject).where(StudioProject.id != (without_project or 0))
    if any(media_id in ((p.audio or {}).get("music_id"), (p.audio or {}).get("narration_id"), p.render_id) or media_id in ((p.config or {}).get("references") or []) for p in db.scalars(others).all()):
        return True
    from ..social.models import Publication, PublicationTarget

    if any(media_id == p.cover_id or media_id in p.media for p in db.scalars(select(Publication)).all()) or any(media_id in (t.media_override or []) or media_id == t.fields.get("cover_id") for t in db.scalars(select(PublicationTarget)).all()):
        return True
    return any(media_id in (s.get("image_id"), s.get("clip_id"), s.get("voice_id")) for v in db.scalars(select(StudioVersion).where(StudioVersion.project_id != (without_project or 0))).all() for s in v.snapshot.get("scenes", []))


def remove(db: Session, m: StudioMedia) -> None:
    storage.local_path(m.key).unlink(missing_ok=True)
    if get_settings().s3_bucket:
        storage._s3().delete_object(Bucket=get_settings().s3_bucket, Key=m.key)
    db.delete(m)
