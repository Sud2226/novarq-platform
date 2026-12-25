"""Picture files for carousels, single posts and stories: scene art plus readable text (Latin or Devanagari)."""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image, ImageDraw

from .. import storage
from ..db import session_scope
from ..models import Asset
from ..services.providers import images
from ..services.render import AMBER, CREAM, font, wrap
from .models import ContentItem

SIZES = {"carousel": (1080, 1350), "image_post": (1080, 1350), "story": (1080, 1920)}
PALETTES = ["dusk", "teal", "plum", "golden", "monsoon", "night"]


def slides(fmt: str, body: dict) -> list[tuple[str, str, str]]:
    """(heading, text, picture prompt) per file."""
    if fmt == "carousel":
        return [(s.get("heading", ""), s.get("text", ""), s.get("visual", "")) for s in body.get("slides", [])][:10]
    if fmt == "image_post":
        return [(body.get("headline", ""), body.get("text", ""), body.get("visual", ""))]
    if fmt == "story":
        return [(f.get("text", ""), f.get("sticker_text", "") if f.get("sticker") not in (None, "", "none") else "", f.get("visual", "")) for f in body.get("frames", [])][:8]
    return []


def compose(bg: np.ndarray, size: tuple[int, int], heading: str, text: str) -> np.ndarray:
    w, h = size
    scale = max(w / bg.shape[1], h / bg.shape[0])
    big = cv2.resize(bg, (round(bg.shape[1] * scale), round(bg.shape[0] * scale)), interpolation=cv2.INTER_AREA)
    x, y = (big.shape[1] - w) // 2, (big.shape[0] - h) // 2
    canvas = Image.fromarray(cv2.cvtColor(big[y:y + h, x:x + w], cv2.COLOR_BGR2RGB)).convert("RGBA")
    size_h = 104
    while size_h > 52:
        fh = font("display", size_h, heading)
        lines = wrap(heading, fh, w - 160)
        if len(lines) <= 4 and all(fh.getlength(ln) <= w - 160 for ln in lines):
            break
        size_h -= 6
    ft = font("semibold", 42, text)
    body = wrap(text, ft, w - 160) if text else []
    lh, lt = int(size_h * 1.22), 60
    block = lh * len(lines) + (30 + lt * len(body) if body else 0)
    top = h - block - (330 if h == 1920 else 130)  # clear of Instagram's buttons on stories
    shade = Image.new("L", (1, h), 0)
    for i in range(h):
        shade.putpixel((0, i), int(max(0.0, min(1.0, (i - top + 260) / 260)) * 215))
    dark = Image.new("RGBA", (w, h), (12, 9, 22, 255))
    dark.putalpha(shade.resize((w, h)))
    canvas.alpha_composite(dark)
    d, yy = ImageDraw.Draw(canvas), top
    for ln in lines:
        d.text((80, yy), ln, font=fh, fill=CREAM + (255,))
        yy += lh
    yy += 30
    for ln in body:
        d.text((80, yy), ln, font=ft, fill=(255, 255, 255, 235))
        yy += lt
    d.text((80, 70 if h != 1920 else 260), "TIME MACHINE INDIA", font=font("display", 38), fill=AMBER + (255,))
    return cv2.cvtColor(np.asarray(canvas.convert("RGB")), cv2.COLOR_RGB2BGR)


def build(item_id: int, say=lambda m: None) -> list[int]:
    with session_scope() as db:
        item = db.get(ContentItem, item_id)
        if item is None or item.format not in SIZES:
            raise ValueError("Pictures can be made for carousels, single-image posts and stories")
        fmt, todo = item.format, slides(item.format, item.body)
    if not todo:
        raise ValueError("This draft has no slides")
    ids, costs = [], 0.0
    for i, (heading, text, visual) in enumerate(todo):
        img, engine, info = images.scene_image({"idx": i, "image_prompt": visual, "motif": "memory_card", "palette": PALETTES[i % len(PALETTES)]}, item_id * 100 + i, area="trends")
        costs += info.get("cost_usd", 0)
        if info.get("warning"):
            say(info["warning"])
        key = f"trends/{item_id}/{fmt}_{i + 1:02d}.jpg"
        path = storage.local_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(path), compose(img, SIZES[fmt], heading, text), [cv2.IMWRITE_JPEG_QUALITY, 92])
        storage.put(key)
        with session_scope() as db:
            a = Asset(kind="image", key=key, label=f"{fmt} {i + 1}", meta={"content_item": item_id, "engine": engine})
            db.add(a)
            db.flush()
            ids.append(a.id)
    with session_scope() as db:
        db.get(ContentItem, item_id).asset_ids = ids
    say(f"{len(ids)} picture(s) ready" + (f", cost ${costs:.2f}" if costs else ""))
    return ids
