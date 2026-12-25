from __future__ import annotations

from ..db import session_scope
from ..jobs import handler, job_log
from ..studio import ai, usage
from . import adapt, engine, ingest, service, stats
from .models import Publication, PublicationTarget


def _run(job_id, fn):
    say = lambda m: job_log(job_id, m)  # noqa: E731
    try:
        say(fn(say) or "Done")
    except (ai.AIError, usage.BudgetReached, ingest.UploadProblem, service.Problem) as e:
        raise RuntimeError(str(e)) from None


@handler("social_publish")
def publish(job_id=None, reel_id=None, target_id=0, **_):
    engine.run_step(target_id)


@handler("social_stats")
def refresh(job_id=None, reel_id=None, account_id=None, **_):
    _run(job_id, lambda say: f"{stats.refresh(account_id, say)} accounts updated")


# "studio_" jobs run on the render worker, so slow AI and video work never delays publishing
@handler("studio_social_text")
def texts(job_id=None, reel_id=None, publication_id=0, target_ids=None, wish="", user="", **_):
    def go(say):
        say("writing for each platform")
        with session_scope() as db:
            p = db.get(Publication, publication_id)
            ts = [t for t in p.targets if (not target_ids or t.id in target_ids) and t.status in ("draft", "scheduled", "cancelled", "failed")]
            # the usage record is written by another connection, so nothing may be pending here before the AI answers
            return f"Text ready for {adapt.write(db, p, ts, user, wish)} accounts"
    _run(job_id, go)


@handler("studio_social_fit")
def fit(job_id=None, reel_id=None, target_id=0, aspect="9:16", user="", **_):
    def go(say):
        with session_scope() as db:
            ids = list(db.get(PublicationTarget, target_id).publication.media)
        new = ingest.fit(ids, aspect, user, say)
        with session_scope() as db:
            t = db.get(PublicationTarget, target_id)
            t.media_override = new
            f = service.pick_format(t.account.platform, t.publication.kind, *service.shape(db, new))
            if t.format != "story" and f:
                t.format = f
        return f"The {aspect} version is ready"
    _run(job_id, go)


@handler("studio_social_upload")
def upload(job_id=None, reel_id=None, upload_id="", owner="", user="", **_):
    def go(say):
        mid = ingest.finish(upload_id, owner, user, say)
        return f"media:{mid}"
    _run(job_id, go)
