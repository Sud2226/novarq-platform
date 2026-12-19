"""Idempotent seeding of facts, series, episodes and weekly slots (slots start DISABLED)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

from ..db import create_all, session_scope
from ..models import Episode, Fact, PublishingPolicy, ScheduleSlot, Series

HERE = Path(__file__).parent
FACT_FIELDS = {"year", "year_end", "category", "scope", "title", "headline", "claim", "narration",
               "memory_line", "motif", "motif_params", "tags", "sources", "status", "verification_note"}


def seed(verbose: bool = True) -> dict:
    create_all()
    counts = {"facts": 0, "series": 0, "episodes": 0, "slots": 0}
    facts = json.loads((HERE / "facts.json").read_text())["facts"]
    catalog = json.loads((HERE / "series.json").read_text())
    with session_scope() as s:
        for f in facts:
            if s.get(Fact, f["id"]):
                continue
            row = Fact(id=f["id"], **{k: v for k, v in f.items() if k in FACT_FIELDS})
            if row.status == "verified":
                row.verified_by = "seed research (web sources, 2026-12-19)"
                row.verified_at = datetime(2026, 12, 19, tzinfo=timezone.utc)
            s.add(row)
            counts["facts"] += 1
        codes: dict[str, Series] = {}
        for sd in catalog["series"]:
            ser = s.scalar(select(Series).where(Series.code == sd["code"]))
            if ser is None:
                ser = Series(code=sd["code"], title=sd["title"], theme=sd["theme"],
                             categories=sd["categories"], color=sd["color"])
                s.add(ser)
                s.flush()
                counts["series"] += 1
            codes[sd["code"]] = ser
            for ed in sd["episodes"]:
                exists = s.scalar(select(Episode).where(Episode.series_id == ser.id, Episode.number == ed["number"]))
                if exists:
                    continue
                s.add(Episode(series_id=ser.id, number=ed["number"], title=ed["title"], brief=ed.get("brief", ""),
                              focus_year=ed.get("focus_year"), year_from=ed.get("year_from"), year_to=ed.get("year_to"),
                              categories=ed.get("categories", sd["categories"]), fact_ids=ed.get("fact_ids", [])))
                counts["episodes"] += 1
        if not s.scalar(select(ScheduleSlot)):
            for sl in catalog["weekly_slots"]:
                s.add(ScheduleSlot(weekday=sl["weekday"], time_local=sl["time_local"],
                                   series_id=codes[sl["series"]].id, enabled=False))
                counts["slots"] += 1
        if s.get(PublishingPolicy, 1) is None:
            s.add(PublishingPolicy(id=1))
    if verbose:
        print("seeded:", counts)
    return counts


if __name__ == "__main__":
    seed()
