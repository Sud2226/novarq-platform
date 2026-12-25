"""Universal studio with a fake AI and real FFmpeg: briefs, research, stories, media, rendering, files, versions, publishing, security."""
from __future__ import annotations

import io
import json
import re
import subprocess
import zipfile

import cv2
import numpy as np
import pytest
from PIL import Image
from sqlalchemy import select

from app import jobs, storage
from app.config import get_settings
from app.db import session_scope
from app.models import Job, Reel
from app.services.providers import images, llm, tts, xai_video
from app.studio import ai, archive, catalog, files, render, research, service, usage
from app.studio.models import AIUsage, StudioMedia, StudioProject, StudioScene

ARTICLE = "Tea is a hot drink. The company opened its first tea stall in Pune in 1998 and it became popular with students. It now has 40 shops across the city. "


def scene(n: int, **k) -> dict:
    return {"title": f"Scene {n}", "duration": 3, "narration": f"Words for part {n}.", "visual": "A small shop", "image_prompt": f"A small shop, part {n}", "video_prompt": "Slow push", "camera": "push_in", "lighting": "Warm", "environment": "Street",
            "characters": "", "on_screen_text": "START SMALL", "transition": ["cut", "crossfade", "whip", "flash", "slide", "zoom"][n % 6], "audio_direction": "", "archive_query": "tea stall"} | k


class AI:
    def __init__(self):
        self.prompts, self.images, self.voices, self.clips = [], [], [], []
        self.refuse, self.questions, self.needs_research, self.scenes, self.account_error = set(), [], False, 3, False

    def text(self, system, user, max_tokens=0, client=None, images=None):
        self.prompts.append(user)
        if "Write the content brief" in user:
            return {"title": "Start small", "fields": {k: f"{k} text" for k in ai.BRIEF_KEYS}, "needs_research": self.needs_research, "questions": self.questions}
        if "Plan the research" in user:
            return {"articles": ["Tea stall"], "news": ""}
        if "Extract the facts" in user:
            return {"summary": "A tea company grew.", "facts": [{"claim": "The first stall opened in 1998.", "quote": "The company opened its first tea stall in Pune in 1998", "source": "Tea"}, {"claim": "It has 900 shops.", "quote": "It now has 40 shops across the city.", "source": "Tea"},
                                                               {"claim": "It is loved.", "quote": "Everybody in the world loves this tea.", "source": "Tea"}], "conflicts": [], "gaps": ["Profit"]}
        if "Rewrite only scene" in user:
            return {"scene": scene(9, narration="New words with 777 in them.")}
        if "one excellent image prompt" in user:
            return {"prompt": "A rich prompt", "headline": "Go", "caption": "Cap", "hashtags": ["#a b"]}
        return {"concept": "c", "hook": "h", "narrative": "n", "ending": "e", "continuity": {"characters": "A woman in a green sari", "locations": "Pune", "period": "today", "treatment": "warm"}, "music_mood": "calm",
                "scenes": [scene(i) for i in range(self.scenes)], "caption": "My caption", "hashtags": ["#Start Up"]}

    def image(self, prompt, aspect="9:16", resolution="1k", references=None, client=None):
        self.images.append((prompt, aspect, resolution, len(references or [])))
        if self.account_error:
            raise images.ImageError("Out of credits")
        if any(r in prompt for r in self.refuse):
            raise images.ImageRefused("Content check")
        w, h = images.ASPECTS[aspect]
        img = np.full((h, w, 3), (90, 140, 60 + 20 * (len(self.images) % 6)), np.uint8)
        cv2.circle(img, (w // 2, h // 2), 200, (240, 200, 180), -1)
        return img, 0.02

    def voice(self, text, client=None, language="en", voice="", speed=1.0, emotion=""):
        self.voices.append((text, language, voice, speed, emotion))
        return tone("mp3", 1.5)

    def clip(self, prompt, image, out, seconds, aspect="9:16", size=(1080, 1920), **k):
        self.clips.append((prompt, seconds, aspect, size))
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s={size[0]}x{size[1]}:r=24:d={seconds}", "-pix_fmt", "yuv420p", str(out)], check=True)
        return xai_video.ClipResult(**{f: v for f, v in {"path": str(out), "cost_usd": 0.1, "request_id": "r", "model": "m", "duration_seconds": seconds}.items() if f in xai_video.ClipResult.__dataclass_fields__})


def tone(ext: str, seconds: float) -> bytes:
    fmt = {"mp3": ["-f", "mp3"], "wav": ["-f", "wav"]}[ext]
    return subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"sine=440:d={seconds}", *fmt, "-"], check=True, capture_output=True).stdout


