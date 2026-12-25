"""Script generation + validation.

Authenticity rules enforced in code (not just in the prompt):
  * nostalgia scenes must cite verified fact ids, and only those supplied for this episode;
  * every number/year in a scene's narration or on-screen text must appear in a cited fact's claim
    (so prices, dates and counts can't be invented);
  * restricted-product words (tobacco, alcohol, hookah) are blocked outside documentary nightlife facts;
  * a new script must not be a near-duplicate of earlier ones (hooks and narration).
"""
from __future__ import annotations

import difflib
import random
import re
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Episode, Fact, FactStatus, Reel, Series
from .providers import llm
from ..studio import usage

TREND_SERIES = "TR"  # episodes started from AI Trend Intelligence
BEATS = ["hook", "time_transition", "nostalgia", "emotional", "engagement", "end_card"]
WORDS_PER_SEC = 2.5
RESTRICTED = re.compile(r"\b(smok\w*|cigarett\w*|tobacco|hookah\w*|sheesha|beer|whisk(?:e)?y|vodka|rum|alcohol\w*|liquor|drunk)\b", re.I)
NUM_TOKEN = re.compile(r"\d[\d,]*(?:\.\d+)?")


class ScriptValidationError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


# ------------------------------------------------------------------ fact selection
def select_facts(db: Session, episode: Episode, limit: int = 5) -> list[Fact]:
    if episode.fact_ids:
        rows = db.scalars(select(Fact).where(Fact.id.in_(episode.fact_ids))).all()
        by_id = {f.id: f for f in rows}
        facts = [by_id[i] for i in episode.fact_ids if i in by_id]
    else:
        q = select(Fact).where(Fact.status == FactStatus.verified.value)
        cats = episode.categories or episode.series.categories
        if cats:
            q = q.where(Fact.category.in_(cats))
        facts = list(db.scalars(q).all())
        lo, hi = episode.year_from or 2000, episode.year_to or 2017
        facts = [f for f in facts if f.year <= hi and (f.year_end or f.year) >= lo]
        if episode.series.code == "S01":
            facts.sort(key=lambda f: (f.scope != "mumbai", f.year))
        used = _recently_used(db, episode.series_id)
        facts.sort(key=lambda f: f.id in used)
        facts = sorted(facts[:limit], key=lambda f: f.year)
    unverified = [f.id for f in facts if f.status != FactStatus.verified.value]
    if unverified:
        raise ScriptValidationError([f"Pinned facts are not verified yet: {', '.join(unverified)}"])
    return facts[:6]


def _recently_used(db: Session, series_id: int, n: int = 6) -> set[str]:
    reels = db.scalars(select(Reel).join(Episode).where(Episode.series_id == series_id).order_by(Reel.id.desc()).limit(n)).all()
    return {fid for r in reels for fid in (r.fact_ids or [])}


def previous_scripts(db: Session, exclude_reel_id: int | None = None, n: int = 40, episode_id: int | None = None) -> list[dict]:
    """Scripts a new one must not duplicate: other episodes' reels, plus anything already published.
    Earlier unpublished takes of the *same* episode don't count (re-shooting an episode is allowed)."""
    q = select(Reel).order_by(Reel.id.desc()).limit(n)
    out = []
    for r in db.scalars(q).all():
        if r.id == exclude_reel_id or not r.script:
            continue
        if episode_id is not None and r.episode_id == episode_id and r.status != "published":
            continue
        out.append(r.script)
    return out


# ------------------------------------------------------------------ helpers
def year_label(f: Fact) -> str:
    if f.year_end and f.year_end != f.year:
        if f.year % 10 == 0 and f.year_end - f.year >= 8:
            return f"{f.year}s"
        return f"{f.year}–{f.year_end}"
    return str(f.year)


def estimate_duration(scene: dict) -> float:
    beat = scene["beat"]
    if beat == "time_transition":
        return 3.4
    if beat == "end_card":
        return 2.8
    words = len(scene.get("narration", "").split())
    d = words / WORDS_PER_SEC + 0.9
    if beat == "hook":
        return min(3.4, max(2.6, d))
    return min(8.5, max(3.4, d))


def total_duration(script: dict) -> float:
    return sum(estimate_duration(s) for s in script["scenes"])


