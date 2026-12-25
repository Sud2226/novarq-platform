"""Scene image generation: OpenAI Images, xAI Grok Imagine, or the built-in procedural illustrator."""
from __future__ import annotations

import base64

import cv2
import httpx
import numpy as np

from ...config import get_settings
from ..art import procedural
from . import xai

STYLE = (
    "Vertical 9:16 cinematic illustration, nostalgic India in the 2000s, warm film colour grade, soft grain, "
    "gentle depth of field, painterly but detailed. Leave the top quarter calm for a headline. "
    "Strictly: no text, no letters, no logos, no brand marks, no real people's likenesses, no celebrities, "
    "no copyrighted characters, no TV or film stills, no tobacco or alcohol."
)


class ImageError(RuntimeError):
    pass


class ImageRefused(ImageError):
    """This one picture could not be made (e.g. a content check); other scenes may still work."""


def engine_label() -> str:
    s = get_settings()
    return {"openai": f"openai:{s.openai_image_model}", "xai": f"xai:{s.xai_image_model}"}.get(s.resolved_images(), "procedural")


def fit_to_canvas(img: np.ndarray) -> np.ndarray:
    """Crop/resize any image to the 1296x2304 scene canvas (9:16, with camera headroom)."""
    h, w = img.shape[:2]
    target = procedural.W / procedural.H
    if w / h > target:
        nw = int(h * target)
        x0 = (w - nw) // 2
        img = img[:, x0:x0 + nw]
    else:
        nh = int(w / target)
        y0 = (h - nh) // 2
        img = img[y0:y0 + nh]
    return cv2.resize(img, (procedural.W, procedural.H), interpolation=cv2.INTER_CUBIC)


def _decode(data: bytes) -> np.ndarray:
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ImageError("could not decode image")
    return fit_to_canvas(img)


def xai_image(prompt: str) -> tuple[np.ndarray, float | None]:
    """Returns (image, cost in USD when xAI reports it)."""
    s = get_settings()
    if not s.xai_api_key:
        raise ImageError("Grok images are selected but XAI_API_KEY is not configured")
    try:
        r = xai.client(timeout=240).image.sample(
            prompt=f"{prompt}\n\n{STYLE}", model=s.xai_image_model, image_format="base64",
            aspect_ratio="9:16", resolution=s.xai_image_resolution)
        data = r.base64
    except Exception as exc:
        kind = ImageError if xai.is_account_error(exc) else ImageRefused
        raise kind(xai.reason(exc)) from exc
    return _decode(base64.b64decode(data.split(",", 1)[-1])), xai.cost(r)


def openai_image(prompt: str, client: httpx.Client | None = None) -> np.ndarray:
    s = get_settings()
    own = client is None
    client = client or httpx.Client(timeout=240)
    try:
        r = client.post(
            "https://api.openai.com/v1/images/generations",
            headers={"Authorization": f"Bearer {s.openai_api_key}"},
            json={"model": s.openai_image_model, "prompt": f"{prompt}\n\n{STYLE}", "size": s.openai_image_size,
                  "quality": s.openai_image_quality, "n": 1},
        )
        if r.status_code >= 400:
            raise ImageError(f"OpenAI Images {r.status_code}: {r.text[:400]}")
        b64 = r.json()["data"][0]["b64_json"]
        return _decode(base64.b64decode(b64))
    finally:
        if own:
            client.close()


def scene_image(scene: dict, seed: int, area: str = "series") -> tuple[np.ndarray, str, dict]:
    """A picture for a series or trend scene. Every paid request is written down."""
    from ...studio import usage

    paid = get_settings().resolved_images() in ("openai", "xai") and bool(scene.get("image_prompt"))
    try:
        img, engine, info = _scene_image(scene, seed)
    except ImageError as exc:
        usage.record("image", engine_label(), None, "", error=str(exc), area=area)
        raise
    if paid:
        usage.record("image", engine_label(), None, "", estimate=usage.image_price(), actual=info.get("cost_usd"), error=info.get("warning", ""), area=area)
    return img, engine, info