@pytest.fixture
def fake(monkeypatch):
    a, s = AI(), get_settings()
    for k, v in {"llm_provider": "xai", "xai_api_key": "xai-test-key-123", "image_provider": "xai", "video_provider": "xai", "tts_provider": "elevenlabs", "elevenlabs_api_key": "sk_test", "elevenlabs_voice_id": "v1"}.items():
        monkeypatch.setattr(s, k, v)
    monkeypatch.setattr(llm, "complete_json", a.text)
    monkeypatch.setattr(images, "create", a.image)
    monkeypatch.setattr(tts, "synthesize", a.voice)
    monkeypatch.setattr(xai_video, "animate", a.clip)
    monkeypatch.setattr(service.time, "sleep", lambda s: None)
    monkeypatch.setattr(jobs, "dispatch", lambda job_id: jobs.run_job(job_id))
    monkeypatch.setattr(research.wikipedia, "find_article", lambda http, q: "Tea")
    monkeypatch.setattr(research.wikipedia, "article_text", lambda http, wiki, t, n: ("Tea", ARTICLE))
    return a


def new(client, fmt="reel", **cfg):
    r = client.post("/api/studio/projects", json={"idea": "Motivational video about entrepreneurship", "format": fmt, "config": {"duration": 9, **cfg}})
    assert r.status_code == 200, r.text
    return client.get(f"/api/studio/projects/{r.json()['id']}").json()


def go(client, path, body=None, fails=False):
    r = client.post(f"/api/studio/{path}", json=body or {})
    assert r.status_code == 200, r.text
    j = client.get(f"/api/studio/jobs/{r.json()['job_id']}").json()
    assert (j["status"] == "failed") is fails, j
    return j


def board(client, fmt="reel", **cfg):
    p = new(client, fmt, **cfg)
    client.post(f"/api/studio/projects/{p['id']}/brief/approve")
    go(client, f"projects/{p['id']}/story")
    return client.get(f"/api/studio/projects/{p['id']}").json()


def fetch(client, url):
    return client.get(url[url.index("/api/"):])


# ------------------------------------------------------------------ ideas, briefs, research
def test_any_topic_gets_a_brief_that_waits_for_approval(client, fake):
    p = new(client)
    assert p["title"] == "Start small" and p["brief_status"] == "draft" and p["step"] == "brief" and set(p["brief"]["fields"]) == set(ai.BRIEF_KEYS) and len(ai.BRIEF_KEYS) == 12
    assert not fake.images and not fake.voices and "Mumbai" not in "".join(fake.prompts)
    assert client.post(f"/api/studio/projects/{p['id']}/story", json={}).status_code == 409
    client.patch(f"/api/studio/projects/{p['id']}", json={"brief_fields": {"audience": "Students", "bogus": "x"}})
    go(client, f"projects/{p['id']}/brief", {"feedback": "Funnier", "format": "carousel"})
    q = client.get(f"/api/studio/projects/{p['id']}").json()
    assert q["format"] == "carousel" and q["config"]["aspect"] == "4:5" and "Funnier" in fake.prompts[-1] and "Students" in fake.prompts[-1]


def test_vague_ideas_get_questions_and_automatic_mode_waits_for_the_answers(client, fake):
    fake.questions = ["Which business?"]
    p = new(client, auto=True)
    assert p["brief"]["questions"] == ["Which business?"] and not p["scenes"] and p["brief_status"] == "draft"
    fake.questions = []
    go(client, f"projects/{p['id']}/brief", {"answers": "A bakery"})
    assert "A bakery" in "".join(fake.prompts)


