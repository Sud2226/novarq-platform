from fastapi import APIRouter, Depends, Query

from ..deps import Ctx, get_ctx
from ..services import metrics

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary")
def summary(ctx: Ctx = Depends(get_ctx)):
    return metrics.summary(ctx)


@router.get("/pipeline")
def pipeline(ctx: Ctx = Depends(get_ctx)):
    return {"stages": metrics.pipeline(ctx), "stagnant": metrics.stagnant_opportunities(ctx)}


@router.get("/follow-ups")
def follow_ups(ctx: Ctx = Depends(get_ctx), days: int = Query(7, ge=1, le=60)):
    return metrics.follow_ups(ctx, days)


@router.get("/recent-activities")
def recent(ctx: Ctx = Depends(get_ctx)):
    return metrics.recent_activities(ctx)
