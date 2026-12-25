from __future__ import annotations

import logging

from ..db import session_scope
from ..jobs import handler, job_log
from ..services.providers import images, tts, xai_video
from . import ai, files, service, usage
from .models import StudioProject

log = logging.getLogger("tm.studio")
EXPECTED = (service.Problem, ai.AIError, images.ImageError, usage.BudgetReached, files.UploadError)


def _run(job_id, fn):
    say = lambda m: job_log(job_id, m)  # noqa: E731
    try:
        done = fn(say)
        say(done or "Done")
    except EXPECTED as e:  # shown to the person without a stack trace
        raise RuntimeError(str(e)) from None


@handler("studio_brief")
def brief(job_id=None, reel_id=None, project_id=0, user="", answers="", feedback="", **_):
    def go(say):
        say("understanding the idea")
        service.make_brief(project_id, user, answers, feedback)
        with session_scope() as db:
            p = db.get(StudioProject, project_id)
            auto = p.config.get("auto") and not p.brief.get("questions") and p.format in ("reel", "carousel", "story")
        if auto:
            automatic(project_id, user, say)
        return "The brief is ready"
    _run(job_id, go)


@handler("studio_research")
def research(job_id=None, reel_id=None, project_id=0, user="", **_):
    _run(job_id, lambda say: service.make_research(project_id, user, say))


@handler("studio_story")
def story(job_id=None, reel_id=None, project_id=0, user="", feedback="", **_):
    def go(say):
        say("writing the story and storyboard")
        service.make_story(project_id, user, feedback, say)
        with session_scope() as db:
            p = db.get(StudioProject, project_id)
            auto = p.config.get("auto") and not feedback
        if auto:
            media(project_id, user, say)
        return "The storyboard is ready"
    _run(job_id, go)


def media(project_id: int, user: str, say) -> None:
    service.make_images(project_id, user, say)
    with session_scope() as db:
        p = db.get(StudioProject, project_id)
        video, clips = p.format == "reel", p.config.get("auto_clips")
    if not video:
        service.export_slides(project_id, user, say)
        return
    if tts.engine_label() != "none":
        service.make_voices(project_id, user, say)
    if clips and xai_video.enabled():
        service.make_clips(project_id, user, say)
    service.make_video(project_id, user, say)


def automatic(project_id: int, user: str, say) -> None:
    """Chosen by the person at the start. It still stops for them to check facts."""
    with session_scope() as db:
        p = db.get(StudioProject, project_id)
        p.brief_status = "approved"
        needs = p.brief.get("needs_research")
        p.research_status = p.research_status if needs else "skipped"
    if needs:
        service.make_research(project_id, user, say)
        say("stopped so you can check the facts")
        return
    service.make_story(project_id, user, say=say)
    media(project_id, user, say)


@handler("studio_scene")
def scene(job_id=None, reel_id=None, project_id=0, scene_id=0, user="", instruction="", **_):
    _run(job_id, lambda say: service.rewrite_scene(scene_id, instruction, user))


@handler("studio_media")
def make_media(job_id=None, reel_id=None, project_id=0, user="", what="images", scene_ids=None, **_):
    fn = {"images": service.make_images, "clips": service.make_clips, "voices": service.make_voices}[what]
    word = {"images": "picture", "clips": "clip", "voices": "voice"}[what]
    _run(job_id, lambda say: f"{(n := fn(project_id, user, say, scene_ids))} {word}{'' if n == 1 else 's'} ready")


@handler("studio_render")
def render(job_id=None, reel_id=None, project_id=0, user="", **_):
    def go(say):
        with session_scope() as db:
            fmt = db.get(StudioProject, project_id).format
        (service.make_video if fmt == "reel" else service.export_slides)(project_id, user, say)
        return "Ready to preview"
    _run(job_id, go)


@handler("studio_images")
def picture(job_id=None, reel_id=None, project_id=None, user="", prompt="", options=None, edit_of=None, **_):
    _run(job_id, lambda say: f"{len(service.generate_images(project_id, prompt, options, user, say, edit_of))} picture(s) ready")