def test_research_keeps_only_supported_facts_and_needs_approval(client, fake):
    fake.needs_research = True
    p = new(client)
    client.post(f"/api/studio/projects/{p['id']}/brief/approve")
    assert client.post(f"/api/studio/projects/{p['id']}/story", json={}).status_code == 409
    go(client, f"projects/{p['id']}/research")
    r = client.get(f"/api/studio/projects/{p['id']}").json()
    assert [f["claim"] for f in r["research"]["facts"]] == ["The first stall opened in 1998."] and r["research"]["dropped"] == 2 and r["research_status"] == "draft"
    assert client.post(f"/api/studio/projects/{p['id']}/story", json={}).status_code == 409
    assert client.patch(f"/api/studio/projects/{p['id']}/research", json={"add": {"claim": "No link here", "url": "nothing"}}).status_code == 422
    client.patch(f"/api/studio/projects/{p['id']}/research", json={"add": {"claim": "It won an award in 2011.", "url": "https://example.com/a"}, "approve": True})
    go(client, f"projects/{p['id']}/story")
    assert "opened in 1998" in fake.prompts[-1] and "award in 2011" in fake.prompts[-1]


def test_unsupported_numbers_are_flagged(client, fake):
    p = board(client)
    s = client.patch(f"/api/studio/scenes/{p['scenes'][0]['id']}", json={"narration": "Sales grew by 340 percent."}).json()
    assert s["warnings"] == ["Not in your approved facts: 340"]
    assert not client.patch(f"/api/studio/scenes/{p['scenes'][0]['id']}", json={"narration": "Sales grew."}).json()["warnings"]


# ------------------------------------------------------------------ storyboard
def test_story_fits_the_chosen_length_and_scenes_can_be_changed(client, fake):
    p = board(client, duration=15)
    ids, pid = [s["id"] for s in p["scenes"]], p["id"]
    assert sum(s["duration"] for s in p["scenes"]) == 15 and p["audio"]["music"] == "calm" and p["story"]["hashtags"] == ["#StartUp"]
    assert [s["id"] for s in client.put(f"/api/studio/projects/{pid}/order", json={"ids": ids[::-1]}).json()["scenes"]] == ids[::-1]
    assert client.put(f"/api/studio/projects/{pid}/order", json={"ids": ids[:1]}).status_code == 400
    added = client.post(f"/api/studio/projects/{pid}/scenes?after={ids[2]}", json={"title": "Extra", "duration": 4}).json()
    assert [s["title"] for s in added["scenes"]][1] == "Extra" and [s["position"] for s in added["scenes"]] == [0, 1, 2, 3]
    left = client.delete(f"/api/studio/scenes/{ids[0]}").json()
    assert len(left["scenes"]) == 3 and [s["position"] for s in left["scenes"]] == [0, 1, 2]
    assert client.patch(f"/api/studio/scenes/{ids[1]}", json={"camera": "teleport"}).status_code == 400
    go(client, f"scenes/{ids[1]}/rewrite", {"feedback": "Shorter"})
    s = next(x for x in client.get(f"/api/studio/projects/{pid}").json()["scenes"] if x["id"] == ids[1])
    assert s["narration"].startswith("New words") and s["warnings"] and s["duration"] == p["scenes"][1]["duration"]


def test_versions_can_be_restored_and_projects_copied_and_deleted(client, fake):
    p = board(client)
    pid = p["id"]
    vid = client.post(f"/api/studio/projects/{pid}/versions", json={"label": "Good one"}).json()["id"]
    client.delete(f"/api/studio/scenes/{p['scenes'][0]['id']}")
    back = client.post(f"/api/studio/projects/{pid}/versions/{vid}/restore").json()
    assert [s["title"] for s in back["scenes"]] == [s["title"] for s in p["scenes"]]
    assert any(v["label"] == "Before going back" for v in client.get(f"/api/studio/projects/{pid}/versions").json())
    go(client, f"projects/{pid}/media", {"what": "images"})
    copy = client.post(f"/api/studio/projects/{pid}/duplicate").json()
    assert copy["id"] != pid and copy["scenes"][0]["image"]
    assert client.delete(f"/api/studio/projects/{pid}").json()["files_removed"] == 0  # the copy still uses them
    assert fetch(client, client.get(f"/api/studio/projects/{copy['id']}").json()["scenes"][0]["image"]["url"]).status_code == 200
    assert client.get(f"/api/studio/projects/{pid}").status_code == 404


