from datetime import datetime, timedelta, timezone

import pytest

from app.db import session_scope
from app.models import Approval, PublishJob, PublishStatus, Reel, ReelStatus
from app.services import instagram as ig, scheduler
from app.services.approvals import ApprovalRequired
from app.services.publisher import publish

from .helpers import FakeGraph, approve, make_account, make_rendered_reel


@pytest.fixture
def fake(monkeypatch):
    g = FakeGraph()
    monkeypatch.setattr(ig, "http_client", g.client)
    return g


def _schedule(reel_id, acct, minutes=10):
    from zoneinfo import ZoneInfo

    with session_scope() as s:
        when = (datetime.now(ZoneInfo("Asia/Kolkata")) + timedelta(minutes=minutes)).replace(tzinfo=None, second=0, microsecond=0)
        return scheduler.schedule_reel(s, s.get(Reel, reel_id), acct, when, "Asia/Kolkata").id


def _claim(pj_id):
    with session_scope() as s:
        pj = s.get(PublishJob, pj_id)
        pj.status = PublishStatus.publishing.value


def test_cannot_schedule_without_approval():
    rid, acct = make_rendered_reel(), make_account()
    with pytest.raises(ApprovalRequired):
        _schedule(rid, acct)


def test_full_publish_flow(fake):
    rid, acct = make_rendered_reel(), make_account("17841400000000100")
    approve(rid)
    pj_id = _schedule(rid, acct)
    with session_scope() as s:
        assert s.get(Reel, rid).status == ReelStatus.scheduled.value
    _claim(pj_id)
    publish(None, rid, pj_id)
    with session_scope() as s:
        pj = s.get(PublishJob, pj_id)
        assert pj.status == "published", pj.history
        assert pj.media_id == "MEDIA-99" and pj.permalink.startswith("https://www.instagram.com/reel/")
        assert s.get(Reel, rid).status == ReelStatus.published.value
        assert [h["event"] for h in pj.history][-2:] == ["container_created", "published"]
    create = next(c for c in fake.calls if c[0] == "POST" and c[1].endswith("/media"))[2]
    assert create["media_type"] == "REELS"
    assert create["video_url"] == f"https://cdn.example.com/media/reels/{rid}/reel_v1.mp4"
    assert create["is_ai_generated"] == "true" and create["share_to_feed"] == "true"
    assert "#TimeMachineIndia" in create["caption"]


def test_transient_error_schedules_retry(monkeypatch):
    g = FakeGraph(fail_create_with=500)
    monkeypatch.setattr(ig, "http_client", g.client)
    rid, acct = make_rendered_reel(), make_account("17841400000000101")
    approve(rid)
    pj_id = _schedule(rid, acct, minutes=30)
    _claim(pj_id)
    publish(None, rid, pj_id)
    with session_scope() as s:
        pj = s.get(PublishJob, pj_id)
        assert pj.status == PublishStatus.retry_wait.value and pj.attempts == 1
        assert pj.next_attempt_at is not None


def test_container_error_fails_without_retry(monkeypatch):
    g = FakeGraph(statuses=("IN_PROGRESS", "ERROR"))
    monkeypatch.setattr(ig, "http_client", g.client)
    rid, acct = make_rendered_reel(), make_account("17841400000000102")
    approve(rid)
    pj_id = _schedule(rid, acct, minutes=50)
    _claim(pj_id)
    publish(None, rid, pj_id)
    with session_scope() as s:
        pj = s.get(PublishJob, pj_id)
        assert pj.status == PublishStatus.failed.value and "ERROR" in pj.last_error


def test_revoked_approval_blocks_publish(fake):
    rid, acct = make_rendered_reel(), make_account("17841400000000103")
    approve(rid)
    pj_id = _schedule(rid, acct, minutes=70)
    with session_scope() as s:  # e.g. editor re-rendered: new file, approval no longer matches
        s.get(Reel, rid).video_key = f"reels/{rid}/reel_v2.mp4"
    _claim(pj_id)
    publish(None, rid, pj_id)
    with session_scope() as s:
        pj = s.get(PublishJob, pj_id)
        assert pj.status == PublishStatus.failed.value and "not been approved" in pj.last_error
    assert not any(c[1].endswith("/media") for c in fake.calls if c[0] == "POST")


