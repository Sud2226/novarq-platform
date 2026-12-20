"""xAI Grok Imagine Video adapter.

This is a provider integration utility. The existing reel pipeline does not yet call it;
download generated media immediately because provider URLs may be temporary.
"""
from __future__ import annotations

from pathlib import Path

import httpx

from ...config import get_settings


class VideoGenerationError(RuntimeError):
    pass


def engine_label() -> str:
    s = get_settings()
    return f"xai:{s.xai_video_model}" if s.video_provider == "xai" else "disabled"


def generate_video_url(
    prompt: str,
    duration_seconds: int = 6,
    aspect_ratio: str | None = None,
    resolution: str | None = None,
) -> str:
    """Generate one clip and return the provider URL (do not persist this URL as the asset)."""
    s = get_settings()
    if s.video_provider != "xai":
        raise VideoGenerationError("Set VIDEO_PROVIDER=xai to enable xAI video generation")
    if not s.xai_api_key:
        raise VideoGenerationError("XAI_API_KEY is not configured")
    if not prompt or not prompt.strip():
        raise VideoGenerationError("A non-empty video prompt is required")
    if not 1 <= duration_seconds <= s.xai_video_max_duration_seconds:
        raise VideoGenerationError(
            f"duration_seconds must be between 1 and {s.xai_video_max_duration_seconds}"
        )
    try:
        from xai_sdk import Client

        client = Client(api_key=s.xai_api_key, timeout=360)
        result = client.video.generate(
            prompt=prompt.strip(),
            model=s.xai_video_model,
            duration=duration_seconds,
            aspect_ratio=aspect_ratio or s.xai_video_aspect_ratio,
            resolution=resolution or s.xai_video_resolution,
        )
        url = getattr(result, "url", None)
        if not isinstance(url, str) or not url.startswith("https://"):
            raise VideoGenerationError("xAI did not return a valid HTTPS video URL")
        return url
    except VideoGenerationError:
        raise
    except Exception as exc:
        raise VideoGenerationError(f"xAI video request failed ({type(exc).__name__})") from exc


def generate_and_download(
    prompt: str,
    output_path: str | Path,
    duration_seconds: int = 6,
    max_download_bytes: int = 250 * 1024 * 1024,
) -> Path:
    """Generate a clip and stream it to durable local storage; never return the temporary URL."""
    url = generate_video_url(prompt, duration_seconds=duration_seconds)
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    try:
        with httpx.stream("GET", url, timeout=240, follow_redirects=True) as response:
            response.raise_for_status()
            content_type = response.headers.get("content-type", "").lower()
            if content_type and not (content_type.startswith("video/") or "octet-stream" in content_type):
                raise VideoGenerationError("xAI download did not return a video content type")
            with target.open("wb") as stream:
                for chunk in response.iter_bytes(chunk_size=1024 * 1024):
                    written += len(chunk)
                    if written > max_download_bytes:
                        raise VideoGenerationError("Generated video exceeded the configured download limit")
                    stream.write(chunk)
        if written == 0:
            raise VideoGenerationError("xAI returned an empty video file")
        return target
    except VideoGenerationError:
        target.unlink(missing_ok=True)
        raise
    except Exception as exc:
        target.unlink(missing_ok=True)
        raise VideoGenerationError(f"xAI video download failed ({type(exc).__name__})") from exc