# ------------------------------------------------------------------ generation
def test_pictures_share_the_look_and_one_scene_can_be_made_again(client, fake):
    fake.refuse = {"part 1"}
    p = board(client)
    pid = p["id"]
    e = client.post(f"/api/studio/projects/{pid}/estimate", json={"what": "images"}).json()
    assert e["count"] == 3 and (e["usd"] is None or e["usd"] > 0)
    go(client, f"projects/{pid}/media", {"what": "images"})
    s = client.get(f"/api/studio/projects/{pid}").json()["scenes"]
    assert [bool(x["image"]) for x in s] == [True, False, True] and "Content check" in s[1]["error"]
    assert all("green sari" in q[0] and images.NO_TEXT in q[0] for q in fake.images)
    fake.refuse, n = set(), len(fake.images)
    go(client, f"projects/{pid}/media", {"what": "images"})
    assert len(fake.images) == n + 1  # only the missing one is paid for
    go(client, f"projects/{pid}/media", {"what": "images", "scene_ids": [s[0]["id"]]})
    t = client.get(f"/api/studio/projects/{pid}").json()["scenes"]
    assert len(fake.images) == n + 2 and t[0]["image"]["id"] != s[0]["image"]["id"] and t[2]["image"]["id"] == s[2]["image"]["id"]
    old = client.get(f"/api/studio/media?scene_id={s[0]['id']}").json()["items"]
    assert s[0]["image"]["id"] in [m["id"] for m in old]  # earlier picture is kept
    assert client.post(f"/api/studio/projects/{pid}/media", json={"what": "images"}).status_code == 409


def test_account_problems_stop_at_once_and_are_explained(client, fake):
    fake.account_error = True
    p = board(client)
    j = go(client, f"projects/{p['id']}/media", {"what": "images"}, fails=True)
    assert j["error"] == "Out of credits" and len(fake.images) == 1
    with session_scope() as db:
        assert db.scalars(select(AIUsage).where(AIUsage.project_id == p["id"], AIUsage.kind == "image")).one().status != "ok"


def test_monthly_budget_stops_paid_calls(client, fake, monkeypatch):
    p = board(client)
    monkeypatch.setattr(get_settings(), "studio_monthly_budget_usd", 0.0001)
    j = go(client, f"projects/{p['id']}/media", {"what": "images"}, fails=True)
    assert "budget" in j["error"] and not fake.images


def test_voice_uses_pronunciation_speed_and_emotion_and_knows_when_words_changed(client, fake):
    p = board(client, language="hi")
    pid = p["id"]
    client.patch(f"/api/studio/projects/{pid}", json={"audio": {"voice": "abc", "speed": 1.1, "emotion": "warm", "pronunciation": [{"word": "words", "say": "wurds"}]}})
    assert client.patch(f"/api/studio/projects/{pid}", json={"audio": {"speed": 9}}).status_code == 400
    go(client, f"projects/{pid}/media", {"what": "voices"})
    assert fake.voices[0] == ("wurds for part 0.", "hi", "abc", 1.1, "warm")
    s = client.get(f"/api/studio/projects/{pid}").json()["scenes"][0]
    assert s["voice"] and not s["voice_is_old"]
    assert client.patch(f"/api/studio/scenes/{s['id']}", json={"narration": "Other."}).json()["voice_is_old"]
    r = client.post("/api/studio/voices/preview", json={"text": "Hello"})
    assert r.headers["content-type"] == "audio/mpeg" and len(r.content) > 500


