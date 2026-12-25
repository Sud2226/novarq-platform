"""Script -> storyboard: per-scene visuals, palette, camera move, transition, typography, AI image prompt."""
from __future__ import annotations

from .scriptwriter import estimate_duration

MOTIF_PROMPTS = {
    "keypad_phone": "A classic early-2000s candy-bar keypad mobile phone (unbranded) on a college desk in Mumbai at golden hour, green monochrome screen glowing",
    "phone_screen": "Close-up of an unbranded feature phone's green monochrome screen showing an incoming-call icon, held in a hand on a Mumbai street at dusk",
    "missed_call": "Close-up of an unbranded early-2000s feature phone on a window sill of a Mumbai building at sunset, screen showing a missed-call icon",
    "snake_game": "Close-up of a pixel snake game on a green monochrome phone screen, thumbs on the keypad, cosy evening light",
    "big_number": "A busy Mumbai street at dusk where many people hold basic mobile phones, warm bokeh lights",
    "crt_monitor": "A beige CRT computer in a small Indian cyber cafe in the mid-2000s, rows of desks, late afternoon light",
    "tv_set": "An old CRT television in an Indian living room in the 2000s, family sofa, evening light, screen glowing with unrecognisable content",
    "smartphone": "A touchscreen smartphone held up on a Mumbai street at night, app grid glowing, neon reflections",
    "sea_link": "A cable-stayed sea bridge over Mumbai's bay at dusk, city lights, calm water",
    "local_train": "A Mumbai suburban train pulling into a platform at golden hour, commuters at the open doors, gentle motion blur",
    "sea_promenade": "Three friends sitting on a Mumbai sea wall at sunset, seen from behind, street lights curving along the bay",
    "comment_bubble": "A nostalgic flat-lay of a 2000s Indian teenager's desk: notebooks, a keypad phone, a cassette, a friendship band",
    "memory_card": "A faded instant photo of Mumbai in the 2000s lying on a wooden table, warm light",
}
NOSTALGIA_PALETTES = ["dusk", "teal", "plum", "golden", "monsoon", "dusk"]
NOSTALGIA_CAMERAS = ["push_in", "pan_right", "pull_out", "tilt_up", "pan_left", "drift"]
NOSTALGIA_TRANSITIONS = ["flash", "whip", "crossfade", "whip", "crossfade", "whip"]


def build(script: dict, series_code: str, episode_number: int, language: str = "en") -> dict:
    scenes = []
    n = 0
    for i, sc in enumerate(script["scenes"]):
        beat = sc["beat"]
        entry = {
            "idx": i, "beat": beat, "fact_ids": sc.get("fact_ids", []),
            "narration": sc.get("narration", ""), "headline": sc.get("on_screen_text", ""),
            "kicker": sc.get("kicker", ""), "duration": round(estimate_duration(sc), 2),
            "motif": sc.get("motif") or "memory_card", "motif_params": sc.get("motif_params") or {},
            "kind": "image",
        }
        if beat == "hook":
            entry.update(palette="night", camera="push_in", transition="cut")
        elif beat == "time_transition":
            entry.update(kind="portal", motif="portal", palette="plum", camera="still", transition="whip", headline="")
        elif beat == "nostalgia":
            entry.update(palette=NOSTALGIA_PALETTES[n % 6], camera=NOSTALGIA_CAMERAS[n % 6],
                         transition=NOSTALGIA_TRANSITIONS[n % 6])
            n += 1
        elif beat == "emotional":
            entry.update(palette="golden", camera="drift", transition="crossfade", motif=sc.get("motif") or "sea_promenade")
        elif beat == "engagement":
            entry.update(palette="teal", camera="push_in", transition="crossfade", motif=sc.get("motif") or "comment_bubble")
        elif beat == "end_card":
            entry.update(kind="end", motif="end_card", palette="night", camera="still", transition="crossfade")
        visual = sc.get("visual") or MOTIF_PROMPTS.get(entry["motif"], MOTIF_PROMPTS["memory_card"])
        entry["image_prompt"] = visual if entry["kind"] == "image" else ""
        entry["subtitle"] = entry["narration"] if beat not in ("time_transition", "end_card") else ""
        scenes.append(entry)
    return {
        "fps": 30, "width": 1080, "height": 1920,
        "target_year": script.get("target_year"),
        "language": language,
        "brand_label": f"{series_code} · PART {episode_number}",
        "next_label": next((s.get("on_screen_text") for s in script["scenes"] if s["beat"] == "end_card"), "COMING NEXT"),
        "tagline": "Some Memories Never Get Old. Let's Go Back.",
        "scenes": scenes,
    }
