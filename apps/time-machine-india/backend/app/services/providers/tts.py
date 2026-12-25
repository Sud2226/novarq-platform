"""Voiceover: ElevenLabs (recommended) or OpenAI speech. Returns MP3 bytes."""
from __future__ import annotations

import httpx

from ...config import get_settings

NARRATOR = ("Warm, nostalgic Indian-English narrator in their early thirties, conversational and unhurried, "
            "smiling through the memories; light emphasis on years and names.")


class TTSError(RuntimeError):
    pass


MULTILINGUAL_V2 = {"en", "hi", "ta", "es", "fr", "de", "pt"}  # other studio languages use the newer model
LANGUAGE_NAMES = {"hi": "Hindi", "mr": "Marathi", "ta": "Tamil", "te": "Telugu", "bn": "Bengali", "gu": "Gujarati", "es": "Spanish", "fr": "French", "de": "German", "pt": "Portuguese"}
EMOTIONS = {"natural": (0.5, 0.0), "warm": (0.45, 0.2), "excited": (0.3, 0.5), "sad": (0.4, 0.4), "dramatic": (0.3, 0.6), "calm": (0.7, 0.0)}


def _voice_settings(model: str, speed: float, emotion: str) -> dict:
    stability, style = EMOTIONS.get(emotion, EMOTIONS["natural"])
    if "v3" in model:  # accepts only 0, 0.5 or 1
        return {"stability": 0.0 if stability <= 0.3 else 0.5, "speed": speed}
    return {"stability": stability, "similarity_boost": 0.75, "style": style, "speed": speed}


def list_voices(client: httpx.Client | None = None) -> list[dict]:
    s, engine = get_settings(), get_settings().resolved_tts()
    if engine == "openai":
        return [{"id": v, "name": v.title(), "gender": g, "accent": "", "preview_url": ""} for v, g in (("coral", "female"), ("nova", "female"), ("onyx", "male"), ("ash", "male"))]
    if engine != "elevenlabs":
        return []
    with client or httpx.Client(timeout=30) as http:
        r = http.get("https://api.elevenlabs.io/v2/voices", params={"page_size": 100}, headers={"xi-api-key": s.elevenlabs_api_key})
    if r.status_code >= 400:
        raise TTSError("ElevenLabs rejected the key for listing voices: allow 'Voices: Read' for it" if r.status_code in (401, 403) else f"ElevenLabs answered HTTP {r.status_code}")
    return [{"id": v["voice_id"], "name": v.get("name", ""), "gender": (v.get("labels") or {}).get("gender", ""), "accent": (v.get("labels") or {}).get("accent", ""),
             "preview_url": v.get("preview_url") or ""} for v in r.json().get("voices", [])]


def transcribe(data: bytes, name: str, client: httpx.Client | None = None) -> str:
    s = get_settings()
    if not s.elevenlabs_api_key:
        raise TTSError("Turning speech into text needs an ElevenLabs key")
    with client or httpx.Client(timeout=300) as http:
        r = http.post("https://api.elevenlabs.io/v1/speech-to-text", headers={"xi-api-key": s.elevenlabs_api_key}, data={"model_id": s.elevenlabs_stt_model}, files={"file": (name, data)})
    if r.status_code >= 400:
        raise TTSError(f"ElevenLabs couldn't transcribe this file (HTTP {r.status_code})")
    return r.json().get("text", "")


def engine_label() -> str:
    s = get_settings()
    e = s.resolved_tts()
    return {"elevenlabs": f"elevenlabs:{s.elevenlabs_model_id}", "openai": f"openai:{s.openai_tts_model}"}.get(e, "none")


def synthesize(text: str, client: httpx.Client | None = None, language: str = "en",
               voice: str = "", speed: float = 1.0, emotion: str = "") -> bytes | None:
    s = get_settings()
    engine = s.resolved_tts()
    if engine == "none" or not text.strip():
        return None
    own = client is None
    client = client or httpx.Client(timeout=120)
    try:
        if engine == "elevenlabs":
            model = s.elevenlabs_model_id if language in MULTILINGUAL_V2 else s.elevenlabs_model_id_marathi
            r = client.post(
                f"https://api.elevenlabs.io/v1/text-to-speech/{voice or s.elevenlabs_voice_id}",
                params={"output_format": "mp3_44100_128"},
                headers={"xi-api-key": s.elevenlabs_api_key},
                json={"text": text, "model_id": model, **({"voice_settings": _voice_settings(model, speed, emotion)} if emotion or speed != 1.0 else {})},
            )
        elif engine == "openai":
            r = client.post(
                "https://api.openai.com/v1/audio/speech",
                headers={"Authorization": f"Bearer {s.openai_api_key}"},
                json={"model": s.openai_tts_model, "voice": voice or s.openai_tts_voice, "speed": speed, "input": text,
                      "instructions": NARRATOR if language == "en" else NARRATOR.replace("Indian-English", LANGUAGE_NAMES.get(language, "Indian-English")), "response_format": "mp3"},
            )
        else:
            raise TTSError(f"Unknown TTS provider '{engine}'")
        if r.status_code >= 400:
            raise TTSError(f"{engine} TTS {r.status_code}: {r.text[:300]}")
        return r.content
    finally:
        if own:
            client.close()