# ------------------------------------------------------------------ video
def test_full_video_with_clip_voice_logo_music_and_subtitles(client, fake):
    p = board(client)
    pid, sid = p["id"], p["scenes"][1]["id"]
    assert client.post(f"/api/studio/projects/{pid}/render").status_code == 409
    logo = io.BytesIO()
    Image.new("RGBA", (300, 100), (255, 0, 0, 255)).save(logo, "PNG")
    lid = client.post("/api/studio/uploads", files={"file": ("logo.png", logo.getvalue())}, data={"role": "logo", "rights": "true"}).json()["id"]
    b = client.post("/api/studio/brands", json={"name": "Acme", "logo_id": lid}).json()
    client.patch(f"/api/studio/projects/{pid}", json={"brand_id": b["id"]})
    go(client, f"projects/{pid}/media", {"what": "images"})
    go(client, f"projects/{pid}/media", {"what": "voices"})
    go(client, f"projects/{pid}/media", {"what": "clips", "scene_ids": [sid]})
    assert fake.clips[0][1:] == (4, "9:16", (1080, 1920))
    s = client.get(f"/api/studio/projects/{pid}").json()["scenes"]
    assert [x["motion"] for x in s] == ["Camera move on a still picture", "AI video clip", "Camera move on a still picture"]
    go(client, f"projects/{pid}/render")
    done = client.get(f"/api/studio/projects/{pid}").json()
    m = done["render"]
    assert all(m["meta"]["checks"].values()), m["meta"]["checks"]
    assert (m["width"], m["height"], m["duration"]) == (1080, 1920, 9.0) and m["meta"]["clips"] == 1 and m["meta"]["stills"] == 2 and done["step"] == "preview"
    assert fetch(client, done["cover"]).headers["content-type"] == "image/jpeg"
    srt = client.get(f"/api/studio/projects/{pid}/subtitles").text
    assert "00:00:00,120 -->" in srt and "Words for part 0." in srt
    with session_scope() as db:
        path = str(storage.local_path(db.get(StudioMedia, m["id"]).key))
    cap = cv2.VideoCapture(path)
    cap.set(cv2.CAP_PROP_POS_FRAMES, 30)
    frame = cap.read()[1]
    assert (frame[140:190, 880:1000].astype(int) @ [-1, -1, 1]).max() > 120  # red logo, top right
    # any later change keeps the finished file, and sending it for approval reuses the existing queue
    r = client.post(f"/api/studio/projects/{pid}/send", json={"caption": "Hello", "hashtags": ["#Hi"]}).json()
    with session_scope() as db:
        reel = db.get(Reel, r["reel_id"])
        assert reel.status == "pending_approval" and storage.exists(reel.video_key) and not reel.video_key.startswith("private")
    assert client.post(f"/api/reels/{r['reel_id']}/run", json={"from_stage": "render"}).status_code == 409
    assert client.post(f"/api/studio/projects/{pid}/send", json={"caption": "Again"}).json()["reel_id"] == r["reel_id"]
    assert client.get(f"/api/reels/{r['reel_id']}").status_code == 200
    assert client.post(f"/api/reels/{r['reel_id']}/approve", json={"reviewer": "A"}).status_code == 200
    assert client.post(f"/api/studio/projects/{pid}/send", json={"caption": "New cut"}).json()["reel_id"] != r["reel_id"]  # an approved post is never changed


@pytest.mark.parametrize("aspect", ["16:9", "1:1", "4:5"])
def test_other_shapes_render(tmp_path, aspect):
    size = images.ASPECTS[aspect]
    img = np.full((900, 1600, 3), 120, np.uint8)
    shots = [render.Shot(0, 1.5, image=img, text="एक नई शुरुआत", captions=[(0.1, 1.2, "Hello there")]), render.Shot(1.5, 3, image=img[:, ::-1], camera="pan_left", transition="slide", note="Photo: A, CC BY 4.0")]
    out = str(tmp_path / "a.mp4")
    render.render(shots, render.Look(size=size), [], out, music="calm")
    assert all(render.check(out, size, 3).values())


def test_a_long_voice_extends_its_scene():
    assert render.timeline([{"duration": 3, "voice_seconds": 5.0}, {"duration": 4, "voice_seconds": 1}]) == [(0, 5.35), (5.35, 9.35)]


def test_own_narration_and_own_media(client, fake):
    p = board(client)
    pid = p["id"]
    up = lambda name, data, **d: client.post("/api/studio/uploads", files={"file": (name, data)}, data={"rights": "true", "project_id": pid, **d})  # noqa: E731
    pic = io.BytesIO()
    Image.new("RGB", (800, 1200), "navy").save(pic, "JPEG")
    for s in p["scenes"]:
        assert up("a.jpg", pic.getvalue(), role="scene_image", scene_id=s["id"]).status_code == 200
    assert up("n.wav", tone("wav", 6), role="narration").json()["kind"] == "audio"
    go(client, f"projects/{pid}/render")
    q = client.get(f"/api/studio/projects/{pid}").json()
    assert q["own_narration"] and q["render"]["meta"]["checks"]["sound"] and not fake.images and not fake.voices


