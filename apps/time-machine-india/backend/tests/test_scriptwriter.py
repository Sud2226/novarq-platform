import copy

import pytest
from sqlalchemy import select

from app.models import Episode, Fact, Series
from app.services.scriptwriter import ScriptValidationError, offline_script, select_facts, total_duration, validate, write_script


def _episode(db, code="S02", number=1):
    return db.scalar(select(Episode).join(Series).where(Series.code == code, Episode.number == number))


def test_offline_script_is_valid_and_within_bounds(db):
    ep = _episode(db)
    script, facts, warnings = write_script(db, ep)
    assert script["engine"] == "offline-template"
    assert validate(script, facts) == []
    beats = [s["beat"] for s in script["scenes"]]
    assert beats[0] == "hook" and beats[1] == "time_transition" and beats[-3:] == ["emotional", "engagement", "end_card"]
    assert 4 <= beats.count("nostalgia") <= 6
    assert 30 <= total_duration(script) <= 60
    assert script["scenes"][-1]["on_screen_text"] == "PART 02 COMING NEXT"
    assert all(f.status == "verified" for f in facts)


def test_invented_number_is_rejected(db):
    ep = _episode(db)
    script, facts, _ = write_script(db, ep)
    bad = copy.deepcopy(script)
    nost = next(s for s in bad["scenes"] if s["beat"] == "nostalgia")
    nost["narration"] += " It cost just 999 rupees."
    errs = validate(bad, facts)
    assert any("999" in e for e in errs)


def test_uncited_or_unverified_fact_is_rejected(db):
    ep = _episode(db)
    script, facts, _ = write_script(db, ep)
    bad = copy.deepcopy(script)
    next(s for s in bad["scenes"] if s["beat"] == "nostalgia")["fact_ids"] = ["cand-cyber-cafes"]
    assert any("not verified" in e for e in validate(bad, facts))


def test_restricted_products_blocked(db):
    ep = _episode(db)
    script, facts, _ = write_script(db, ep)
    bad = copy.deepcopy(script)
    bad["scenes"][-3]["narration"] = "Those evenings with hookah and beer."
    assert any("restricted" in e for e in validate(bad, facts))


def test_near_duplicate_script_rejected(db):
    ep = _episode(db)
    script, facts, _ = write_script(db, ep)
    assert any("similar" in e or "Hook repeats" in e for e in validate(script, facts, previous=[script]))


def test_episode_without_enough_verified_facts_refuses_to_invent(db):
    ep = _episode(db, "S04", 2)  # vada pav culture: only unverified candidates exist
    with pytest.raises(ScriptValidationError) as e:
        write_script(db, ep)
    assert "Nothing is invented" in str(e.value)


def test_pinning_an_unverified_fact_is_rejected(db):
    ep = _episode(db, "S03", 1)
    ep.fact_ids = ["cand-friendship-bands", "nokia-3310-2000", "nokia-1100-2003", "nokia-snake"]
    with pytest.raises(ScriptValidationError):
        select_facts(db, ep)
    ep.fact_ids = []


def test_mumbai_series_requires_mumbai_facts(db):
    ep = _episode(db, "S01", 9)  # "Mumbai in 2008": national tech facts exist for 2008, Mumbai ones don't
    with pytest.raises(ScriptValidationError) as e:
        write_script(db, ep)
    assert "Mumbai-specific" in str(e.value)
