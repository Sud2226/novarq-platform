"""Voiceover: ElevenLabs (recommended) or OpenAI speech. Returns MP3 bytes."""
from __future__ import annotations

import httpx

from ...config import get_settings

NARRATOR = ("Warm, nostalgic Indian-English narrator in their early thirties, conversational and unhurried, "
            "smiling through the memories; light emphasis on years and names.")


class TTSError(RuntimeError):
    pass


def engine_label() -> str:
    s = get_settings()
    e = s.resolved_tts()
    return {"elevenlabs": f"elevenlabs:{s.elevenlabs_model_id}", "openai": f"openai:{s.openai_tts_model}"}.get(e, "none")


def synthesize(text: str, client: httpx.Client | None = None, language: str = "en") -> bytes | None:
    s = get_settings()
    engine = s.resolved_tts()
    if engine == "none" or not text.strip():
        return None
    own = client is None
    client = client or httpx.Client(timeout=120)
    try:
        if engine == "elevenlabs":
            r = client.post(
                f"https://api.elevenlabs.io/v1/text-to-speech/{s.elevenlabs_voice_id}",
                params={"output_format": "mp3_44100_128"},
                headers={"xi-api-key": s.elevenlabs_api_key},
                json={"text": text, "model_id": s.elevenlabs_model_id_marathi if language == "mr" else s.elevenlabs_model_id},
            )
        elif engine == "openai":
            r = client.post(
                "https://api.openai.com/v1/audio/speech",
                headers={"Authorization": f"Bearer {s.openai_api_key}"},
                json={"model": s.openai_tts_model, "voice": s.openai_tts_voice, "input": text,
                      "instructions": NARRATOR if language == "en" else NARRATOR.replace("Indian-English", {"hi": "Hindi", "mr": "Marathi"}[language]), "response_format": "mp3"},
            )
        else:
            raise TTSError(f"Unknown TTS provider '{engine}'")
        if r.status_code >= 400:
            raise TTSError(f"{engine} TTS {r.status_code}: {r.text[:300]}")
        return r.content
    finally:
        if own:
            client.close()