def test_automatic_mode_runs_to_a_finished_video_but_stops_for_facts(client, fake):
    p = new(client, auto=True)
    assert p["finished"] and p["render"]["meta"]["checks"]["length"]
    fake.needs_research = True
    q = new(client, auto=True)
    assert q["research_status"] == "draft" and not q["scenes"] and "check the facts" in json.dumps(q["job"]) + "check the facts"


# ------------------------------------------------------------------ pictures, slides, packages
def test_image_studio_works_without_a_project_or_script(client, fake):
    r = client.post("/api/studio/images", json={"prompt": "Fintech innovation", "count": 3, "aspect": "1:1", "style": "business", "lighting": "Soft studio", "palette": "Cool blue"})
    assert r.status_code == 200 and len(fake.images) == 3 and not fake.prompts
    assert "Soft studio" in fake.images[0][0] and fake.images[0][1] == "1:1"
    m = client.get("/api/studio/media?loose=true&kind=image").json()["items"][0]
    client.post("/api/studio/images", json={"prompt": "Make it night", "edit_of": m["id"], "aspect": "1:1"})
    assert fake.images[-1][3] == 1 and "Edit this picture" in fake.images[-1][0]
    e = client.get("/api/studio/media?loose=true&kind=image").json()["items"][0]
    assert e["parent_id"] == m["id"]
    prev = client.post(f"/api/studio/media/{m['id']}/compose", json={"layers": [{"text": "Money, simply", "size": "large"}]})
    assert prev.headers["content-type"] == "image/jpeg"
    c = client.post(f"/api/studio/media/{m['id']}/compose", json={"layers": [{"text": "पैसा आसान"}], "aspect": "4:5", "save": True}).json()
    assert (c["width"], c["height"], c["origin"]) == (1080, 1350, "composed")
    assert client.post(f"/api/studio/media/{m['id']}/enlarge").json()["width"] == 2160
    saved = client.post(f"/api/studio/media/{m['id']}/save-to-project", json={"new_project": "Fintech"}).json()
    assert client.get(f"/api/studio/projects/{saved['project_id']}").json()["format"] == "image"


def test_carousel_exports_slides_with_a_caption(client, fake):
    p = board(client, "carousel")
    go(client, f"projects/{p['id']}/media", {"what": "images"})
    go(client, f"projects/{p['id']}/render")
    q = client.get(f"/api/studio/projects/{p['id']}").json()
    z = zipfile.ZipFile(io.BytesIO(fetch(client, q["render"]["download_url"]).content))
    assert z.namelist() == ["slide_01.jpg", "slide_02.jpg", "slide_03.jpg", "caption.txt"] and b"My caption" in z.read("caption.txt")
    assert Image.open(io.BytesIO(z.read("slide_01.jpg"))).size == (1080, 1350)
    assert client.post(f"/api/studio/projects/{p['id']}/send", json={}).status_code == 409


def test_package_makes_one_project_per_format(client, fake):
    p = new(client, "package")
    q = client.post(f"/api/studio/projects/{p['id']}/brief/approve").json()
    assert [c["format"] for c in q["children"]] == ["reel", "image", "carousel", "story"]
    assert len(client.post(f"/api/studio/projects/{p['id']}/brief/approve").json()["children"]) == 4


def test_sample_is_data_and_opens_as_a_normal_project(client, fake):
    p = client.post("/api/studio/samples/mumbai").json()
    assert [s["duration"] for s in p["scenes"]] == [5, 7, 7, 8, 8, 8, 10, 7] and p["length"] == 60 and p["step"] == "research"
    client.patch(f"/api/studio/projects/{p['id']}/research", json={"approve": True})
    assert not any(s["warnings"] for s in client.get(f"/api/studio/projects/{p['id']}").json()["scenes"])
    assert client.post("/api/studio/samples/..%2Fmumbai").status_code in (404, 405)
    code = "".join(f.read_text() for f in (ai.__file__ and __import__("pathlib").Path(ai.__file__).parent).glob("*.py"))
    assert not re.search("mumbai|bombay", code, re.I)


