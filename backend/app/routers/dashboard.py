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


@router.get("/onboarding")
def onboarding(ctx: Ctx = Depends(get_ctx)):
    return metrics.onboarding(ctx)


@router.post("/sample-data", status_code=201)
def sample_data(ctx: Ctx = Depends(get_ctx)):
    """Loads 5 example leads into an EMPTY workspace so new users can explore."""
    from fastapi import HTTPException
    from sqlalchemy import select

    from ..models import Lead
    from ..services import sample

    if ctx.db.scalar(select(Lead.id).where(Lead.tenant_id == ctx.tenant_id).limit(1)):
        raise HTTPException(409, "Sample data can only be added to an empty workspace")
    n = sample.load(ctx)
    ctx.db.commit()
    return {"created": n}
