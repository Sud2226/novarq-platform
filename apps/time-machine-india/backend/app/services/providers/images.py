"""Scene image generation: OpenAI Images API, or the built-in procedural illustrator."""
from __future__ import annotations

import base64

import cv2
import httpx
import numpy as np

from ...config import get_settings
from ..art import procedural

STYLE = (
    "Vertical 9:16 cinematic illustration, nostalgic India in the 2000s, warm film colour grade, soft grain, "
    "gentle depth of field, painterly but detailed. Leave the top quarter calm for a headline. "
    "Strictly: no text, no letters, no logos, no brand marks, no real people's likenesses, no celebrities, "
    "no copyrighted characters, no TV or film stills, no tobacco or alcohol."
)


class ImageError(RuntimeError):
    pass


def engine_label() -> str:
    s = get_settings()
    return f"openai:{s.openai_image_model}" if s.resolved_images() == "openai" else "procedural"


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
        arr = np.frombuffer(base64.b64decode(b64), np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            raise ImageError("could not decode image")
        return fit_to_canvas(img)
    finally:
        if own:
            client.close()


def scene_image(scene: dict, seed: int) -> tuple[np.ndarray, str]:
    """Returns (BGR image at canvas size, engine used)."""
    if get_settings().resolved_images() == "openai" and scene.get("image_prompt"):
        return openai_image(scene["image_prompt"]), engine_label()
    img = procedural.render_scene(scene.get("motif", "memory_card"), scene.get("motif_params") or {},
                                  scene.get("palette", "dusk"), seed)
    return img, "procedural"