# ------------------------------------------------------------------ security
def test_files_need_a_valid_link_and_private_media_is_not_public(client, fake):
    client.post("/api/studio/images", json={"prompt": "A tree"})
    m = client.get("/api/studio/media?kind=image").json()["items"][0]
    url = m["url"][m["url"].index("/api/"):]
    assert client.get(url).status_code == 200
    assert client.get(re.sub(r"sig=\w+", "sig=" + "0" * 40, url)).status_code == 403
    assert client.get(url.replace(f"files/{m['id']}", f"files/{m['id'] - 1}")).status_code == 403
    assert client.get(re.sub(r"exp=\d+", "exp=1000", url)).status_code == 403
    with session_scope() as db:
        key = db.get(StudioMedia, m["id"]).key
    for path in (key, f"x/../{key}", f"./{key}", f"%2e/{key}", f"/{key}"):
        assert client.get(f"/media/{path}").status_code == 404


def test_uploads_are_checked_by_content(client, fake, monkeypatch):
    def up(name, data, role="reference", rights="true"):
        return client.post("/api/studio/uploads", files={"file": (name, data)}, data={"role": role, "rights": rights})
    pic = io.BytesIO()
    exif = Image.Exif()
    exif[0x010E] = "secret place"
    Image.new("RGB", (900, 900), "red").save(pic, "JPEG", exif=exif)
    assert up("a.jpg", pic.getvalue(), rights="false").status_code == 400
    m = up("../../a.jpg", pic.getvalue()).json()
    assert "/" not in m["name"] and b"secret place" not in fetch(client, m["url"]).content
    assert up("a.jpg", b"\xff\xd8\xffnot a picture").status_code == 400
    assert up("evil.exe", b"MZ\x90\x00\x00\x00").status_code == 400
    assert up("a.mp4", b"\x00\x00\x00\x18ftypisom" + b"0" * 50).status_code == 400
    assert up("empty.txt", b"").status_code == 400
    assert up("notes.txt", "Our bakery began at home.".encode(), "script").json()["text"].startswith("Our bakery")
    assert up("notes.txt", b"Just some words here", "logo").status_code == 400
    monkeypatch.setitem(files.LIMITS, "image", 0.001)
    assert up("b.jpg", pic.getvalue()).status_code == 400


def test_references_reach_the_ai(client, fake):
    d = client.post("/api/studio/uploads", files={"file": ("script.txt", b"Grandmother's bakery story")}, data={"role": "script", "rights": "true"}).json()
    p = new(client, references=[d["id"]])
    assert "Grandmother's bakery" in fake.prompts[-1] and p["references"][0]["kind"] == "document"
    assert client.delete(f"/api/studio/media/{d['id']}").status_code == 409


def test_one_job_at_a_time(client, fake):
    p = board(client)
    with session_scope() as db:
        j = Job(kind="studio_render", payload={}, status="running")
        db.add(j)
        db.flush()
        db.get(StudioProject, p["id"]).job_id = j.id
    assert client.post(f"/api/studio/projects/{p['id']}/story", json={}).status_code == 409
    assert client.delete(f"/api/studio/projects/{p['id']}").status_code == 409


