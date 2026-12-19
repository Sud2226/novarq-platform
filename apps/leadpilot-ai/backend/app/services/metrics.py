from sqlalchemy import case, func, select

from ..deps import Ctx
from ..models import Activity, Lead, Opportunity, PIPELINE_STAGES
from . import crm

OPEN_STAGES = ("new", "contacted", "qualified", "proposal", "negotiation")


def summary(ctx: Ctx) -> dict:
    n = crm.now()
    month_start = n.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    day_end = n.replace(hour=0, minute=0, second=0, microsecond=0) + crm.timedelta(days=1)
    leads = crm.lead_query(ctx).subquery()
    lr = ctx.db.execute(
        select(
            func.count(),
            func.count().filter(leads.c.created_at >= month_start),
            func.count().filter(leads.c.status == "qualified"),
            func.count().filter(leads.c.status == "won"),
            func.count().filter(leads.c.status.in_(("won", "lost"))),
            func.count().filter(leads.c.next_follow_up_at < day_end, leads.c.status.notin_(("won", "lost"))),
        ).select_from(leads)
    ).one()
    opps = crm.opp_query(ctx).subquery()
    orow = ctx.db.execute(
        select(
            func.count().filter(opps.c.stage.in_(OPEN_STAGES)),
            func.count().filter(opps.c.stage == "won"),
            func.count().filter(opps.c.stage == "lost"),
            func.coalesce(func.sum(case((opps.c.stage.in_(OPEN_STAGES), opps.c.amount), else_=0)), 0),
            func.coalesce(func.sum(case((opps.c.stage == "won", opps.c.amount), else_=0)), 0),
        ).select_from(opps)
    ).one()
    acts = crm.activity_query(ctx).subquery()
    overdue = ctx.db.scalar(select(func.count()).select_from(acts).where(acts.c.completed_at.is_(None), acts.c.due_at < n))
    due_today = ctx.db.scalar(select(func.count()).select_from(acts).where(acts.c.completed_at.is_(None), acts.c.due_at >= n, acts.c.due_at < day_end))
    total, new_month, qualified, won_leads, closed_leads, lead_followups = lr
    won_o, lost_o = orow[1], orow[2]
    closed = won_o + lost_o
    return {
        "total_leads": total,
        "new_leads_this_month": new_month,
        "qualified_leads": qualified,
        "open_opportunities": orow[0],
        "won_opportunities": won_o,
        "lost_opportunities": lost_o,
        "follow_ups_due": lead_followups + due_today,
        "overdue_activities": overdue,
        "pipeline_value": float(orow[3]),
        "won_value": float(orow[4]),
        "conversion_rate": round(100 * won_o / closed, 1) if closed else 0.0,
        "lead_conversion_rate": round(100 * won_leads / total, 1) if total else 0.0,
    }


def pipeline(ctx: Ctx) -> list[dict]:
    opps = crm.opp_query(ctx).subquery()
    rows = dict(
        (r[0], (r[1], float(r[2])))
        for r in ctx.db.execute(select(opps.c.stage, func.count(), func.coalesce(func.sum(opps.c.amount), 0)).group_by(opps.c.stage)).all()
    )
    return [{"stage": s, "count": rows.get(s, (0, 0))[0], "value": rows.get(s, (0, 0.0))[1]} for s in PIPELINE_STAGES]


