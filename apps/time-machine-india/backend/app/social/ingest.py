"""Large uploads in pieces, and versions of a file in another shape."""
from __future__ import annotations

import json
import re
import secrets
import shutil
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np

from .. import storage
from ..config import get_settings
from ..db import session_scope
from ..services.providers.images import ASPECTS
from ..studio import files
from ..studio.models import StudioMedia

PIECE = 16 * 1024 * 1024
ROOT = "private/uploads"


class UploadProblem(ValueError):
    pass


def _dir(uid: str) -> Path:
    if not re.fullmatch(r"[\w-]{20,40}", uid):
        raise UploadProblem("Unknown upload")
    return storage.media_root() / ROOT / uid


def start(name: str, size: int, owner: str) -> str:
    if not 0 < size <= get_settings().social_max_upload_mb * 1_000_000:
        raise UploadProblem(f"Files can be up to {get_settings().social_max_upload_mb:,} MB")
    if shutil.disk_usage(storage.media_root()).free < size * 2.5 + 2_000_000_000:
        raise UploadProblem("The server doesn't have enough free disk space for this file")
    uid = secrets.token_urlsafe(18)
    d = _dir(uid)
    d.mkdir(parents=True)
    (d / "info.json").write_text(json.dumps({"name": re.sub(r"[^\w .()-]", "", name)[:160] or "video", "size": size, "owner": owner}))
    (d / "data").touch()
    return uid


def info(uid: str, owner: str) -> dict:
    d = _dir(uid)
    if not (d / "info.json").exists():
        raise UploadProblem("This upload expired. Start again.")
    i = json.loads((d / "info.json").read_text())
    if i["owner"] != owner:
        raise UploadProblem("Unknown upload")
    return {**i, "received": (d / "data").stat().st_size}


def piece(uid: str, owner: str, offset: int, data: bytes) -> int:
    i = info(uid, owner)
    if offset != i["received"]:
        return i["received"]  # the browser continues from here
    if len(data) > PIECE or offset + len(data) > i["size"]:
        raise UploadProblem("Too much data")
    with open(_dir(uid) / "data", "ab") as f:
        f.write(data)
    return offset + len(data)


def clean(hours: int = 24) -> None:
    root = storage.media_root() / ROOT
    for d in root.iterdir() if root.is_dir() else []:
        if time.time() - d.stat().st_mtime > hours * 3600:
            shutil.rmtree(d, ignore_errors=True)


def _ffmpeg(args: list[str], timeout: int = 3 * 3600) -> None:
    try:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-protocol_whitelist", "file", *args], check=True, capture_output=True, timeout=timeout)
    except subprocess.SubprocessError as e:
        raise UploadProblem("This video couldn't be converted. Try an MP4 file.") from e


