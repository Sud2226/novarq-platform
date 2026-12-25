from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Fact, FactStatus, Scope
from ..serializers import fact as ser
from ..services import research
from ..services.providers import llm

router = APIRouter(prefix="/api", tags=["research"])
CATEGORIES = ["fashion", "technology", "games", "social", "mumbai", "food", "nightlife", "movies", "television", "music",
              "brands", "cricket", "festivals", "history", "childhood"]


class SourceIn(BaseModel):
    url: str
    title: str = ""
    publisher: str = ""
    accessed: str = ""


class FactIn(BaseModel):
    id: str | None = None
    year: int = Field(ge=1900, le=2020)
    year_end: int | None = None
    category: str
    scope: str = Scope.national.value
    title: str
    headline: str = ""
    claim: str
    narration: str = ""
    memory_line: str = ""
    motif: str = "memory_card"
    motif_params: dict = {}
    tags: list[str] = []
    sources: list[SourceIn] = []
    verification_note: str = ""


class FactPatch(BaseModel):
    year: int | None = None
    year_end: int | None = None
    category: str | None = None
    scope: str | None = None
    title: str | None = None
    headline: str | None = None
    claim: str | None = None
    narration: str | None = None
    memory_line: str | None = None
    motif: str | None = None
    tags: list[str] | None = None
    sources: list[SourceIn] | None = None
    verification_note: str | None = None


@router.get("/facts")
def list_facts(year: int | None = None, category: str | None = None, status: str | None = None, scope: str | None = None,
               q: str | None = None, db: Session = Depends(get_db, scope="function")):
    stmt = select(Fact).order_by(Fact.year, Fact.id)
    if category:
        stmt = stmt.where(Fact.category == category)
    if status:
        stmt = stmt.where(Fact.status == status)
    if scope:
        stmt = stmt.where(Fact.scope == scope)
    rows = db.scalars(stmt).all()
    if year:
        rows = [f for f in rows if f.year <= year <= (f.year_end or f.year)]
    if q:
        ql = q.lower()
        rows = [f for f in rows if ql in f"{f.title} {f.claim} {' '.join(f.tags or [])}".lower()]
    return [ser(f) for f in rows]


@router.get("/timeline")
def timeline(db: Session = Depends(get_db, scope="function")):
    grid: dict[int, Counter] = {y: Counter() for y in range(2000, 2018)}
    for f in db.scalars(select(Fact)).all():
        for y in range(max(2000, f.year), min(2017, f.year_end or f.year) + 1):
            grid[y][f"{f.category}:{f.status}"] += 1
    return {"years": [{"year": y, "counts": dict(c)} for y, c in grid.items()], "categories": CATEGORIES,
            "scopes": [s.value for s in Scope]}


def _validate_scope(scope: str):
    if scope not in {s.value for s in Scope}:
        raise HTTPException(400, f"scope must be one of {[s.value for s in Scope]}")


@router.post("/facts")
def create_fact(body: FactIn, db: Session = Depends(get_db, scope="function")):
    _validate_scope(body.scope)
    fid = body.id or re.sub(r"[^a-z0-9]+", "-", f"{body.title}-{body.year}".lower()).strip("-")[:70]
    if db.get(Fact, fid):
        raise HTTPException(409, f"Fact '{fid}' already exists")
    f = Fact(id=fid, **body.model_dump(exclude={"id", "sources"}), sources=[s.model_dump() for s in body.sources],
             status=FactStatus.candidate.value)
    db.add(f)
    db.flush()
    return ser(f)


@router.patch("/facts/{fact_id}")
def patch_fact(fact_id: str, body: FactPatch, db: Session = Depends(get_db, scope="function")):
    f = db.get(Fact, fact_id) or _404()
    data = body.model_dump(exclude_unset=True)
    if "scope" in data:
        _validate_scope(data["scope"])
    if "sources" in data:
        data["sources"] = [s if isinstance(s, dict) else s.model_dump() for s in data["sources"]]
    content_changed = any(k in data for k in ("claim", "sources", "year", "year_end", "narration", "headline"))
    for k, v in data.items():
        setattr(f, k, v)
    if content_changed and f.status in (FactStatus.verified.value, FactStatus.source_checked.value):
        f.status, f.verified_by, f.verified_at = FactStatus.candidate.value, "", None  # edits must be re-verified
    return ser(f)


@router.post("/facts/{fact_id}/check-sources")
def check(fact_id: str, db: Session = Depends(get_db, scope="function")):
    f = db.get(Fact, fact_id) or _404()
    if not f.sources:
        raise HTTPException(400, "Add at least one source URL first")
    result = research.check_sources(f)
    f.source_check = result
    if result["ok"] and f.status == FactStatus.candidate.value:
        f.status = FactStatus.source_checked.value
    return ser(f)


class VerifyIn(BaseModel):
    editor: str = Field(min_length=2)
    note: str = ""


@router.post("/facts/{fact_id}/verify")
def verify(fact_id: str, body: VerifyIn, db: Session = Depends(get_db, scope="function")):
    f = db.get(Fact, fact_id) or _404()
    if not f.sources:
        raise HTTPException(400, "A fact needs at least one source before it can be verified")
    if not f.narration:
        f.narration = f.claim
    f.status, f.verified_by, f.verified_at = FactStatus.verified.value, body.editor, datetime.now(timezone.utc)
    if body.note:
        f.verification_note = body.note
    return ser(f)


@router.post("/facts/{fact_id}/reject")
def reject(fact_id: str, body: VerifyIn, db: Session = Depends(get_db, scope="function")):
    f = db.get(Fact, fact_id) or _404()
    f.status, f.verification_note = FactStatus.rejected.value, body.note or f.verification_note
    return ser(f)


class ProposeIn(BaseModel):
    year: int = Field(ge=2000, le=2017)
    category: str
    scope_hint: str = ""


@router.post("/research/propose")
def propose(body: ProposeIn, db: Session = Depends(get_db, scope="function")):
    if llm.engine_label() == "offline":
        raise HTTPException(409, "AI research needs ANTHROPIC_API_KEY or OPENAI_API_KEY. You can still add and verify facts manually.")
    try:
        cands = research.propose_candidates(body.year, body.category, body.scope_hint)
    except (llm.LLMError, llm.LLMUnavailable) as e:
        raise HTTPException(502, str(e)) from e
    created = []
    for c in cands:
        if db.get(Fact, c["id"]):
            continue
        scope = c.get("scope") if c.get("scope") in {s.value for s in Scope} else Scope.national.value
        f = Fact(id=c["id"], year=int(c.get("year") or body.year), year_end=c.get("year_end"), category=body.category, scope=scope,
                 title=c.get("title", "")[:200], headline=c.get("headline", "")[:60], claim=c.get("claim", ""),
                 narration=c.get("narration", ""), memory_line=c.get("memory_line", ""), sources=c.get("sources", []),
                 status=FactStatus.candidate.value, verification_note=c["verification_note"])
        db.add(f)
        created.append(f)
    db.flush()
    return [ser(f) for f in created]


def _404():
    raise HTTPException(404, "Not found")