def _numbers(text: str) -> set[str]:
    text = re.sub(r"\d", lambda m: str(int(m.group())), text or "")  # Devanagari digits count as numbers too
    return {t.replace(",", "").rstrip(".") for t in NUM_TOKEN.findall(text)}


# ------------------------------------------------------------------ validation
def validate(script: dict, facts: Iterable[Fact], previous: list[dict] | None = None) -> list[str]:
    facts_by_id = {f.id: f for f in facts}
    errors: list[str] = []
    scenes = script.get("scenes") or []
    beats = [s.get("beat") for s in scenes]
    n_nost = beats.count("nostalgia")
    expected = ["hook", "time_transition"] + ["nostalgia"] * n_nost + ["emotional", "engagement", "end_card"]
    if beats != expected:
        errors.append(f"Beat order must be hook, time_transition, 4-6 nostalgia, emotional, engagement, end_card (got {beats})")
    if not 4 <= n_nost <= 6:
        errors.append(f"Need 4-6 nostalgia scenes, got {n_nost}")
    target_year = str(script.get("target_year", ""))
    for i, sc in enumerate(scenes):
        where = f"scene {i + 1} ({sc.get('beat')})"
        text_all = f"{sc.get('narration', '')} {sc.get('on_screen_text', '')}"
        if sc.get("beat") not in ("end_card",) and not sc.get("narration", "").strip():
            errors.append(f"{where}: narration is empty")
        cited = sc.get("fact_ids") or []
        unknown = [c for c in cited if c not in facts_by_id]
        if unknown:
            errors.append(f"{where}: cites facts that are not verified for this episode: {unknown}")
        if sc.get("beat") == "nostalgia" and not cited:
            errors.append(f"{where}: nostalgia scenes must cite at least one verified fact")
        allowed = set()
        for c in cited:
            if c in facts_by_id:
                f = facts_by_id[c]
                allowed |= _numbers(f.claim) | {str(f.year)} | ({str(f.year_end)} if f.year_end else set())
                allowed |= _numbers(year_label(f))
        if sc.get("beat") in ("time_transition", "hook", "emotional", "engagement", "end_card"):
            allowed |= {target_year}
        if sc.get("beat") == "end_card":
            allowed |= _numbers(sc.get("on_screen_text", ""))  # "PART 02"
        stray = {n for n in _numbers(text_all) if n not in allowed and not (len(n) <= 2 and sc.get("beat") == "end_card")}
        if stray:
            errors.append(f"{where}: numbers not supported by cited facts: {sorted(stray)}")
        if RESTRICTED.search(text_all) and not any(facts_by_id.get(c) and facts_by_id[c].category == "nightlife" for c in cited):
            errors.append(f"{where}: mentions a restricted product outside a documentary nightlife fact")
    if scenes and len(scenes[0].get("narration", "").split()) > 12:
        errors.append("Hook must be 12 words or fewer (it has to land in ~3 seconds)")
    dur = total_duration(script) if scenes else 0
    if not 30 <= dur <= 60:
        errors.append(f"Estimated duration {dur:.1f}s is outside 30-60s")
    for prev in previous or []:
        if not prev.get("scenes"):
            continue
        if difflib.SequenceMatcher(None, _flat(script), _flat(prev)).ratio() > 0.72:
            errors.append(f"Too similar to an earlier script ('{prev.get('title', '?')}')")
            break
        if scenes and prev["scenes"][0].get("narration", "").strip().lower() == scenes[0].get("narration", "").strip().lower():
            errors.append("Hook repeats an earlier episode's hook")
            break
    return errors


def _flat(script: dict) -> str:
    return " ".join(s.get("narration", "") for s in script.get("scenes", [])).lower()


