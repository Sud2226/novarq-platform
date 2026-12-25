"""Video assembly in any shape: stills with camera moves, real clips, transitions, text, subtitles, voice and music."""
from __future__ import annotations

import contextlib
import fcntl
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from ..services import audio
from ..services.render import blend, ease, font, shadowed, to_bgra, wrap
from .catalog import MOODS

FPS, FADE = 30, 0.4


@dataclass
class Shot:
    start: float
    end: float
    image: np.ndarray | str | None = None  # a path is opened only when its scene comes up, so long videos fit in memory
    clip: str | None = None
    camera: str = "push_in"
    transition: str = "crossfade"
    text: str = ""
    text_position: str = "top"
    captions: list[tuple[float, float, str]] = field(default_factory=list)  # absolute seconds
    note: str = ""  # photo credit or AI label
    chapter: str = ""
    state: dict = field(default_factory=dict)


@dataclass
class Look:
    size: tuple[int, int] = (1080, 1920)
    text_color: str = "#ffffff"
    accent: str = "#a78bfa"
    logo: str | None = None
    logo_position: str = "top_right"


@contextlib.contextmanager
def one_at_a_time():
    """The server has few CPU cores: a second render waits instead of slowing both down."""
    with open(Path(tempfile.gettempdir()) / "tm-render.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def rgb(value: str, fallback=(255, 255, 255)) -> tuple[int, int, int]:
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", value or "")
    return tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4)) if m else fallback


# ------------------------------------------------------------------ timing
def timeline(scenes: list[dict]) -> list[tuple[float, float]]:
    """Each scene keeps its length, or grows so its narration is never cut off."""
    t, out = 0.0, []
    for s in scenes:
        d = float(s["duration"])
        if s.get("voice_seconds"):
            d = max(d, s["voice_seconds"] + 0.35)
        out.append((round(t, 3), round(t + d, 3)))
        t += d
    return out


def captions(text: str, start: float, seconds: float, per_line: int = 34) -> list[tuple[float, float, str]]:
    """Short phrases, timed by their share of the words."""
    parts, cur = [], ""
    for word in (text or "").split():
        trial = f"{cur} {word}".strip()
        if cur and (len(trial) > per_line or re.search(r"[.!?।]$", cur)):
            parts.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        parts.append(cur)
    if len(parts) > 1 and len(parts[-1]) < 10:  # no single leftover word
        *head, last = parts[-2].split()
        if head and not re.search(r"[.!?।]$", parts[-2]):
            parts[-2:] = [" ".join(head), f"{last} {parts[-1]}"]
    total, t, out = sum(len(p) for p in parts) or 1, start, []
    for p in parts:
        d = seconds * len(p) / total
        out.append((round(t, 2), round(t + d, 2), p))
        t += d
    return out


def srt(caps: list[tuple[float, float, str]]) -> str:
    def ts(x: float) -> str:
        ms = round(x * 1000)
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    return "\n".join(f"{i}\n{ts(a)} --> {ts(b)}\n{t}\n" for i, (a, b, t) in enumerate(caps, 1))


