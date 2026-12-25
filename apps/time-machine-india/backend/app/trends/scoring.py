"""Viral potential score, 0-100. Pure functions: the same inputs always give the same score.

Every part says where it came from:
  measured      a number a source reported
  rule          a fixed editorial rule
  ai_estimate   an AI opinion stored once on the topic
  not_measured  no data; a neutral 40 is used so missing data neither helps nor sinks a topic

YouTube numbers are deliberately not used: YouTube's developer policies forbid deriving scores from its data.
"""
from __future__ import annotations

import math
from statistics import median

VERSION = "1.0"
NEUTRAL = 40
WEIGHTS = {"engagement": 20, "velocity": 20, "relevance": 15, "shareability": 15, "search": 10, "competition": 10, "originality": 10}
LABELS = {"engagement": "Current engagement potential", "velocity": "Trend growth velocity", "relevance": "Audience relevance",
          "shareability": "Shareability potential", "search": "Search popularity", "competition": "Low competition", "originality": "Originality opportunity"}
BANDS = [(90, "Exceptional opportunity"), (75, "High potential"), (60, "Moderate potential"), (40, "Low potential"), (0, "Do not prioritise")]
# (source, metric): value that scores 0, value that scores 100 (log scale), wording
SCALES = {
    ("google_trends", "approx_searches"): (50, 500_000, "about {:,.0f} Google searches"),
    ("wikipedia", "views_daily"): (300, 300_000, "{:,.0f} Wikipedia views in a day"),
    ("x", "posts"): (1_000, 1_000_000, "{:,.0f} posts on X"),
    ("reddit", "score"): (20, 20_000, "{:,.0f} Reddit score"),
    ("instagram", "avg_interactions"): (50, 100_000, "{:,.0f} average likes and comments on top posts"),
}
SEARCH = {("google_trends", "approx_searches"), ("wikipedia", "views_daily")}


def band(total: float) -> str:
    return next(name for floor, name in BANDS if total >= floor)


def log_scale(value: float, lo: float, hi: float) -> float:
    if value <= lo:
        return 0.0
    return min(100.0, 100 * (math.log10(value) - math.log10(lo)) / (math.log10(hi) - math.log10(lo)))


def growth_ratio(series: list[float]) -> float | None:
    """Latest value against the median of up to 7 earlier ones. None until there is something to compare."""
    if len(series) < 2:
        return None
    base = median(series[-8:-1])
    return series[-1] / base if base > 0 else None


def velocity_score(ratio: float) -> float:
    return min(100.0, max(0.0, 50 + 25 * math.log2(max(ratio, 0.01))))


def _part(key: str, value: float, basis: str, note: str) -> dict:
    value = round(min(100.0, max(0.0, value)), 1)
    return {"key": key, "label": LABELS[key], "weight": WEIGHTS[key], "value": value, "points": round(value * WEIGHTS[key] / 100, 2),
            "basis": basis, "note": note}


def score(inputs: dict) -> dict:
    """inputs: latest {"source:metric": value}, growth {"source:metric": ratio}, relevance, shareability
    ({"value","basis"}), news_7d (int|None), own_items, competitor_posts, sensitive (bool)."""
    latest = {tuple(k.split(":", 1)): v for k, v in inputs.get("latest", {}).items()}
    scaled = {k: log_scale(v, *SCALES[k][:2]) for k, v in latest.items() if k in SCALES}
    parts = []

    social = {k: v for k, v in scaled.items() if k not in SEARCH}
    pool = social or scaled
    if pool:
        k = max(pool, key=lambda x: (pool[x], x))
        extra = "" if social else " (search interest stands in: no social engagement data)"
        parts.append(_part("engagement", pool[k], "measured", SCALES[k][2].format(latest[k]) + extra))
    else:
        parts.append(_part("engagement", NEUTRAL, "not_measured", "No engagement data from connected sources"))

    growth = {k: r for k, r in inputs.get("growth", {}).items() if r is not None and not k.startswith("youtube")}
    if growth:
        k = max(growth, key=lambda x: (growth[x], x))
        parts.append(_part("velocity", velocity_score(growth[k]), "measured", f"{growth[k]:.2f}x its usual level ({k.split(':')[0].replace('_', ' ')})"))
    else:
        parts.append(_part("velocity", NEUTRAL, "not_measured", "Needs at least two observations"))

    for key, noun in (("relevance", "fit with Time Machine India"), ("shareability", "likelihood of being shared")):
        v = inputs[key]
        parts.append(_part(key, v["value"], v["basis"], ("AI estimate of " if v["basis"] == "ai_estimate" else "Category rule for ") + noun))

    search = {k: v for k, v in scaled.items() if k in SEARCH}
    if search:
        k = max(search, key=lambda x: (search[x], x))
        parts.append(_part("search", search[k], "measured", SCALES[k][2].format(latest[k])))
    else:
        parts.append(_part("search", NEUTRAL, "not_measured", "No search data"))

    news = inputs.get("news_7d")
    if news is None:
        parts.append(_part("competition", NEUTRAL, "not_measured", "Coverage not checked yet"))
    else:
        parts.append(_part("competition", 100 - log_scale(news + 1, 1, 3000), "measured", f"{news:,} Indian news articles in 7 days"))

    own, comp = inputs.get("own_items", 0), inputs.get("competitor_posts", 0)
    parts.append(_part("originality", 100 - 25 * own - 8 * comp, "measured", f"{own} of your own items and {comp} tracked competitor posts on this"))

    total = round(sum(p["points"] for p in parts), 1)
    if inputs.get("sensitive"):
        total = min(total, 39.0)  # never recommended automatically
    measured = sum(p["weight"] for p in parts if p["basis"] == "measured")
    return {"total": total, "band": band(total), "parts": parts, "measured_share": measured, "version": VERSION}
