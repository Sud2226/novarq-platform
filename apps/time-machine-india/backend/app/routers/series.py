from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..jobs import enqueue
from ..models import Episode, Reel, ReelStatus, Series
from ..serializers import episode as ser_ep, reel as ser_reel, series as ser_series

router = APIRouter(prefix="/api", tags=["series"])


@router.get("/series")
def list_series(db: Session = Depends(get_db, scope="function")):
    return [ser_series(s, with_episodes=True) for s in db.scalars(select(Series).order_by(Series.code)).all()]


class SeriesIn(BaseModel):
    title: str
    theme: str = ""
    categories: list[str] = []
    color: str = "#f5b041"


@router.post("/series")
def create_series(body: SeriesIn, db: Session = Depends(get_db, scope="function")):
    n = (db.scalar(select(func.count(Series.id))) or 0) + 1
    s = Series(code=f"S{n:02d}", **body.model_dump())
    db.add(s)
    db.flush()
    return ser_series(s, True)


class EpisodeIn(BaseModel):
    title: str
    brief: str = ""
    focus_year: int | None = Field(default=None, ge=2000, le=2017)
    year_from: int | None = Field(default=None, ge=1995, le=2017)
    year_to: int | None = Field(default=None, ge=2000, le=2020)
    categories: list[str] = []
    fact_ids: list[str] = []


@router.post("/series/{series_id}/episodes")
def create_episode(series_id: int, body: EpisodeIn, db: Session = Depends(get_db, scope="function")):
    s = db.get(Series, series_id) or _404()
    num = (db.scalar(select(func.max(Episode.number)).where(Episode.series_id == s.id)) or 0) + 1
    e = Episode(series_id=s.id, number=num, **body.model_dump())
    db.add(e)
    db.flush()
    return ser_ep(e)


class EpisodePatch(BaseModel):
    title: str | None = None
    brief: str | None = None
    focus_year: int | None = None
    year_from: int | None = None
    year_to: int | None = None
    categories: list[str] | None = None
    fact_ids: list[str] | None = None


@router.patch("/episodes/{episode_id}")
def patch_episode(episode_id: int, body: EpisodePatch, db: Session = Depends(get_db, scope="function")):
    e = db.get(Episode, episode_id) or _404()
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(e, k, v)
    return ser_ep(e)


@router.post("/episodes/{episode_id}/generate")
def generate(episode_id: int, db: Session = Depends(get_db, scope="function")):
    e = db.get(Episode, episode_id) or _404()
    busy = db.scalar(select(Reel).where(Reel.episode_id == e.id, Reel.status == ReelStatus.generating.value))
    if busy:
        raise HTTPException(409, f"Reel #{busy.id} for this episode is already generating")
    r = Reel(episode_id=e.id, title=e.title)
    db.add(r)
    db.commit()
    job_id = enqueue("generate_reel", reel_id=r.id, from_stage="script")
    db.refresh(r)
    return {"reel": ser_reel(r), "job_id": job_id}


def _404():
    raise HTTPException(404, "Not found")