# ------------------------------------------------------------------ layers
def text_layer(text: str, w: int, px: int, color, *, kind="heavy", box: bool = False, max_lines: int = 3) -> np.ndarray:
    limit = int(w * 0.84)
    while True:
        f = font(kind, px, text)
        lines = wrap(text, f, limit)
        if px <= 24 or (len(lines) <= max_lines and all(f.getlength(ln) <= limit for ln in lines)):
            break
        px = int(px * 0.92)
    lh, pad = int(px * 1.36), int(px * 0.45)
    img = Image.new("RGBA", (w, lh * len(lines) + 2 * pad + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if box:
        bw = int(max(f.getlength(ln) for ln in lines)) + 2 * pad + 10
        d.rounded_rectangle([(w - bw) // 2, 6, (w + bw) // 2, lh * len(lines) + 2 * pad], int(px * 0.4), fill=(8, 10, 22, 175))
    for i, ln in enumerate(lines):
        d.text((w // 2, pad + lh * i + lh // 2), ln, font=f, fill=color + (255,), anchor="mm")
    return to_bgra(img if box else shadowed(img, max(6, px // 9), 190, (0, max(2, px // 24))))


def note_layer(text: str, px: int) -> np.ndarray:
    f = font("semibold", px, text)
    text = text if f.getlength(text) < px * 34 else text[:70] + "..."
    img = Image.new("RGBA", (int(f.getlength(text)) + px * 2, px * 2), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((px, px), text, font=f, fill=(255, 255, 255, 215), anchor="lm")
    return to_bgra(shadowed(img, 5, 200, (0, 1)))


def logo_layer(path: str, w: int, h: int) -> np.ndarray:
    im = Image.open(path).convert("RGBA")
    im.thumbnail((int(min(w, h) * 0.18), int(min(w, h) * 0.11)))
    return to_bgra(im)


def corner(pos: str, layer: np.ndarray, w: int, h: int) -> tuple[int, int]:
    m = int(min(w, h) * 0.05)
    top = int(h * 0.075) if h > w * 1.5 else m  # clear of the app's own buttons on vertical video
    lh, lw = layer.shape[:2]
    y = top if pos.startswith("top") else h - lh - (int(h * 0.2) if h > w * 1.5 else m)
    x = m if pos.endswith("left") else w - lw - m if pos.endswith("right") else (w - lw) // 2
    return x, y


# ------------------------------------------------------------------ pictures
MOVES = {"push_in": ((1.0, .5, .5), (1.16, .5, .5)), "pull_out": ((1.16, .5, .5), (1.0, .5, .5)), "pan_left": ((1.14, 1, .5), (1.14, 0, .5)), "pan_right": ((1.14, 0, .5), (1.14, 1, .5)),
         "tilt_up": ((1.14, .5, 1), (1.14, .5, 0)), "tilt_down": ((1.14, .5, 0), (1.14, .5, 1)), "drift": ((1.05, .3, .4), (1.10, .7, .6)), "still": ((1.0, .5, .5), (1.0, .5, .5))}


def cover(img: np.ndarray, w: int, h: int) -> np.ndarray:
    k = max(w / img.shape[1], h / img.shape[0])
    out = cv2.resize(img, (max(w, round(img.shape[1] * k)), max(h, round(img.shape[0] * k))), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    y, x = (out.shape[0] - h) // 2, (out.shape[1] - w) // 2
    return np.ascontiguousarray(out[y:y + h, x:x + w])


class Clip:
    """Frames of a video by time; holds the last one if the scene runs a little longer."""

    def __init__(self, path: str, w: int, h: int):
        self.cap, self.w, self.h, self.i, self.frame = cv2.VideoCapture(path), w, h, -1, None
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30
        if self.at(0) is None:
            raise ValueError("A video clip couldn't be read")

    def at(self, t: float) -> np.ndarray | None:
        want, raw = int(max(0, t) * self.fps), None
        while self.i < want and self.cap is not None:
            ok, got = self.cap.read()
            if not ok:
                self.cap.release()
                self.cap = None
                break
            raw, self.i = got, self.i + 1
        if raw is not None:
            self.frame = cover(raw, self.w, self.h)
        return None if self.frame is None else self.frame.copy()


def picture(s: Shot, t: float, w: int, h: int) -> np.ndarray:
    if s.clip:
        if "clip" not in s.state:
            s.state["clip"] = Clip(s.clip, w, h)
        return s.state["clip"].at(t - s.start)
    if "base" not in s.state:
        s.state["base"] = cover(cv2.imread(s.image, cv2.IMREAD_COLOR) if isinstance(s.image, str) else s.image, w, h)
    (z0, x0, y0), (z1, x1, y1) = MOVES.get(s.camera, MOVES["push_in"])
    k = min(1.0, max(0.0, (t - s.start) / max(0.1, s.end + FADE - s.start)))
    e = k * 0.7 + ease(k) * 0.3
    z, fx, fy = z0 + (z1 - z0) * e, x0 + (x1 - x0) * e, y0 + (y1 - y0) * e
    M = np.array([[z, 0, -(z - 1) * w * fx], [0, z, -(z - 1) * h * fy]], np.float32)
    return cv2.warpAffine(s.state["base"], M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def overlays(frame: np.ndarray, s: Shot, t: float, look: Look) -> None:
    w, h = look.size
    unit, tall = min(w, h), h > w * 1.5
    if s.text:
        if "text" not in s.state:
            s.state["text"] = text_layer(s.text, w, int(unit * 0.088), rgb(look.text_color))
        lay = s.state["text"]
        a = min(1.0, max(0.0, (t - s.start - 0.15) / 0.3)) * min(1.0, max(0.0, (s.end - t) / 0.25))
        y = {"top": int(h * (0.16 if tall else 0.09)), "middle": (h - lay.shape[0]) // 2, "bottom": int(h * 0.52)}[s.text_position]
        blend(frame, lay, 0, y + int(16 * (1 - a)), a)
    for i, (a0, b0, txt) in enumerate(s.captions):
        if a0 <= t < b0:
            if ("cap", i) not in s.state:
                s.state[("cap", i)] = text_layer(txt, w, int(unit * 0.046), (255, 255, 255), box=True, max_lines=2)
            lay = s.state[("cap", i)]
            blend(frame, lay, 0, int(h * (0.76 if tall else 0.93)) - lay.shape[0], 1.0)
            break
    if s.note:
        if "note" not in s.state:
            s.state["note"] = note_layer(s.note, max(16, int(unit * 0.02)))
        blend(frame, s.state["note"], int(w * 0.03), int(h * (0.785 if tall else 0.945)), 0.9)


def join(prev: np.ndarray, cur: np.ndarray, kind: str, k: float, w: int, h: int) -> np.ndarray:
    if kind == "slide":
        x = int(w * ease(k))
        out = np.empty_like(cur)
        out[:, :w - x], out[:, w - x:] = prev[:, x:], cur[:, :x]
        return out
    if kind == "zoom":
        z = 1 + 0.35 * k
        prev = cv2.warpAffine(prev, np.array([[z, 0, (1 - z) * w / 2], [0, z, (1 - z) * h / 2]], np.float32), (w, h))
    if kind == "whip":
        b = int(5 + 140 * (1 - abs(2 * k - 1)))
        prev, cur = cv2.blur(prev, (b, 1)), cv2.blur(cur, (b, 1))
    out = cv2.addWeighted(prev, 1 - ease(k), cur, ease(k), 0)
    if kind == "flash":
        f = 0.75 * (1 - abs(2 * k - 1))
        out = cv2.addWeighted(out, 1 - f, np.full_like(out, 255), f, 0)
    return out


# ------------------------------------------------------------------ sound
def mix(duration: float, shots: list[Shot], voices: list[tuple[float, str]], music: str, music_file: str | None, music_volume: float, voice_volume: float) -> np.ndarray:
    n = int(duration * audio.SR)
    bed = np.zeros((n, 2), np.float32)
    if music_file:
        mono = audio.load_audio(music_file)
        if len(mono):
            mono = np.tile(mono, int(np.ceil(n / len(mono))))[:n]
            bed = np.stack([mono, mono], axis=1) * (0.5 / (np.max(np.abs(mono)) + 1e-6))
    elif music in MOODS:
        progression, bpm = MOODS[music]
        bed = audio.synth_music(duration + 0.2, progression, bpm)[:n].copy()
    if len(bed) < n:
        bed = np.pad(bed, ((0, n - len(bed)), (0, 0)))
    fade = min(n, int(1.6 * audio.SR))
    bed[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)[:, None]
    voice, fx = np.zeros(n, np.float32), np.zeros(n, np.float32)
    for at, path in voices:
        clip = audio.load_audio(path)
        audio._place(voice, clip * (0.8 / (np.max(np.abs(clip)) + 1e-6)) if len(clip) else clip, int(at * audio.SR), voice_volume)
    if music != "none" or music_file:
        for i, s in enumerate(shots[1:], 1):
            if s.transition in ("whip", "slide", "zoom"):
                audio._place(fx, audio.whoosh(0.5, i), max(0, int((s.start - 0.1) * audio.SR)), 0.35 * music_volume)
    active = (np.abs(voice) > 0.02).astype(np.float32)
    k = int(0.25 * audio.SR)
    kernel = np.cumsum(np.insert(active, 0, 0))
    smooth = np.pad((kernel[k:] - kernel[:-k]) / k, (k // 2, n - len(kernel) + k - k // 2), mode="edge")[:n]
    out = bed * (music_volume * (1 - 0.7 * np.clip(smooth * 3, 0, 1)))[:, None] + (voice + fx)[:, None]
    peak = np.max(np.abs(out))
    return (out * (0.89 / peak) if peak > 0.89 else out).astype(np.float32)


# ------------------------------------------------------------------ video
def render(shots: list[Shot], look: Look, voices: list[tuple[float, str]], out_path: str, *, music: str = "uplifting", music_file: str | None = None, music_volume: float = 0.6, voice_volume: float = 1.0,
           progress=lambda pct: None, part: bool = False) -> str:
    """Writes the MP4 and returns the path of a cover picture beside it."""
    w, h = look.size
    duration, total = shots[-1].end, int(round(shots[-1].end * FPS))
    logo = logo_layer(look.logo, w, h) if look.logo else None
    at = corner(look.logo_position, logo, w, h) if logo is not None else (0, 0)
    cover_path, cover_at = str(Path(out_path).with_suffix(".jpg")), min(total - 1, int((shots[0].start + min(1.2, shots[0].end / 2)) * FPS))
    with tempfile.TemporaryDirectory() as tmp:
        wav = str(Path(tmp) / "mix.wav")
        audio.write_wav(wav, mix(duration, shots, voices, music, music_file, music_volume, voice_volume))
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-", "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast",
               "-crf", "21", "-profile:v", "high", "-pix_fmt", "yuv420p", "-g", "15", "-keyint_min", "15", "-sc_threshold", "0", "-maxrate", "10M", "-bufsize", "20M", *(["-c:a", "pcm_s16le"] if part else ["-c:a", "aac", "-b:a", "192k"]), "-ar", "48000", "-ac", "2",
               "-movflags", "+faststart", "-t", f"{total / FPS:.3f}", out_path]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        err = b""
        try:
            i = 0
            for n in range(total):
                t = n / FPS
                while i + 1 < len(shots) and t >= shots[i + 1].start:
                    i += 1
                    if i > 1:
                        shots[i - 2].state.clear()
                s = shots[i]
                frame = picture(s, t, w, h)
                k = (t - s.start) / FADE
                if i and k < 1 and s.transition != "cut":
                    frame = join(picture(shots[i - 1], t, w, h), frame, s.transition, k, w, h)
                overlays(frame, s, t, look)
                if logo is not None:
                    blend(frame, logo, *at, 0.92)
                if n == cover_at:
                    cv2.imwrite(cover_path, frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
                proc.stdin.write(frame.tobytes())
                if n % (FPS * 5) == 0:
                    progress(int(100 * n / total))
        except BrokenPipeError:
            pass
        finally:
            with contextlib.suppress(BrokenPipeError):
                proc.stdin.close()
            err = proc.stderr.read()
            code = proc.wait()
    if code:
        raise RuntimeError(f"FFmpeg couldn't write the video: {err.decode(errors='ignore')[-300:]}")
    return cover_path


PART = 200  # seconds rendered in one go; longer videos are made in parts to keep memory low


def parts(shots: list[Shot]) -> list[list[Shot]]:
    """Up to PART seconds each, breaking at chapters where possible."""
    out: list[list[Shot]] = [[]]
    for s in shots:
        cur = out[-1]
        if cur and (s.end - cur[0].start > PART or (s.chapter and s.chapter != cur[-1].chapter and s.start - cur[0].start > PART / 3)):
            out.append([])
        out[-1].append(s)
    return out


def render_any(shots: list[Shot], look: Look, voices: list[tuple[float, str]], out_path: str, *, progress=lambda pct: None, **kw) -> str:
    if shots[-1].end <= PART * 1.2:
        return render(shots, look, voices, out_path, progress=progress, **kw)
    from dataclasses import replace

    total, first = shots[-1].end, None
    with tempfile.TemporaryDirectory(dir=Path(out_path).parent) as tmp:
        names = []
        for n, group in enumerate(parts(shots)):
            t0, t1 = group[0].start, group[-1].end
            moved = [replace(s, start=round(s.start - t0, 3), end=round(s.end - t0, 3), captions=[(a - t0, b - t0, c) for a, b, c in s.captions], state={}) for s in group]
            here = []
            for i, (at, path) in enumerate(voices):
                if at == 0 and len(voices) == 1:  # one recording over the whole video: cut out this part
                    cut = str(Path(tmp) / f"voice_{n}.wav")
                    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t0:.3f}", "-t", f"{t1 - t0:.3f}", "-i", path, "-ac", "1", cut], check=True, timeout=600)
                    here.append((0.0, cut))
                elif t0 <= at < t1:
                    here.append((at - t0, path))
            name = str(Path(tmp) / f"part_{n:03d}.mov")
            pic = render(moved, look, here, name, part=True, progress=lambda pct, a=t0, d=t1 - t0: progress(int(100 * (a + d * pct / 100) / total)), **kw)
            first = first or pic
            names.append(name)
        (Path(tmp) / "list.txt").write_text("".join(f"file '{x}'\n" for x in names))
        r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(Path(tmp) / "list.txt"), "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out_path], capture_output=True, timeout=3600)
        if r.returncode:
            raise RuntimeError(f"FFmpeg couldn't join the video: {r.stderr.decode(errors='ignore')[-300:]}")
        cover_path = str(Path(out_path).with_suffix(".jpg"))
        Path(first).replace(cover_path)
    return cover_path


def check(path: str, size: tuple[int, int], seconds: float) -> dict:
    from .files import probe

    p = probe(Path(path))
    v, a = p["video"] or {}, p["audio"] or {}
    num, den = (v.get("r_frame_rate") or "0/1").split("/")
    black = subprocess.run(["ffmpeg", "-v", "info", "-i", path, "-vf", "blackdetect=d=0.1:pix_th=0.04", "-an", "-f", "null", "-"], capture_output=True, text=True, timeout=3600).stderr.count("black_start")
    return {"size": [v.get("width"), v.get("height")] == list(size), "frame_rate": int(num) == FPS * int(den), "h264": v.get("codec_name") == "h264", "sound": a.get("codec_name") == "aac",
            "length": abs(p["duration"] - seconds) < 0.2, "no_black_frames": black == 0}


# ------------------------------------------------------------------ still pictures with accurate text
def compose(img: np.ndarray, size: tuple[int, int], layers: list[dict], look: Look, note: str = "") -> np.ndarray:
    """layers: {text, position: top|middle|bottom, size: small|medium|large, color, box}. Text is typeset here, never by the image model."""
    w, h = size
    out, unit = cover(img, w, h), min(w, h)
    m = int(h * 0.12) if h > w * 1.5 else int(h * 0.06)
    stacks = {"top": m, "middle": None, "bottom": None}
    groups: dict[str, list[np.ndarray]] = {"top": [], "middle": [], "bottom": []}
    for ly in layers:
        if str(ly.get("text") or "").strip():
            pos = ly.get("position") if ly.get("position") in groups else "bottom"
            px = int(unit * {"small": 0.042, "medium": 0.062, "large": 0.095}.get(ly.get("size"), 0.062))
            groups[pos].append(text_layer(str(ly["text"]).strip(), w, px, rgb(ly.get("color") or look.text_color), kind="heavy" if ly.get("size") != "small" else "semibold", box=bool(ly.get("box")), max_lines=5))
    for pos, items in groups.items():
        if not items:
            continue
        total = sum(x.shape[0] for x in items)
        y = stacks[pos] if pos == "top" else (h - total) // 2 if pos == "middle" else h - total - int(h * (0.16 if h > w * 1.5 else 0.06))
        a, b = max(0, y - 40), min(h, y + total + 40)
        if not any(ly.get("box") for ly in layers):  # quiet shade behind the text so it stays readable
            band = np.ones(b - a, np.float32) * 0.52
            ramp = min(60, (b - a) // 3)
            if a > 0:
                band[:ramp] = np.linspace(1, 0.52, ramp)
            if b < h:
                band[-ramp:] = np.linspace(0.52, 1, ramp)
            out[a:b] = (out[a:b] * band[:, None, None]).astype(np.uint8)
        for x in items:
            blend(out, x, 0, y, 1.0)
            y += x.shape[0]
    if look.logo:
        lay = logo_layer(look.logo, w, h)
        blend(out, lay, *corner(look.logo_position, lay, w, h), 0.95)
    if note:
        blend(out, note_layer(note, max(16, int(unit * 0.018))), int(w * 0.02), h - int(unit * 0.045), 0.9)
    return out