def _scene_image(scene: dict, seed: int) -> tuple[np.ndarray, str, dict]:
    """Returns (BGR image at canvas size, engine used, {"cost_usd", "warning"} when there is something to report)."""
    engine, info = get_settings().resolved_images(), {}
    if engine == "openai" and scene.get("image_prompt"):
        return openai_image(scene["image_prompt"]), engine_label(), info
    if engine == "xai" and scene.get("image_prompt"):
        try:
            img, usd = xai_image(scene["image_prompt"])
            return img, engine_label(), {"cost_usd": usd} if usd is not None else info
        except ImageRefused as exc:
            info = {"warning": f"scene {scene.get('idx', 0) + 1}: {exc}; used the built-in illustrator"}
    img = procedural.render_scene(scene.get("motif", "memory_card"), scene.get("motif_params") or {},
                                  scene.get("palette", "dusk"), seed)
    return img, "procedural", info


# ------------------------------------------------------------------ any subject, any shape (universal studio)
ASPECTS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "4:5": (1080, 1350), "3:4": (1080, 1440), "4:3": (1440, 1080)}
NO_TEXT = "No text, letters, captions, watermarks or logos in the picture."


def crop_to(img: np.ndarray, aspect: str) -> np.ndarray:
    w, h = ASPECTS[aspect]
    ih, iw = img.shape[:2]
    cw, ch = min(iw, round(ih * w / h)), min(ih, round(iw * h / w))
    x, y = (iw - cw) // 2, (ih - ch) // 2
    return img[y:y + ch, x:x + cw]


def available() -> bool:
    return get_settings().resolved_images() in ("openai", "xai")


def create(prompt: str, aspect: str = "9:16", resolution: str = "1k", references: list[bytes] | None = None,
           client: httpx.Client | None = None) -> tuple[np.ndarray, float | None]:
    """One new picture, or an edit of the reference pictures. Never falls back to stand-in art."""
    s, engine = get_settings(), get_settings().resolved_images()
    if not available():
        raise ImageError("Connect an image provider (xAI or OpenAI) to generate pictures. You can also upload one or use an archive photo.")
    if engine == "xai":
        if not s.xai_api_key:
            raise ImageError("Grok images are selected but XAI_API_KEY is not configured")
        extra = {"image_urls": ["data:image/jpeg;base64," + base64.b64encode(r).decode() for r in references[:5]]} if references else {}
        try:
            r = xai.client(timeout=300).image.sample(prompt=prompt, model=s.xai_image_model, image_format="base64",
                                                     aspect_ratio="3:4" if aspect == "4:5" else aspect, resolution=resolution, **extra)
            data = r.base64
        except Exception as exc:
            raise (ImageError if xai.is_account_error(exc) else ImageRefused)(xai.reason(exc)) from exc
        raw, usd = base64.b64decode(data.split(",", 1)[-1]), xai.cost(r)
    else:
        w, h = ASPECTS[aspect]
        size = "1024x1024" if w == h else "1536x1024" if w > h else "1024x1536"
        own = client is None
        client = client or httpx.Client(timeout=300)
        try:
            head, body = {"Authorization": f"Bearer {s.openai_api_key}"}, {"model": s.openai_image_model, "prompt": prompt, "size": size, "quality": s.openai_image_quality}
            if references:
                res = client.post("https://api.openai.com/v1/images/edits", headers=head, data=body, files=[("image[]", (f"{i}.jpg", b, "image/jpeg")) for i, b in enumerate(references[:5])])
            else:
                res = client.post("https://api.openai.com/v1/images/generations", headers=head, json={**body, "n": 1})
        finally:
            if own:
                client.close()
        if res.status_code >= 400:
            why = {401: "OpenAI rejected the API key", 429: "OpenAI credit or rate limit reached"}.get(res.status_code, f"OpenAI refused the request (HTTP {res.status_code})")
            raise (ImageError if res.status_code in (401, 403, 429) else ImageRefused)(why)
        raw, usd = base64.b64decode(res.json()["data"][0]["b64_json"]), None
    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ImageRefused("The provider returned an unreadable picture")
    return crop_to(img, aspect), usd
