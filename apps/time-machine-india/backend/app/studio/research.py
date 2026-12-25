"""Research for factual content: Wikipedia articles read in full, plus current Indian news headlines. Every fact must be an exact quote."""
from __future__ import annotations

import json
import re

import httpx

from ..trends.sources import SourceError, news, wikipedia
from ..trends.util import http_client
from . import ai
from .models import StudioProject


def _flat(t: str) -> str:
    return re.sub(r"\s+", " ", t or "").strip().casefold()


def _supported(claim: str, quote: str, hay: str) -> bool:
    q = _flat(quote)
    return len(q) >= 20 and q in hay and all(n in q.replace(",", "") for n in re.findall(r"\d+", claim.replace(",", "")))


def run(db, project: StudioProject, actor: str, say=lambda m: None) -> dict:
    plan = ai.ask(f"""Plan the research for this content.
<idea>{project.idea}</idea>
<brief>{json.dumps(project.brief.get('fields', {}), ensure_ascii=False)}</brief>
Return {{"articles": [3 to 6 Wikipedia article titles or searches in English that would hold the needed facts], "news": "2-4 word English news search if current events matter, otherwise empty"}}""", project, actor)
    queries = [ai.text(q, 120) for q in plan.get("articles") or [] if str(q).strip()][:6] if isinstance(plan.get("articles"), list) else []
    pages, headlines, notes = {}, [], []
    with http_client() as http:
        for q in queries or [project.title]:
            try:
                title = wikipedia.find_article(http, q)
                if not title or title in pages:
                    continue
                got = wikipedia.article_text(http, "en.wikipedia", title, 9000)
                if got:
                    pages[got[0]] = got[1]
                    say(f"read '{got[0]}'")
            except (SourceError, httpx.HTTPError) as e:
                notes.append(f"Wikipedia: {e if isinstance(e, SourceError) else 'no answer'}")
        if ai.text(plan.get("news")):
            try:
                headlines = news.coverage(http, ai.text(plan["news"], 60))[1]
                say(f"found {len(headlines)} current headlines")
            except (SourceError, httpx.HTTPError) as e:
                notes.append(f"News: {e if isinstance(e, SourceError) else 'no answer'}")
    if not pages and not headlines:
        raise ai.AIError("No sources could be read for this topic. " + " ".join(notes) + " Add your own facts with a source link, or continue without factual claims.")
    body = "\n".join(f'<article title="{t}">\n{x}\n</article>' for t, x in pages.items())
    d = ai.ask(f"""Extract the facts this content needs.
<brief>{json.dumps(project.brief.get('fields', {}), ensure_ascii=False)}</brief>
{body}
<article title="Current headlines (headlines only, not full stories)">{json.dumps([h['title'] for h in headlines], ensure_ascii=False)}</article>
Return {{"summary": "what the sources say, in 3-5 sentences", "facts": [{{"claim": "one checkable sentence", "quote": "the exact supporting sentence, copied character for character", "source": "article title"}}] (up to 14, from articles only),
"conflicts": ["places where the sources disagree, naming both versions"], "gaps": ["important things the sources don't settle"]}}""", project, actor, max_tokens=8000)
    facts, dropped = [], 0
    hay = {t: _flat(x) for t, x in pages.items()}
    for f in d.get("facts") or [] if isinstance(d.get("facts"), list) else []:
        if not isinstance(f, dict):
            continue
        claim, quote = ai.text(f.get("claim"), 400), ai.text(f.get("quote"), 600)
        src = next((t for t in hay if _supported(claim, quote, hay[t])), None)
        if claim and src:
            facts.append({"claim": claim, "quote": quote, "source": src, "url": wikipedia.article_url("en.wikipedia", src), "use": True, "origin": "research"})
        else:
            dropped += 1
    lines = lambda k: [ai.text(x, 400) for x in d.get(k) or []][:8] if isinstance(d.get(k), list) else []  # noqa: E731
    return {"summary": ai.text(d.get("summary")), "facts": facts, "conflicts": lines("conflicts"), "gaps": lines("gaps"), "headlines": headlines, "notes": notes, "dropped": dropped,
            "sources": [{"title": t, "url": wikipedia.article_url("en.wikipedia", t), "publisher": "Wikipedia"} for t in pages], "engine": ai.llm.engine_label()}


def warnings(project: StudioProject, scene: dict) -> list[str]:
    """Numbers in the words viewers hear or read that no approved fact contains."""
    from ..services.scriptwriter import _numbers

    allowed = set()
    for f in (project.research or {}).get("facts", []):
        if f.get("use"):
            allowed |= _numbers(f["claim"])
    # numbers the person typed themselves are theirs to stand behind
    allowed |= _numbers(project.idea) | _numbers(project.config.get("requirements", ""))
    stray = sorted(n for n in _numbers(f"{scene.get('narration', '')} {scene.get('on_screen_text', '')}") if len(n) > 1 and n not in allowed)
    return [f"Not in your approved facts: {', '.join(stray)}"] if stray else []
