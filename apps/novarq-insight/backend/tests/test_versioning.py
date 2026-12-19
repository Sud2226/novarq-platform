import pandas as pd

from app.services.versioning import compute_new_snapshot

SCHEMA = [{"name": "id", "data_type": "string", "semantic_type": "identifier"},
          {"name": "amount", "data_type": "number", "semantic_type": "currency"}]


def df(rows):
    return pd.DataFrame(rows, columns=["id", "amount"])


def test_merge_detects_new_updated_missing_and_duplicates():
    old = df([("a", 1.0), ("b", 2.0), ("c", 3.0)])
    new = df([("b", 2.0), ("c", 30.0), ("d", 4.0), ("d", 4.0)])
    snap, s = compute_new_snapshot("merge", old, new, SCHEMA, ["id"])
    assert (s["added"], s["updated"], s["unchanged"], s["missing_from_file"], s["duplicates_in_file"]) == (1, 1, 1, 1, 1)
    assert sorted(snap["id"]) == ["a", "b", "c", "d"]  # 'a' kept: merge never silently deletes
    assert snap.set_index("id").loc["c", "amount"] == 30.0
    assert s["samples"]["updated"][0]["changes"]["amount"] == {"old": 3, "new": 30}


def test_replace_reports_removed():
    snap, s = compute_new_snapshot("replace", df([("a", 1.0), ("b", 2.0)]), df([("b", 5.0)]), SCHEMA, ["id"])
    assert (s["removed"], s["updated"], len(snap)) == (1, 1, 1)


def test_append_skips_existing_duplicates_without_key():
    snap, s = compute_new_snapshot("append", df([("a", 1.0)]), df([("a", 1.0), ("b", 2.0)]), SCHEMA, [])
    assert (s["added"], s["duplicates_skipped"], len(snap)) == (1, 1, 2)


def test_merge_requires_key():
    import pytest
    with pytest.raises(ValueError):
        compute_new_snapshot("merge", df([]), df([("a", 1.0)]), SCHEMA, [])