# ------------------------------------------------------------------ offline writer
HOOKS = {  # (spoken hook, on-screen text, motif)
    "nokia": [("Remember when your phone's best feature was Snake?", "BEFORE SMARTPHONES...", "snake_game"),
              ("Remember when a phone just had to survive the fall?", "IT SURVIVED EVERY FALL", "keypad_phone"),
              ("Before smartphones, this was the dream.", "THE DREAM PHONE", "keypad_phone")],
    "telecom": [("Remember counting your balance before every call?", "COUNTING EVERY RUPEE", "phone_screen")],
    "smartphone": [("Remember the first time you touched a touchscreen?", "THE FIRST TOUCH", "smartphone")],
    "kids-tv": [("Remember racing home before the cartoons started?", "RACE HOME. TV ON.", "tv_set")],
    "sitcom": [("Remember when the whole family watched one show together?", "ONE TV. WHOLE FAMILY.", "tv_set")],
    "pc-games": [("Remember begging for one more hour on the computer?", "JUST ONE MORE HOUR", "crt_monitor")],
    "infrastructure": [("Remember Mumbai before this changed everything?", "MUMBAI, BEFORE", "sea_link")],
    "metro": [("Remember when Andheri to Ghatkopar took forever?", "ANDHERI TO GHATKOPAR", "local_train")],
    "_default": [("Remember how life felt before everything went online?", "BEFORE EVERYTHING WENT ONLINE", "memory_card"),
                 ("Close your eyes. Can you hear the dial tone?", "HEAR THE DIAL TONE?", "memory_card")],
}
EMOTIONAL = {
    "technology": ["We didn't have unlimited data. We had recharge cards, ringtones, and all the time in the world.",
                   "Every message felt precious, because every message cost something."],
    "television": ["One TV, one remote, and the whole family arguing over the channel.",
                   "No streaming, no skipping. Just waiting all week for the next episode."],
    "mumbai": ["The city kept changing. We kept making memories in it.",
               "Different roads, same city, same friends."],
    "_default": ["Life was slower then. Somehow, it felt fuller.", "No feeds. No stories. Just us."],
}
ENGAGEMENT = {
    "technology": "What was your first phone? Drop the model in the comments.",
    "television": "Which show did you rush home for? Tell us below.",
    "games": "Which game stole your evenings? Comment below.",
    "mumbai": "What's your favourite Mumbai memory from back then? Comment below.",
    "_default": "If you remember this era, comment your favourite memory.",
}
HASHTAGS = {
    "_base": ["#TimeMachineIndia", "#Nostalgia", "#2000sKids", "#IndiaNostalgia", "#GoBackInTime"],
    "technology": ["#RetroTech", "#OldPhones", "#90sKids"],
    "nokia": ["#Nokia", "#KeypadPhone"],
    "television": ["#IndianTV", "#ChildhoodMemories"],
    "games": ["#RetroGaming", "#PCGaming"],
    "mumbai": ["#Mumbai", "#MumbaiMemories", "#Bombay"],
}


def _pick(rng: random.Random, options: list, used: set[str], key=lambda x: x) -> object:
    fresh = [o for o in options if key(o).lower() not in used]
    return rng.choice(fresh or options)


def offline_script(episode: Episode, series: Series, facts: list[Fact], previous: list[dict], next_part: int) -> dict:
    rng = random.Random(episode.id * 7919 + len(previous))
    used_hooks = {p["scenes"][0].get("narration", "").lower() for p in previous if p.get("scenes")}
    tags = [t for f in facts for t in (f.tags or [])]
    hook_pool = [h for t in tags for h in HOOKS.get(t, [])] or HOOKS["_default"]
    hook, hook_screen, hook_motif = _pick(rng, hook_pool, used_hooks, key=lambda h: h[0])
    main_cat = max(set(f.category for f in facts), key=[f.category for f in facts].count)
    target = episode.focus_year or min(f.year for f in facts)
    scenes = [
        {"beat": "hook", "narration": hook, "on_screen_text": hook_screen,
         "fact_ids": [], "motif": hook_motif,
         "motif_params": {"screen": "12:00", "body": "#8a3b2f", "tilt": 7} if hook_motif == "keypad_phone"
         else next((f.motif_params for f in facts if f.motif == hook_motif), {})},
        {"beat": "time_transition", "narration": f"Rewind. It's {target}.", "on_screen_text": f"REWIND TO {target}", "fact_ids": []},
    ]
    for f in facts:
        scenes.append({"beat": "nostalgia", "narration": f.narration or f.claim, "on_screen_text": f.headline or f.title.upper(),
                       "kicker": year_label(f), "fact_ids": [f.id], "motif": f.motif, "motif_params": f.motif_params or {}})
    scenes.append({"beat": "emotional", "narration": rng.choice(EMOTIONAL.get(main_cat, EMOTIONAL["_default"])),
                   "on_screen_text": "", "fact_ids": [], "motif": "sea_promenade"})
    eng = ENGAGEMENT.get(main_cat, ENGAGEMENT["_default"])
    scenes.append({"beat": "engagement", "narration": eng, "on_screen_text": eng.split("?")[0].upper() + "?" if "?" in eng else eng.upper(),
                   "fact_ids": [], "motif": "comment_bubble"})
    scenes.append({"beat": "end_card", "narration": "", "on_screen_text": f"PART {next_part:02d} COMING NEXT", "fact_ids": []})
    script = {"title": f"{series.title}: {episode.title}", "target_year": target, "engine": "offline-template", "scenes": scenes}
    # trim to fit 60s: drop the longest nostalgia scene while over budget and > 4 remain
    while total_duration(script) > 59 and sum(s["beat"] == "nostalgia" for s in scenes) > 4:
        idx = max((i for i, s in enumerate(scenes) if s["beat"] == "nostalgia"), key=lambda i: len(scenes[i]["narration"]))
        scenes.pop(idx)
    script["caption"], script["hashtags"] = build_caption(script, episode, series, facts)
    return script


