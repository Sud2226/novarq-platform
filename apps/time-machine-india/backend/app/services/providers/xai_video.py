"""xAI Grok Imagine Video: animate one scene picture into a short clip.

Clips are downloaded straight away because provider URLs expire. The renderer lays headlines,
subtitles, voice and music over them; a clip's own sound is never used.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path

import cv2
import httpx

from ...config import get_settings
from . import xai

MOTION = (
    "Animate this picture as one continuous shot with small natural movements (people, light, water, traffic, leaves) "
    "and a slow steady camera. Keep the composition, colours and style. "
    "Strictly: no new text, letters, logos or brand marks, no real people's likenesses, no scene cuts."
)


class VideoGenerationError(RuntimeError):
    pass


@dataclass
class ClipResult:
    path: Path
    cost_usd: float | None


def enabled() -> bool:
    return get_settings().video_provider == "xai"


def engine_label() -> str:
    s = get_settings()
    return f"xai:{s.xai_video_model}" if enabled() else "disabled"


def _data_uri(image_path: str | Path, size: tuple[int, int] = (1080, 1920)) -> str:
    img = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if img is None:
        raise VideoGenerationError("The scene picture could not be read")
    small = cv2.resize(img, size, interpolation=cv2.INTER_AREA)
    ok, jpg = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        raise VideoGenerationError("The scene picture could not be encoded")
    return "data:image/jpeg;base64," + base64.b64encode(jpg.tobytes()).decode()


def animate(prompt: str, image_path: str | Path, output_path: str | Path, duration_seconds: int,
            aspect: str | None = None, size: tuple[int, int] = (1080, 1920)) -> ClipResult:
    """Generate a clip that starts on `image_path` and save it to `output_path`."""
    s = get_settings()
    if not enabled():
        raise VideoGenerationError("Set VIDEO_PROVIDER=xai to enable xAI video generation")
    if not s.xai_api_key:
        raise VideoGenerationError("XAI_API_KEY is not configured")
    if not 1 <= duration_seconds <= s.xai_video_max_duration_seconds:
        raise VideoGenerationError(f"duration_seconds must be between 1 and {s.xai_video_max_duration_seconds}")
    image = _data_uri(image_path, size)
    try:
        result = xai.client(timeout=360).video.generate(
            prompt=f"{prompt.strip()}\n\n{MOTION}",
            model=s.xai_video_model,
            image_url=image,
            duration=duration_seconds,
            aspect_ratio=aspect or s.xai_video_aspect_ratio,
            resolution=s.xai_video_resolution,
        )
        url = result.url
    except Exception as exc:
        raise VideoGenerationError(xai.reason(exc)) from exc
    if not isinstance(url, str) or not url.startswith("https://"):
        raise VideoGenerationError("xAI did not return a valid HTTPS video URL")
    return ClipResult(_download(url, Path(output_path)), xai.cost(result))


def _download(url: str, target: Path, max_bytes: int = 250 * 1024 * 1024) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    try:
        with httpx.stream("GET", url, timeout=240, follow_redirects=True) as response:
            response.raise_for_status()
            with target.open("wb") as stream:
                for chunk in response.iter_bytes(chunk_size=1024 * 1024):
                    written += len(chunk)
                    if written > max_bytes:
                        raise VideoGenerationError("Generated video exceeded the download limit")
                    stream.write(chunk)
        cap = cv2.VideoCapture(str(target))
        readable = cap.isOpened() and cap.read()[0]
        cap.release()
        if not readable:
            raise VideoGenerationError("xAI returned a file that is not a playable video")
        return target
    except VideoGenerationError:
        target.unlink(missing_ok=True)
        raise
    except Exception as exc:
        target.unlink(missing_ok=True)
        raise VideoGenerationError(f"The xAI video could not be downloaded ({type(exc).__name__})") from exc
