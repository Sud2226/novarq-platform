"""Choices the studio offers. Data, not logic: add a style or language here and every screen shows it."""
from __future__ import annotations

LANGUAGES = {"en": "English", "hi": "Hindi", "mr": "Marathi", "ta": "Tamil", "te": "Telugu", "bn": "Bengali", "gu": "Gujarati", "es": "Spanish", "fr": "French", "de": "German", "pt": "Portuguese"}
FORMATS = {
    "reel": {"label": "AI Reel / Video", "aspect": "9:16", "hint": "A story with scenes, voice, music and subtitles"},
    "image": {"label": "AI Image", "aspect": "4:5", "hint": "One picture or several variations. No script needed"},
    "carousel": {"label": "Carousel", "aspect": "4:5", "hint": "Swipeable slides with accurate text"},
    "story": {"label": "Instagram Story", "aspect": "9:16", "hint": "A few full-screen frames"},
    "package": {"label": "Complete Content Package", "aspect": "9:16", "hint": "Reel, picture, carousel, story and captions from one idea"},
}
ASPECTS = {"9:16": "Vertical 1080 x 1920", "16:9": "Horizontal 1920 x 1080", "1:1": "Square 1080 x 1080", "4:5": "Portrait 1080 x 1350", "3:4": "Portrait 1080 x 1440", "4:3": "Landscape 1440 x 1080"}
DURATIONS = [15, 30, 45, 60, 90]
LONG_DURATIONS = [120, 300, 600, 900, 1800]  # written and rendered in chapters
PLATFORMS = ["Instagram", "YouTube Shorts", "YouTube", "Facebook", "LinkedIn", "WhatsApp"]
TONES = ["Inspiring", "Emotional", "Nostalgic", "Educational", "Funny", "Professional", "Dramatic", "Friendly"]
STYLES = {
    "cinematic": ("Cinematic", "cinematic film still, dramatic natural light, shallow depth of field, rich colour grade"),
    "documentary": ("Cinematic documentary", "cinematic documentary photograph, natural light, honest everyday detail, subtle film grain"),
    "photorealistic": ("Photorealistic", "photorealistic, sharp detail, true-to-life colour and light"),
    "historical": ("Historical recreation", "period-accurate historical recreation, correct clothing, vehicles and streets for the time, no modern objects"),
    "vintage": ("Vintage", "vintage photograph look, faded warm colours, soft focus, film grain"),
    "business": ("Business graphic", "clean professional corporate visual, modern office or abstract finance shapes, plenty of empty space"),
    "product": ("Product advertisement", "premium product advertising photograph, studio lighting, uncluttered background, empty space for text"),
    "infographic": ("Infographic background", "simple flat icons and shapes arranged clearly, muted background, large empty areas for text"),
    "educational": ("Educational illustration", "clear friendly educational illustration, simple shapes, easy to understand"),
    "anime": ("Anime", "original anime-style illustration, expressive light, detailed background"),
    "3d": ("3D artwork", "polished 3D render, soft global light, rounded forms"),
    "watercolour": ("Watercolour", "hand-painted watercolour on textured paper, soft edges"),
}
LIGHTING = ["Natural", "Golden hour", "Soft studio", "Dramatic", "Neon night", "Overcast", "Candlelight"]
COMPOSITIONS = ["Rule of thirds", "Centred", "Wide establishing shot", "Close-up", "Top-down", "Empty space at top", "Empty space at bottom"]
PALETTES = ["Natural", "Warm amber", "Cool blue", "Teal and orange", "Pastel", "Monochrome", "Vibrant"]
CAMERAS = {"push_in": "Push in", "pull_out": "Pull out", "pan_left": "Pan left", "pan_right": "Pan right", "tilt_up": "Tilt up", "tilt_down": "Tilt down", "drift": "Gentle drift", "still": "Still"}
TRANSITIONS = {"cut": "Cut", "crossfade": "Crossfade", "whip": "Whip pan", "flash": "Flash", "slide": "Slide", "zoom": "Zoom"}
EMOTIONS = ["natural", "warm", "calm", "excited", "sad", "dramatic"]
MOODS = {"nostalgic": (0, 78), "uplifting": (1, 100), "calm": (1, 68), "dramatic": (2, 84), "energetic": (2, 116)}  # progression, beats per minute
RESOLUTIONS = {"1k": "Standard (1K)", "2k": "High (2K)"}


def public() -> dict:
    return {"languages": LANGUAGES, "formats": FORMATS, "aspects": ASPECTS, "durations": DURATIONS, "long_durations": LONG_DURATIONS, "platforms": PLATFORMS, "tones": TONES, "styles": {k: v[0] for k, v in STYLES.items()}, "lighting": LIGHTING,
            "compositions": COMPOSITIONS, "palettes": PALETTES, "cameras": CAMERAS, "transitions": TRANSITIONS, "emotions": EMOTIONS, "moods": list(MOODS), "resolutions": RESOLUTIONS}
