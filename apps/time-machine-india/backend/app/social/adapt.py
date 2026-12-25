"""One idea, different words for each platform. The AI may only use what the content already says."""
from __future__ import annotations

import json
import re

from sqlalchemy.orm import Session

from ..services.scriptwriter import _numbers
from ..studio import ai, catalog
from ..studio.models import StudioProject
from .models import Publication, PublicationTarget
from .platforms import LABELS, YOUTUBE_CATEGORIES
from .service import chapters

SHAPES = {
    "instagram": '{"caption": "first line that works before the \'more\' cut, then 2-5 short lines and one question", "hashtags": [5 to 10 specific ones]}',
    "youtube": '{"title": "clear, searchable, at most 70 characters, no clickbait", "description": "2-4 sentences with the main search words first, then a line inviting a comment", "tags": [8 to 15 search phrases without #], "hashtags": [up to 3], "category": "one id"}',
    "facebook": '{"title": "at most 60 characters", "caption": "conversational, 2-4 sentences, may invite sharing a memory or opinion", "hashtags": [up to 3]}',
}


def _tags(v, n: int) -> list[str]:
    return ["#" + re.sub(r"[\s#]+", "", str(t)) for t in v or [] if str(t).strip("# ")][:n] if isinstance(v, list) else []


def write(db: Session, p: Publication, targets: list[PublicationTarget], user: str, wish: str = "") -> int:
    project = db.get(StudioProject, p.source.get("id") or 0) if p.source.get("type") == "project" else None
    facts = [f["claim"] for f in ((project.research or {}).get("facts") or []) if f.get("use")] if project else []
    language = catalog.LANGUAGES.get(project.config.get("language", "en"), "English") if project else "the language of the content"
    kinds = sorted({t.account.platform for t in targets})
    seconds = next((x for x in [_seconds(db, p)] if x), None)
    d = ai.ask(f"""Write the post text for each platform. The content is finished; describe it truthfully and don't promise anything it doesn't show.
<document>
Title: {p.title}
{p.text[:9000]}
</document>
{'<facts>' + chr(10).join(facts) + '</facts>' if facts else ''}
Kind: {p.kind}{f', {seconds:.0f} seconds' if seconds else ''}. Language: {language}.
Make each platform's text really different in length, tone and structure; never repeat a sentence between platforms.
Use no number, date or name that isn't in the material. {f'<idea>Wish from the person: {wish}</idea>' if wish else ''}
YouTube category ids: {json.dumps(YOUTUBE_CATEGORIES)}
Return {{{', '.join(f'"{k}": {SHAPES[k]}' for k in kinds)}, "thumbnail_text": "2 to 5 strong words for a thumbnail"}}""", project, user, max_tokens=4000, area="social")
    allowed = _numbers(p.text) | _numbers(p.title) | _numbers(" ".join(facts)) | _numbers(wish)
    n = 0
    for t in targets:
        x = d.get(t.account.platform)
        if not isinstance(x, dict) or t.format == "story":
            continue
        f, own = dict(t.fields), [h for h in t.account.defaults.get("hashtags") or []]
        clean = lambda v, k: ai.text(v, k)  # noqa: E731
        if t.account.platform == "youtube":
            strip = lambda v: re.sub(r"[<>]", "", v)  # noqa: E731
            desc = "\n\n".join(z for z in [strip(clean(x.get("description"), 3500)), chapters(db, p), " ".join([*_tags(x.get("hashtags"), 3), *own][:3])] if z)
            f |= {"title": strip(clean(x.get("title"), 100)) or f.get("title", ""), "description": desc}
            f["tags"] = [strip(str(z)).strip("# ")[:60] for z in x.get("tags") or [] if str(z).strip("# ")][:15] if isinstance(x.get("tags"), list) else f.get("tags", [])
            while f["tags"] and sum(len(z) + 3 for z in f["tags"]) > 480:
                f["tags"].pop()
            if str(x.get("category")) in YOUTUBE_CATEGORIES and not t.account.defaults.get("category"):
                f["category"] = str(x["category"])
            said = f"{f['title']} {x.get('description', '')}"
        else:
            cap = 2000 if t.account.platform == "instagram" else 5000
            f |= {"caption": clean(x.get("caption"), cap) or f.get("caption", ""), "hashtags": list(dict.fromkeys([*_tags(x.get("hashtags"), 10 if t.account.platform == "instagram" else 3), *own]))[:30]}
            if t.account.platform == "facebook" and t.format in ("reel", "video"):
                f["title"] = clean(x.get("title"), 255) or f.get("title", "")
            said = f"{f['caption']} {f.get('title', '')}"
        stray = sorted(z for z in _numbers(said) if len(z) > 1 and z not in allowed)
        f["warnings"] = [f"The AI used numbers that aren't in your content: {', '.join(stray)}. Check them."] if stray else []
        t.fields = f
        n += 1
    if d.get("thumbnail_text"):
        p.source = {**p.source, "thumbnail_text": ai.text(d["thumbnail_text"], 60)}
    return n


def _seconds(db: Session, p: Publication) -> float | None:
    from ..studio.models import StudioMedia

    m = db.get(StudioMedia, p.media[0])
    return m.duration if m else None