def build_caption(script: dict, episode: Episode, series: Series, facts: list[Fact]) -> tuple[str, list[str]]:
    cited = {fid for s in script["scenes"] for fid in s.get("fact_ids", [])}
    lines = [f"{series.title} · Part {episode.number}: {episode.title}", "", script["scenes"][0]["narration"], ""]
    for f in facts:
        if f.id in cited:
            lines.append(f"▸ {year_label(f)}: {f.title}")
    lines += ["", script["scenes"][-2]["narration"], "",
              "Facts checked against public sources (research log available on request). Visuals are original AI-assisted illustrations; no brand logos used."]
    tags = list(HASHTAGS["_base"])
    for key in [f.category for f in facts] + [t for f in facts for t in f.tags or []]:
        for h in HASHTAGS.get(key, []):
            if h not in tags:
                tags.append(h)
    return "\n".join(lines), tags[:12]


# ------------------------------------------------------------------ LLM writer
SYSTEM = """You are the head writer of TIME MACHINE INDIA, an Instagram Reels series that helps Indians (especially Mumbaikars) relive 2000-2017.
Write in warm, conversational Indian English. Short punchy lines meant to be heard. No hashtags in narration. No emojis in narration.
HARD RULES:
- Use ONLY the verified facts provided. Every nostalgia scene cites fact ids from the list.
- Every number, date, price or count you write must appear in the cited fact's claim. Never invent prices, dates, availability or events.
- Respect each fact's scope: don't call a global fact India-specific or a national fact Mumbai-specific.
- No copyrighted lyrics, theme songs, dialogues or character names beyond the show/product name itself.
- Never promote tobacco, hookah, alcohol or other restricted products.
- Output a single JSON object, nothing else."""


LANGUAGES = {"en": "Indian English", "hi": "conversational Hindi in Devanagari script", "mr": "conversational Marathi in Devanagari script"}


