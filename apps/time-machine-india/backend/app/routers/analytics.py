from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..jobs import enqueue
from ..services import insights

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/summary")
def summary(db: Session = Depends(get_db, scope="function")):
    return insights.summary(db)


@router.get("/weekly")
def weekly(db: Session = Depends(get_db, scope="function")):
    return insights.weekly_report(db)


@router.post("/refresh")
def refresh():
    return {"job_id": enqueue("refresh_insights")}