def follow_ups(ctx: Ctx, days: int = 7) -> dict:
    n = crm.now()
    horizon = n + crm.timedelta(days=days)
    nm = crm.names(ctx)
    leads = list(ctx.db.scalars(
        crm.lead_query(ctx).where(Lead.next_follow_up_at.is_not(None), Lead.next_follow_up_at < horizon, Lead.status.notin_(("won", "lost"))).order_by(Lead.next_follow_up_at).limit(50)
    ))
    acts = list(ctx.db.scalars(
        crm.activity_query(ctx).where(Activity.completed_at.is_(None), Activity.due_at.is_not(None), Activity.due_at < horizon).order_by(Activity.due_at).limit(50)
    ))
    titles = {l.id: l.title for l in leads}
    missing = [a.lead_id for a in acts if a.lead_id and a.lead_id not in titles]
    if missing:
        titles.update(dict(ctx.db.execute(select(Lead.id, Lead.title).where(Lead.id.in_(missing))).all()))
    return {
        "leads": [
            {"id": l.id, "title": l.title, "next_follow_up_at": l.next_follow_up_at, "overdue": l.next_follow_up_at < n,
             "priority": l.priority, "status": l.status, "assignee_name": nm.get(l.assigned_to)}
            for l in leads
        ],
        "activities": [
            {"id": a.id, "lead_id": a.lead_id, "lead_title": titles.get(a.lead_id), "activity_type": a.activity_type,
             "description": a.description, "due_at": a.due_at, "overdue": a.due_at < n, "assignee_name": nm.get(a.assigned_to)}
            for a in acts
        ],
    }


def recent_activities(ctx: Ctx, limit: int = 10) -> list[dict]:
    nm = crm.names(ctx)
    acts = list(ctx.db.scalars(crm.activity_query(ctx).order_by(Activity.created_at.desc()).limit(limit)))
    lead_ids = [a.lead_id for a in acts if a.lead_id]
    titles = dict(ctx.db.execute(select(Lead.id, Lead.title).where(Lead.id.in_(lead_ids))).all()) if lead_ids else {}
    return [
        {"id": a.id, "lead_id": a.lead_id, "lead_title": titles.get(a.lead_id), "activity_type": a.activity_type,
         "description": a.description, "created_at": a.created_at, "completed_at": a.completed_at, "assignee_name": nm.get(a.assigned_to)}
        for a in acts
    ]


def stagnant_opportunities(ctx: Ctx, days: int = 14) -> list[dict]:
    cutoff = crm.now() - crm.timedelta(days=days)
    opps = ctx.db.scalars(crm.opp_query(ctx).where(Opportunity.stage.in_(OPEN_STAGES), Opportunity.stage_changed_at < cutoff).order_by(Opportunity.stage_changed_at).limit(25))
    return [{"id": o.id, "name": o.name, "stage": o.stage, "amount": float(o.amount), "days_in_stage": (crm.now() - o.stage_changed_at).days} for o in opps]


def onboarding(ctx: Ctx) -> dict:
    """Getting-started checklist + navigation badge counts for the current user."""
    from ..models import AIActionApproval, AIAgentRun, Membership

    def exists(q) -> bool:
        return ctx.db.scalar(select(q.exists())) or False

    leads = crm.lead_query(ctx)
    steps = [
        {"key": "lead", "done": exists(leads)},
        {"key": "activity", "done": exists(crm.activity_query(ctx))},
        {"key": "opportunity", "done": exists(crm.opp_query(ctx))},
        {"key": "ai", "done": exists(select(AIAgentRun.id).where(AIAgentRun.tenant_id == ctx.tenant_id, AIAgentRun.user_id == ctx.user.id))},
        {"key": "approval", "done": exists(select(AIActionApproval.id).where(AIActionApproval.tenant_id == ctx.tenant_id, AIActionApproval.approved_by == ctx.user.id))},
    ]
    if ctx.at_least("admin"):
        team = ctx.db.scalar(select(func.count()).select_from(Membership).where(Membership.tenant_id == ctx.tenant_id)) or 0
        steps.append({"key": "team", "done": team > 1})
    acts = crm.activity_query(ctx).subquery()
    overdue = ctx.db.scalar(select(func.count()).select_from(acts).where(acts.c.completed_at.is_(None), acts.c.due_at < crm.now())) or 0
    pq = select(func.count()).select_from(AIActionApproval).where(AIActionApproval.tenant_id == ctx.tenant_id, AIActionApproval.status == "pending")
    if not ctx.sees_all:
        pq = pq.where(AIActionApproval.requested_by == ctx.user.id)
    return {"steps": steps, "completed": sum(s["done"] for s in steps), "total": len(steps),
            "overdue_activities": overdue, "pending_approvals": ctx.db.scalar(pq) or 0}
