"""Compositor: scene images + camera moves + transitions + typography -> 1080x1920 30fps MP4.

Encodes H.264 High / yuv420p / closed 15-frame GOP / AAC 48 kHz with the moov atom at the
front (Instagram Reels spec). Frames are composed in uint8 with OpenCV and piped to ffmpeg.
"""
from __future__ import annotations

import math
import re
import subprocess
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT_W, OUT_H, FPS = 1080, 1920, 30
TRANSITION = 0.36  # seconds a clip stays visible after its end, fading into the next
FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
AMBER = (255, 200, 97)
CREAM = (255, 244, 224)


# ------------------------------------------------------------------ fonts & type
DEVANAGARI = re.compile(r"[\u0900-\u097F]")
SCRIPTS = [(re.compile(r"[\u0B80-\u0BFF]"), "Tamil"), (re.compile(r"[\u0C00-\u0C7F]"), "Telugu"), (re.compile(r"[\u0980-\u09FF]"), "Bengali"), (re.compile(r"[\u0A80-\u0AFF]"), "Gujarati")]


def font(kind: str, size: int, text: str = "") -> ImageFont.FreeTypeFont:
    """`text` picks a font that has its letters: Hindi and Marathi need Devanagari."""
    for script, name in SCRIPTS:
        if script.search(text):
            f = ImageFont.truetype(str(FONT_DIR / f"NotoSans{name}.ttf"), size)
            f.set_variation_by_axes([600 if kind == "semibold" else 800, 100] if f.get_variation_axes()[0]["name"] in (b"Weight", "Weight") else [100, 600 if kind == "semibold" else 800])
            return f
    if DEVANAGARI.search(text):
        return ImageFont.truetype(str(FONT_DIR / f"Mukta-{'SemiBold' if kind == 'semibold' else 'ExtraBold'}.ttf"), size)
    if kind == "display":
        return ImageFont.truetype(str(FONT_DIR / "Anton-Regular.ttf"), size)
    if kind == "mono":
        return ImageFont.truetype(str(FONT_DIR / "AnonymousPro-Bold.ttf"), size)
    f = ImageFont.truetype(str(FONT_DIR / "Montserrat-Variable.ttf"), size)
    try:
        f.set_variation_by_axes([800 if kind == "heavy" else 600])
    except Exception:  # noqa: BLE001
        pass
    return f