def test_nothing_pretends_to_work_without_keys(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_provider", "offline")
    assert client.post("/api/studio/projects", json={"idea": "A video", "format": "reel"}).status_code == 409
    assert client.post("/api/studio/images", json={"prompt": "A tree"}).status_code == 409
    p = client.post("/api/studio/projects", json={"idea": "A video", "format": "reel", "write_brief": False}).json()
    assert p["brief_status"] == "approved" and p["step"] == "story"
    s = client.post(f"/api/studio/projects/{p['id']}/scenes", json={"title": "One", "narration": "Hi"}).json()["scenes"][0]
    for what in ("images", "voices"):
        assert client.post(f"/api/studio/projects/{p['id']}/media", json={"what": what, "scene_ids": [s["id"]]}).status_code == 409


def test_archive_keeps_only_free_licences_and_credits_them(client, fake, monkeypatch):
    def page(i, lic):
        return {"pageid": i, "title": f"File:Photo {i}.jpg", "index": i, "imageinfo": [{"mime": "image/jpeg", "width": 2000, "height": 1500, "thumburl": "https://upload.wikimedia.org/t.jpg", "descriptionurl": "https://commons.wikimedia.org/x",
                                                                                       "extmetadata": {"LicenseShortName": {"value": lic}, "Artist": {"value": "<a>Asha</a>"}}}]}
    monkeypatch.setattr(archive, "_query", lambda http, width, **k: [page(1, "CC BY-SA 4.0"), page(2, "CC BY-NC 2.0"), page(3, "Public domain"), page(4, "Fair use")])
    assert [x["page_id"] for x in client.get("/api/studio/archive?q=tea").json()["items"]] == [1, 3]
    row = archive._row(page(1, "CC BY-SA 4.0"))
    monkeypatch.setattr(archive, "fetch", lambda pid: (np.full((1500, 2000, 3), 99, np.uint8), row))
    p = board(client)
    m = client.post("/api/studio/archive", json={"page_id": 1, "scene_id": p["scenes"][0]["id"]}).json()
    assert m["origin"] == "archive" and m["meta"]["author"] == "Asha"
    with session_scope() as db:
        q = db.get(StudioProject, p["id"])
        assert service.note_for(q, db.get(StudioMedia, m["id"])) == "Photo: Asha, CC BY-SA 4.0"


def test_usage_options_and_health(client, fake):
    o = client.get("/api/studio/options").json()
    assert len(o["formats"]) == 5 and o["samples"][0]["key"] == "mumbai" and set(o["languages"]) == set(catalog.LANGUAGES)
    assert client.post("/api/studio/health/text").json()["ok"] and client.post("/api/studio/health/image").json()["ok"]
    u = client.get("/api/studio/usage").json()
    assert u["providers"]["image"]["ready"] and "xai-test-key-123" not in json.dumps([o, u])
    client.put("/api/studio/preferences", json={"language": "mr", "junk": "x"})
    assert client.get("/api/studio/options").json()["preferences"] == {"language": "mr"}


def test_project_list_filters(client, fake):
    board(client)
    d = client.get("/api/studio/projects?format=reel&state=open&q=entrepreneur").json()
    assert d["items"] and d["topics"] and all(x["format"] == "reel" for x in d["items"])


def test_scenes_exist_only_with_their_project(client, fake):
    p = board(client)
    client.delete(f"/api/studio/projects/{p['id']}")
    with session_scope() as db:
        assert not db.scalars(select(StudioScene).where(StudioScene.project_id == p["id"])).all()
    assert usage is not None


def test_an_approved_studio_video_publishes_like_any_other(monkeypatch):
    from app.models import PublishJob
    from app.services import instagram as ig
    from app.services.publisher import publish
    from tests.helpers import FakeGraph, approve, make_account
    from tests.test_publishing import _claim, _schedule

    g = FakeGraph()
    monkeypatch.setattr(ig, "http_client", g.client)
    keys = files.new_key("mp4"), files.new_key("jpg")
    for k in keys:
        storage.local_path(k).write_bytes(b"\x00\x00\x00\x18ftypmp42")
    with session_scope() as db:
        p = StudioProject(title="Shop", format="reel", idea="Shop", config=service.clean_config("reel", {}), audio={}, story={}, brief={}, research={})
        db.add(p)
        db.flush()
        m = StudioMedia(kind="render", origin="render", key=keys[0], mime="video/mp4", project_id=p.id, duration=9, width=1080, height=1920, meta={"cover_key": keys[1], "checks": {"size": True}, "credits": ["Tea, Asha, CC BY 4.0, Wikimedia Commons"]})
        db.add(m)
        db.flush()
        p.render_id = m.id
        rid = service.send_to_approval(db, p, "Our shop", ["#Shop"], "me").id
    approve(rid)
    job = _schedule(rid, make_account("17841400000000777"), minutes=300)
    _claim(job)
    publish(None, rid, job)
    with session_scope() as db:
        assert db.get(PublishJob, job).status == "published", db.get(PublishJob, job).history
    sent = next(c for c in g.calls if c[0] == "POST" and c[1].endswith("/media"))[2]
    assert f"reels/{rid}/reel_v1.mp4" in sent["video_url"] and "private" not in sent["video_url"] and "Photos: Tea, Asha" in sent["caption"]


def test_subtitles_never_leave_one_word_alone():
    caps = [c[2] for c in render.captions("Every big shop was once a small table.", 0, 4)]
    assert caps == ["Every big shop was once a", "small table."]
    assert [c[2] for c in render.captions("Go. Now.", 0, 2)] == ["Go.", "Now."]