def test_daily_cap_enforced():
    acct = make_account("17841400000000077")
    with session_scope() as s:
        scheduler.policy(s).max_posts_per_day = 1
    r1, r2 = make_rendered_reel(), make_rendered_reel()
    approve(r1), approve(r2)
    from zoneinfo import ZoneInfo

    day = (datetime.now(ZoneInfo("Asia/Kolkata")) + timedelta(days=3)).replace(hour=19, minute=30, second=0, microsecond=0, tzinfo=None)
    with session_scope() as s:
        scheduler.schedule_reel(s, s.get(Reel, r1), acct, day, "Asia/Kolkata")
    with pytest.raises(scheduler.ScheduleError):
        with session_scope() as s:
            scheduler.schedule_reel(s, s.get(Reel, r2), acct, day + timedelta(hours=2), "Asia/Kolkata")
    with session_scope() as s:
        scheduler.policy(s).max_posts_per_day = 2


def test_tick_claims_due_jobs(monkeypatch):
    enq = []
    monkeypatch.setattr(scheduler, "enqueue", lambda kind, **kw: enq.append((kind, kw)) or 1)
    rid, acct = make_rendered_reel(), make_account("17841400000000088")
    approve(rid)
    pj_id = _schedule(rid, acct, minutes=5)
    claimed = scheduler.claim_due(datetime.now(timezone.utc) + timedelta(minutes=6))
    assert pj_id in claimed
    assert ("publish", {"reel_id": rid, "publish_job_id": pj_id}) in enq
    assert scheduler.claim_due(datetime.now(timezone.utc) + timedelta(minutes=6)) == []  # never double-claimed


def test_ist_wall_clock_is_stored_as_utc():
    rid, acct = make_rendered_reel(), make_account("17841400000000099")
    approve(rid)
    with session_scope() as s:
        from zoneinfo import ZoneInfo

        local = (datetime.now(ZoneInfo("Asia/Kolkata")) + timedelta(days=2)).replace(hour=19, minute=30, second=0, microsecond=0, tzinfo=None)
        pj = scheduler.schedule_reel(s, s.get(Reel, rid), acct, local, "Asia/Kolkata")
        at = pj.scheduled_at if pj.scheduled_at.tzinfo else pj.scheduled_at.replace(tzinfo=timezone.utc)
        assert (at.hour, at.minute) == (14, 0)  # 19:30 IST == 14:00 UTC


def test_insights_are_fetched_not_invented(fake):
    from app.services.insights import refresh_insights, summary

    rid, acct = make_rendered_reel(), make_account("17841400000000104")
    approve(rid)
    pj_id = _schedule(rid, acct, minutes=90)
    _claim(pj_id)
    publish(None, rid, pj_id)
    refresh_insights(None)
    with session_scope() as s:
        data = summary(s)
    row = next(r for r in data["reels"] if r["publish_job_id"] == pj_id)
    assert row["has_insights"] and row["metrics"]["views"] == 10


def test_lost_and_interrupted_jobs_recover(monkeypatch):
    from app import jobs as jobs_mod
    from app.models import Job

    sent = []
    monkeypatch.setattr(jobs_mod, "dispatch", lambda job_id: sent.append(job_id))
    rid = make_rendered_reel(status="generating")
    old = datetime.now(timezone.utc) - timedelta(hours=2)
    with session_scope() as s:
        lost = Job(kind="publish", status="queued", created_at=old)
        crashed = Job(kind="generate_reel", reel_id=rid, status="running", created_at=old)
        s.add_all([lost, crashed])
        s.flush()
        lost_id = lost.id
    out = scheduler.recover_jobs()
    assert lost_id in out["redispatched"] and lost_id in sent
    assert out["interrupted"] >= 1
    with session_scope() as s:
        assert s.get(Reel, rid).status == "failed"