def finish(uid: str, owner: str, user: str, say=lambda m: None) -> int:
    """Check the video and store a clean MP4. A good H.264 file is only repacked, which keeps its quality."""
    i, src = info(uid, owner), _dir(uid) / "data"
    if i["received"] != i["size"]:
        raise UploadProblem("The upload isn't complete")
    try:
        p = files.probe(src)
    except files.UploadError as e:
        shutil.rmtree(_dir(uid), ignore_errors=True)
        raise UploadProblem("This isn't a video that can be read") from e
    if not p["video"] or p["duration"] < 1:
        shutil.rmtree(_dir(uid), ignore_errors=True)
        raise UploadProblem("There is no video in this file")
    v, a = p["video"], p["audio"] or {}
    key = files.new_key("mp4")
    good = v.get("codec_name") == "h264" and v.get("pix_fmt") == "yuv420p" and a.get("codec_name", "aac") == "aac" and not v.get("side_data_list")
    say("repacking the video" if good else "converting the video")
    how = ["-c", "copy"] if good else ["-vf", "scale='min(1920,iw)':'min(1920,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    _ffmpeg(["-i", str(src), "-map", "0:v:0", "-map", "0:a:0?", *how, "-map_metadata", "-1", "-movflags", "+faststart", str(storage.local_path(key))])
    shutil.rmtree(_dir(uid), ignore_errors=True)
    storage.put(key)
    out = files.probe(storage.local_path(key))
    cap = cv2.VideoCapture(str(storage.local_path(key)))
    cap.set(cv2.CAP_PROP_POS_MSEC, min(1500, out["duration"] * 400))
    ok, frame = cap.read()
    cap.release()
    with session_scope() as db:
        m = StudioMedia(kind="video", origin="uploaded", key=key, mime="video/mp4", name=i["name"], width=out["video"]["width"], height=out["video"]["height"], duration=out["duration"], size=storage.local_path(key).stat().st_size, created_by=user, meta={"role": "publish"})
        db.add(m)
        db.flush()
        if ok:
            c = files.save_image(db, frame, origin="render", name=f"{i['name']} cover"[:200], created_by=user)
            m.meta = {**m.meta, "cover_media": c.id}
        return m.id


def fit_image(img: np.ndarray, aspect: str) -> np.ndarray:
    """The whole picture on a soft, blurred copy of itself. Nothing is cut off or stretched."""
    w, h = ASPECTS[aspect]
    ih, iw = img.shape[:2]
    k, c = min(w / iw, h / ih), max(w / iw, h / ih)
    small = cv2.resize(img, (max(1, round(iw * c / 8)), max(1, round(ih * c / 8))), interpolation=cv2.INTER_AREA)
    y, x = (small.shape[0] - h // 8) // 2, (small.shape[1] - w // 8) // 2
    back = cv2.GaussianBlur(small[y:y + h // 8 + 1, x:x + w // 8 + 1], (0, 0), 6)
    out = cv2.convertScaleAbs(cv2.resize(back, (w, h), interpolation=cv2.INTER_CUBIC), alpha=0.62)
    front = cv2.resize(img, (round(iw * k), round(ih * k)), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    fy, fx = (h - front.shape[0]) // 2, (w - front.shape[1]) // 2
    out[fy:fy + front.shape[0], fx:fx + front.shape[1]] = front
    return out


def fit(ids: list[int], aspect: str, user: str, say=lambda m: None) -> list[int]:
    """New files in another shape; the originals stay as they are."""
    out = []
    w, h = ASPECTS[aspect]
    for n, i in enumerate(ids, 1):
        say(f"making the {aspect} version" + (f", {n} of {len(ids)}" if len(ids) > 1 else ""))
        with session_scope() as db:
            m = db.get(StudioMedia, i)
            path, kind, common = storage.local_path(m.key), m.kind, {"project_id": m.project_id, "parent_id": m.id, "name": f"{m.name} {aspect.replace(':', 'x')}"[:200], "created_by": user}
            meta = {k: v for k, v in (m.meta or {}).items() if k in ("license", "author", "page", "chapters")}
        if kind == "image":
            img = fit_image(cv2.imread(str(path), cv2.IMREAD_COLOR), aspect)
            with session_scope() as db:
                out.append(files.save_image(db, img, origin="composed", meta=meta, **common).id)
            continue
        key = files.new_key("mp4")
        graph = (f"[0:v]split[a][b];[a]scale={w // 8}:{h // 8}:force_original_aspect_ratio=increase,crop={w // 8}:{h // 8},gblur=sigma=6,scale={w}:{h},eq=brightness=-0.12[bg];"
                 f"[b]scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,format=yuv420p[v]")
        _ffmpeg(["-i", str(path), "-filter_complex", graph, "-map", "[v]", "-map", "0:a:0?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-c:a", "copy", "-movflags", "+faststart", str(storage.local_path(key))])
        storage.put(key)
        info_ = files.probe(storage.local_path(key))
        with session_scope() as db:
            v = StudioMedia(kind="video", origin="composed", key=key, mime="video/mp4", width=w, height=h, duration=info_["duration"], size=storage.local_path(key).stat().st_size, meta=meta, **common)
            db.add(v)
            db.flush()
            out.append(v.id)
    return out
