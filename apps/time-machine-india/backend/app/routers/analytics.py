from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ..db import get_db
from ..jobs import enqueue
from ..services import insights
from ..social import access

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/summary")
def summary(request: Request, db: Session = Depends(get_db, scope="function")):
    return insights.summary(db, access.instagram_ids(db, request))


@router.get("/weekly")
def weekly(request: Request, db: Session = Depends(get_db, scope="function")):
    return insights.weekly_report(db, access.instagram_ids(db, request))


@router.post("/refresh")
def refresh():
    return {"job_id": enqueue("refresh_insights")}