def llm_script(episode: Episode, series: Series, facts: list[Fact], previous: list[dict], next_part: int,
               feedback: list[str] | None = None) -> dict:
    fact_lines = "\n".join(
        f'- id="{f.id}" year="{year_label(f)}" scope={f.scope} headline="{f.headline}" claim="{f.claim}" suggested_line="{f.memory_line}"'
        for f in facts)
    prev_hooks = [p["scenes"][0].get("narration", "") for p in previous[:15] if p.get("scenes")]
    target = episode.focus_year or min(f.year for f in facts)
    user = f"""Series: {series.title} — {series.theme}
Episode {episode.number}: {episode.title}. {episode.brief}
Target year for the time-travel beat: {target}

VERIFIED FACTS (use 4-6, in chronological order):
{fact_lines}

Earlier hooks you must NOT reuse or paraphrase closely: {prev_hooks}

Return JSON:
{{"title": str, "target_year": {target},
  "scenes": [
    {{"beat":"hook","narration":"<=12 words, a question or bold line","on_screen_text":"<=6 words","fact_ids":[],"visual":"scene description"}},
    {{"beat":"time_transition","narration":"e.g. Rewind. It's {target}.","on_screen_text":"REWIND TO {target}","fact_ids":[]}},
    {{"beat":"nostalgia","narration":"1-2 short sentences","on_screen_text":"<=4 words headline","kicker":"year label","fact_ids":["<id>"],"visual":"scene description (no text/logos/people likeness)"}},
    ... 4 to 6 nostalgia scenes ...,
    {{"beat":"emotional","narration":"a relatable line that makes viewers remember their own life","on_screen_text":"","fact_ids":[],"visual":"..."}},
    {{"beat":"engagement","narration":"invite a comment","on_screen_text":"short question","fact_ids":[],"visual":"..."}},
    {{"beat":"end_card","narration":"","on_screen_text":"PART {next_part:02d} COMING NEXT","fact_ids":[]}}
  ],
  "caption": "Instagram caption, 3-6 short lines, may use 1-3 emojis",
  "hashtags": ["#TimeMachineIndia", "... up to 12 total"]}}
Total spoken words across scenes: 90-130 (30-60 seconds)."""
    if feedback:
        user += "\n\nYour previous draft failed validation. Fix these problems:\n- " + "\n- ".join(feedback)
    system = SYSTEM
    if episode.language != "en":
        system += (f"\n- Write title, narration, on_screen_text, kicker and caption in {LANGUAGES[episode.language]}, not English. "
                   "Use the digits 0-9. Keep 'visual', beat names and fact ids in English.")
    if series.code == TREND_SERIES:
        system += "\n- This series covers any Indian memory from the 1940s to 2017, not only 2000-2017."
    data = usage.text(system, user, area="series")
    data["engine"] = llm.engine_label()
    data.setdefault("target_year", target)
    motif_by_fact = {f.id: (f.motif, f.motif_params or {}) for f in facts}
    for sc in data.get("scenes", []):
        if sc.get("fact_ids") and sc["fact_ids"][0] in motif_by_fact:
            sc.setdefault("motif", motif_by_fact[sc["fact_ids"][0]][0])
            sc.setdefault("motif_params", motif_by_fact[sc["fact_ids"][0]][1])
    return data


def write_script(db: Session, episode: Episode, reel_id: int | None = None) -> tuple[dict, list[Fact], list[str]]:
    """Returns (script, facts used, warnings). Raises ScriptValidationError if nothing valid can be produced."""
    facts = select_facts(db, episode)
    if "mumbai" in episode.series.title.lower():
        local = sum(f.scope == "mumbai" for f in facts)
        if local < 2:
            raise ScriptValidationError([
                f"'{episode.series.title}' episodes need at least 2 verified Mumbai-specific facts; '{episode.title}' has {local}. "
                "Verify Mumbai facts in the Research Studio; national facts alone would mislabel the episode."])
    if len(facts) < 4:
        raise ScriptValidationError([
            f"Only {len(facts)} verified fact(s) match '{episode.title}'. Verify at least 4 in the Research Studio "
            "(or pin fact ids on the episode) before generating. Nothing is invented to fill the gap."])
    series = episode.series
    previous = previous_scripts(db, reel_id, episode_id=episode.id)
    next_part = episode.number + 1
    warnings: list[str] = []
    if llm.engine_label() != "offline":
        feedback = None
        for _ in range(2):
            try:
                script = llm_script(episode, series, facts, previous, next_part, feedback)
            except (llm.LLMError, llm.LLMUnavailable, KeyError, ValueError) as e:
                warnings.append(f"LLM call failed: {e}; used the offline writer instead.")
                feedback = None
                break
            errs = validate(script, facts, previous)
            if not errs:
                if not script.get("caption"):
                    script["caption"], script["hashtags"] = build_caption(script, episode, series, facts)
                return script, facts, warnings
            feedback = errs
        if feedback:
            warnings.append(f"LLM drafts failed validation ({'; '.join(feedback)}); used the offline writer instead.")
    if episode.language != "en":
        raise ScriptValidationError([f"The {LANGUAGES[episode.language].split(' in ')[0]} script needs a working AI provider: the built-in writer is English only. "
                                     + " ".join(warnings)])
    script = offline_script(episode, series, facts, previous, next_part)
    errs = validate(script, facts, previous)
    if errs:
        raise ScriptValidationError(errs)
    return script, facts, warnings
