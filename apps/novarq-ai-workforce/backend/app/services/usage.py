from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.models import UsageMetric, Organisation, SubscriptionPlan, DigitalEmployee, User


def period() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def get_usage(db: Session, org_id: str, metric: str) -> int:
    m = db.scalar(select(UsageMetric).where(UsageMetric.org_id == org_id, UsageMetric.period == period(),
                                            UsageMetric.metric == metric))
    return m.value if m else 0


def incr(db: Session, org_id: str, metric: str, by: int = 1):
    m = db.scalar(select(UsageMetric).where(UsageMetric.org_id == org_id, UsageMetric.period == period(),
                                            UsageMetric.metric == metric).with_for_update())
    if not m:
        m = UsageMetric(org_id=org_id, period=period(), metric=metric, value=0)
        db.add(m)
    m.value += by


def plan_for(db: Session, org_id: str) -> SubscriptionPlan | None:
    org = db.get(Organisation, org_id)
    return db.get(SubscriptionPlan, org.plan_id) if org and org.plan_id else None


def enforce_limit(db: Session, org_id: str, kind: str):
    plan = plan_for(db, org_id)
    if not plan:
        return
    if kind == "executions" and get_usage(db, org_id, "executions") >= plan.max_executions_month:
        raise HTTPException(402, f"Monthly execution limit of the {plan.name} plan reached")
    if kind == "documents" and get_usage(db, org_id, "documents") >= plan.max_documents_month:
        raise HTTPException(402, f"Monthly document limit of the {plan.name} plan reached")
    if kind == "digital_employees":
        n = db.scalar(select(func.count()).select_from(DigitalEmployee).where(
            DigitalEmployee.org_id == org_id, DigitalEmployee.deleted_at.is_(None)))
        if n >= plan.max_digital_employees:
            raise HTTPException(402, f"The {plan.name} plan allows {plan.max_digital_employees} digital employees")
    if kind == "users":
        n = db.scalar(select(func.count()).select_from(User).where(User.org_id == org_id, User.deleted_at.is_(None)))
        if n >= plan.max_users:
            raise HTTPException(402, f"The {plan.name} plan allows {plan.max_users} users")