def wrap(text: str, f: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if f.getlength(trial) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def to_bgra(img: Image.Image) -> np.ndarray:
    a = np.asarray(img.convert("RGBA"))
    return np.ascontiguousarray(a[:, :, [2, 1, 0, 3]])


def shadowed(layer: Image.Image, radius: int = 14, opacity: int = 150, offset=(0, 8)) -> Image.Image:
    alpha = layer.split()[3]
    sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    sh.putalpha(alpha.point(lambda v: v * opacity // 255).filter(ImageFilter.GaussianBlur(radius)))
    out = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    out.alpha_composite(sh, offset)
    out.alpha_composite(layer)
    return out


def headline_layer(text: str, kicker: str = "", max_w: int = 940) -> np.ndarray:
    text = text.upper().strip()
    size, lines, f = 150, [text], font("display", 150, text)
    while size >= 104:  # prefer a single line so the headline never crowds the artwork
        f = font("display", size, text)
        if f.getlength(text) <= max_w:
            lines = [text]
            break
        size -= 6
    else:
        size = 128
        while size > 70:
            f = font("display", size, text)
            lines = wrap(text, f, max_w)
            if len(lines) <= 2 and all(f.getlength(l) <= max_w for l in lines):
                break
            size -= 8
    lh = int(size * 1.08)
    kick_h = 86 if kicker else 0
    img = Image.new("RGBA", (OUT_W, kick_h + lh * len(lines) + 60), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    y = 20
    if kicker:
        kf = font("heavy", 38, kicker)
        kw = int(kf.getlength(kicker)) + 56
        d.rounded_rectangle([(OUT_W - kw) // 2, y, (OUT_W + kw) // 2, y + 62], 31, fill=AMBER + (255,))
        d.text((OUT_W // 2, y + 31), kicker, font=kf, fill=(30, 20, 40, 255), anchor="mm")
        y += kick_h
    for line in lines:
        d.text((OUT_W // 2, y + lh // 2), line, font=f, fill=CREAM + (255,), anchor="mm")
        y += lh
    return to_bgra(shadowed(img, 16, 170))


NUM = re.compile(r"^[\d,.:]+[A-Za-z%]*$|^\d{4}[.,]?$")


def subtitle_layer(text: str, max_w: int = 860) -> np.ndarray:
    f = font("heavy", 48, text)
    lines = wrap(text, f, max_w)
    lh, pad_x, pad_y = 64, 32, 20
    w = int(max(f.getlength(l) for l in lines)) + 2 * pad_x
    h = lh * len(lines) + 2 * pad_y
    img = Image.new("RGBA", (OUT_W, h + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x0 = (OUT_W - w) // 2
    d.rounded_rectangle([x0, 10, x0 + w, 10 + h], 30, fill=(12, 9, 22, 170))
    y = 10 + pad_y
    for line in lines:
        x = (OUT_W - f.getlength(line)) / 2
        for i, word in enumerate(line.split()):
            token = word + (" " if i < len(line.split()) - 1 else "")
            col = AMBER if NUM.match(word.strip(".,!?")) else (255, 255, 255)
            d.text((x, y + lh // 2), token, font=f, fill=col + (255,), anchor="lm")
            x += f.getlength(token)
        y += lh
    return to_bgra(img)


def brand_layer(label: str) -> np.ndarray:
    img = Image.new("RGBA", (OUT_W, 120), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([60, 22, 116, 78], outline=AMBER + (235,), width=5)
    d.line([88, 50, 88, 32], fill=AMBER + (235,), width=5)
    d.line([88, 50, 101, 58], fill=AMBER + (235,), width=5)
    d.text((132, 50), "TIME MACHINE INDIA", font=font("display", 40), fill=CREAM + (235,), anchor="lm")
    if label:
        d.text((132, 92), label, font=font("semibold", 26), fill=(255, 255, 255, 190), anchor="lm")
    return to_bgra(shadowed(img, 8, 140, (0, 3)))


def year_layer(year: int) -> np.ndarray:
    img = Image.new("RGBA", (OUT_W, 420), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((OUT_W // 2, 210), str(year), font=font("display", 330), fill=CREAM + (255,), anchor="mm")
    return to_bgra(shadowed(img, 22, 200))


def endcard_layers(next_label: str, tagline: str) -> list[np.ndarray]:
    a = Image.new("RGBA", (OUT_W, 360), (0, 0, 0, 0))
    d = ImageDraw.Draw(a)
    d.text((OUT_W // 2, 130), "TIME MACHINE", font=font("display", 150), fill=CREAM + (255,), anchor="mm")
    d.text((OUT_W // 2, 280), "I  N  D  I  A", font=font("heavy", 52), fill=AMBER + (255,), anchor="mm")
    b = Image.new("RGBA", (OUT_W, 130), (0, 0, 0, 0))
    d = ImageDraw.Draw(b)
    kf = font("heavy", 44, next_label)
    kw = int(kf.getlength(next_label)) + 80
    d.rounded_rectangle([(OUT_W - kw) // 2, 20, (OUT_W + kw) // 2, 110], 45, fill=AMBER + (255,))
    d.text((OUT_W // 2, 65), next_label, font=kf, fill=(30, 20, 40, 255), anchor="mm")
    c = Image.new("RGBA", (OUT_W, 160), (0, 0, 0, 0))
    d = ImageDraw.Draw(c)
    tf = font("semibold", 36, tagline)
    for i, line in enumerate(wrap(tagline, tf, 980)[:2]):
        d.text((OUT_W // 2, 50 + i * 56), line, font=tf, fill=(255, 255, 255, 230), anchor="mm")
    return [to_bgra(shadowed(x, 14, 160)) for x in (a, b, c)]


# ------------------------------------------------------------------ pixel ops
def blend(frame: np.ndarray, bgra: np.ndarray, x: int, y: int, alpha: float = 1.0) -> None:
    if alpha <= 0.01:
        return
    h, w = bgra.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(frame.shape[1], x + w), min(frame.shape[0], y + h)
    if x0 >= x1 or y0 >= y1:
        return
    src = bgra[y0 - y:y1 - y, x0 - x:x1 - x]
    roi = frame[y0:y1, x0:x1]
    a = src[:, :, 3:4].astype(np.uint16)
    if alpha < 0.999:
        a = (a * int(alpha * 256)) >> 8
    roi[:] = ((src[:, :, :3].astype(np.uint16) * a + roi.astype(np.uint16) * (255 - a)) // 255).astype(np.uint8)


def grade_lut() -> np.ndarray:
    x = np.arange(256, dtype=np.float32) / 255
    s = x + 0.10 * np.sin(2 * np.pi * (x - 0.5)) * -0.5  # gentle S-curve
    s = 0.04 + 0.94 * np.clip(s, 0, 1)  # lifted blacks
    b = np.clip(s + 0.05 * (1 - x) ** 2 - 0.05 * x ** 2, 0, 1)  # teal shadows, warm highlights
    g = np.clip(s + 0.01, 0, 1)
    r = np.clip(s + 0.045 * x ** 1.5, 0, 1)
    return (np.stack([b, g, r], axis=1) * 255).astype(np.uint8).reshape(256, 1, 3)


def vignette() -> np.ndarray:
    yy, xx = np.mgrid[0:OUT_H, 0:OUT_W].astype(np.float32)
    d = np.sqrt(((xx - OUT_W / 2) / (OUT_W * 0.72)) ** 2 + ((yy - OUT_H / 2) / (OUT_H * 0.66)) ** 2)
    m = np.clip(1.08 - 0.55 * d ** 2.2, 0.38, 1.0)
    return np.repeat((m * 255).astype(np.uint8)[:, :, None], 3, axis=2)


def ease(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def camera_matrix(move: str, t: float, src_w: int, src_h: int) -> np.ndarray:
    base = OUT_W / src_w
    e = ease(t)
    zooms = {"push_in": (1.0, 1.13), "pull_out": (1.13, 1.0), "pan_left": (1.10, 1.10), "pan_right": (1.10, 1.10),
             "tilt_up": (1.09, 1.12), "drift": (1.03, 1.09), "still": (1.04, 1.04)}
    z0, z1 = zooms.get(move, zooms["drift"])
    s = base * (z0 + (z1 - z0) * e)
    half_w, half_h = OUT_W / 2 / s, OUT_H / 2 / s
    cx, cy = src_w / 2, src_h / 2
    if move == "pan_left":
        cx = (src_w - half_w) - (src_w - 2 * half_w) * e
    elif move == "pan_right":
        cx = half_w + (src_w - 2 * half_w) * e
    elif move == "tilt_up":
        cy = (src_h - half_h) - (src_h - 2 * half_h) * e * 0.8
    elif move == "drift":
        cx += math.sin(t * 2.2) * 14
    cx = min(max(cx, half_w), src_w - half_w)
    cy = min(max(cy, half_h), src_h - half_h)
    return np.array([[s, 0, OUT_W / 2 - s * cx], [0, s, OUT_H / 2 - s * cy]], np.float32)


# ------------------------------------------------------------------ timeline
@dataclass
class Clip:
    image: np.ndarray
    start: float
    end: float
    camera: str = "drift"
    transition: str = "crossfade"  # how this clip enters
    headline: np.ndarray | None = None
    subtitle: np.ndarray | None = None
    kind: str = "image"  # image | portal | end
    data: dict = field(default_factory=dict)
    video: str | None = None  # AI clip that replaces the camera move; `image` stays as the fallback


class VideoFrames:
    """Frames of a clip by time. Reads forward only, crops to 9:16 and holds the last frame when the clip runs out."""

    def __init__(self, path: str, lut: np.ndarray):
        self.cap = cv2.VideoCapture(path)
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 24.0
        self.lut, self.index, self.frame, self.raw = lut, -1, None, None
        self.at(0.0)

    def at(self, seconds: float) -> np.ndarray | None:
        want = int(max(0.0, seconds) * self.fps)
        fresh = False
        while self.index < want and self.cap is not None:
            ok, raw = self.cap.read()
            if not ok:
                self.close()
                break
            self.raw, self.index, fresh = raw, self.index + 1, True
        if fresh:
            h, w = self.raw.shape[:2]
            cw, ch = min(w, round(h * OUT_W / OUT_H)), min(h, round(w * OUT_H / OUT_W))
            x, y = (w - cw) // 2, (h - ch) // 2
            sized = cv2.resize(self.raw[y:y + ch, x:x + cw], (OUT_W, OUT_H), interpolation=cv2.INTER_CUBIC)
            self.frame = cv2.LUT(sized, self.lut)
        return None if self.frame is None else self.frame.copy()  # overlays draw on the frame

    def close(self) -> None:
        if self.cap is not None:
            self.cap.release()
            self.cap = None


@dataclass
class RenderResult:
    path: str
    cover_path: str
    duration: float
    frames: int


def _clip_frame(c: Clip, t_abs: float) -> np.ndarray:
    span = max(0.001, c.end - c.start)
    t = (t_abs - c.start) / span
    if c.kind == "portal":
        h, w = c.image.shape[:2]
        p = ease(min(1, max(0, t)))
        ang = -40 * p - 8 * t
        s = (OUT_W / w) * (1.0 + 0.9 * p)
        M = cv2.getRotationMatrix2D((w / 2, h * 0.47), ang, s)
        M[0, 2] += OUT_W / 2 - w / 2
        M[1, 2] += OUT_H * 0.47 - h * 0.47
        return cv2.warpAffine(c.image, M, (OUT_W, OUT_H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    if "frames" in c.data:
        frame = c.data["frames"].at(t_abs - c.start)
        if frame is not None:
            return frame
    M = camera_matrix(c.camera, t, c.image.shape[1], c.image.shape[0])
    return cv2.warpAffine(c.image, M, (OUT_W, OUT_H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def _overlays(frame: np.ndarray, c: Clip, t_abs: float, brand: np.ndarray, fps: int) -> None:
    local = t_abs - c.start
    remain = c.end - t_abs
    if c.kind != "end":
        blend(frame, brand, 0, 175, 0.9)
    if c.kind == "portal":
        y0, y1 = c.data["from_year"], c.data["to_year"]
        p = ease(min(1.0, local / max(0.1, (c.end - c.start) * 0.82)))
        yr = round(y0 + (y1 - y0) * p)
        layer = c.data.setdefault("_years", {}).get(yr)
        if layer is None:
            layer = year_layer(yr)
            c.data["_years"][yr] = layer
        jitter = int(6 * math.sin(local * 40)) if p < 0.98 else 0
        blend(frame, layer, jitter, 680, 1.0)
        if "rewind" in c.data:
            blend(frame, c.data["rewind"], 0, 1150, min(1, local * 3))
        if remain < 0.18:  # flash out of the time tunnel
            k = 1 - remain / 0.18
            cv2.addWeighted(frame, 1 - k * 0.85, np.full_like(frame, 255), k * 0.85, 0, dst=frame)
        return
    if c.kind == "end":
        layers = c.data["layers"]
        for i, (lay, y) in enumerate(zip(layers, (700, 1060, 1200))):
            a = min(1.0, max(0.0, (local - 0.25 - i * 0.35) / 0.4))
            blend(frame, lay, 0, y + int(20 * (1 - a)), a)
        return
    if c.headline is not None:
        a = min(1.0, max(0.0, (local - 0.12) / 0.28)) * min(1.0, remain / 0.25)
        lay = c.headline
        if a < 1.0 and local < 1.0:
            k = 1.12 - 0.12 * a
            lay = cv2.resize(lay, (int(lay.shape[1] * k), int(lay.shape[0] * k)), interpolation=cv2.INTER_LINEAR)
        blend(frame, lay, (OUT_W - lay.shape[1]) // 2, 330 - (lay.shape[0] - c.headline.shape[0]) // 2, a)
    if c.subtitle is not None:
        a = min(1.0, max(0.0, (local - 0.35) / 0.25)) * min(1.0, remain / 0.2)
        blend(frame, c.subtitle, 0, 1330 + int(18 * (1 - a)), a)


def render(clips: list[Clip], audio_wav: str, out_path: str, brand_label: str, cover_at: float | None = None,
           fps: int = FPS) -> RenderResult:
    duration = clips[-1].end
    total = int(round(duration * fps))
    lut = grade_lut()
    for c in clips:
        if c.kind != "portal":
            c.image = cv2.LUT(c.image, lut)
        if c.video:
            c.data["frames"] = VideoFrames(c.video, lut)
    vig = vignette()
    rng = np.random.default_rng(7)
    grains = [rng.integers(0, 9, size=(OUT_H // 2, OUT_W // 2), dtype=np.uint8) for _ in range(6)]
    grains = [cv2.resize(g, (OUT_W, OUT_H), interpolation=cv2.INTER_NEAREST) for g in grains]
    grains = [cv2.merge([g, g, g]) for g in grains]
    brand = brand_layer(brand_label)
    grain_bias = np.full_like(grains[0], 4)
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{OUT_W}x{OUT_H}",
           "-r", str(fps), "-i", "-", "-i", audio_wav, "-map", "0:v", "-map", "1:a",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-profile:v", "high", "-pix_fmt", "yuv420p",
           "-g", str(fps // 2), "-keyint_min", str(fps // 2), "-sc_threshold", "0", "-bf", "2",
           "-maxrate", "8M", "-bufsize", "16M",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", "-shortest", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cover = None
    cover_frame = int((cover_at if cover_at is not None else clips[min(2, len(clips) - 1)].start + 1.2) * fps)
    trans = TRANSITION
    try:
        for fi in range(total):
            t = fi / fps
            ci = next((i for i, c in enumerate(clips) if c.start <= t < c.end), len(clips) - 1)
            c = clips[ci]
            frame = _clip_frame(c, t)
            # transition into this clip from the previous one
            if ci > 0 and t - c.start < trans and c.transition != "cut":
                prev = clips[ci - 1]
                k = ease((t - c.start) / trans)
                pf = _clip_frame(prev, t)
                _overlays(pf, prev, min(t, prev.end - 1e-3), brand, fps)
                _overlays(frame, c, t, brand, fps)
                if c.transition == "whip":
                    kk = int(5 + 120 * (1 - abs(2 * k - 1)))
                    pf = cv2.blur(pf, (kk, 1))
                    frame = cv2.blur(frame, (kk, 1))
                frame = cv2.addWeighted(pf, 1 - k, frame, k, 0)
                if c.transition == "flash":
                    fl = 1 - abs(2 * k - 1)
                    frame = cv2.addWeighted(frame, 1 - fl * 0.7, np.full_like(frame, 255), fl * 0.7, 0)
            else:
                _overlays(frame, c, t, brand, fps)
            frame = cv2.multiply(frame, vig, scale=1 / 255)
            g = grains[(fi // 2) % len(grains)]
            frame = cv2.add(frame, g)
            frame = cv2.subtract(frame, grain_bias)
            if fi == cover_frame:
                cover = frame.copy()
            proc.stdin.write(frame.tobytes())
    finally:
        proc.stdin.close()
        rc = proc.wait()
        for c in clips:
            if "frames" in c.data:
                c.data["frames"].close()
    if rc != 0:
        raise RuntimeError(f"ffmpeg exited with {rc}")
    cover_path = str(Path(out_path).with_name("cover.jpg"))
    cv2.imwrite(cover_path, cover if cover is not None else frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return RenderResult(out_path, cover_path, duration, total)


def probe(path: str) -> dict:
    import json

    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
                         check=True, capture_output=True, text=True).stdout
    data = json.loads(out)
    v = next(s for s in data["streams"] if s["codec_type"] == "video")
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    num, den = v["r_frame_rate"].split("/")
    return {"width": v["width"], "height": v["height"], "fps": round(int(num) / int(den), 2),
            "vcodec": v["codec_name"], "profile": v.get("profile"), "pix_fmt": v.get("pix_fmt"),
            "acodec": a["codec_name"] if a else None, "sample_rate": int(a["sample_rate"]) if a else None,
            "channels": a["channels"] if a else None, "duration": float(data["format"]["duration"]),
            "size_mb": round(int(data["format"]["size"]) / 1e6, 2), "bit_rate_kbps": int(data["format"]["bit_rate"]) // 1000,
            "probed_at": datetime.utcnow().isoformat() + "Z"}
