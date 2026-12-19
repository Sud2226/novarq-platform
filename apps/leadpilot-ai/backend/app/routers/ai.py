import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select

from ..ai import orchestrator
from ..ai.tools import AGENTS, TOOLS
from ..config import get_settings
from ..deps import Ctx, get_ctx, require_role
from ..models import AIActionApproval, AIAgentRun, AIUsage
from ..schemas import AgentRunIn, AgentRunOut, ApprovalOut, ChatIn, ChatOut
from ..security import limiter

router = APIRouter(prefix="/ai", tags=["ai"])


def _limit(ctx: Ctx):
    if not limiter().hit(f"ai:{ctx.user.id}", 20):
        raise HTTPException(429, "Too many AI requests, wait a minute")


@router.get("/config")
def config(ctx: Ctx = Depends(get_ctx)):
    s = get_settings()
    return {
        "provider": s.resolved_ai_provider,
        "model": s.ai_model if s.resolved_ai_provider == "anthropic" else "leadpilot-mock-1",
        "agents": {k: {"brief": v["brief"], "tools": v["tools"]} for k, v in AGENTS.items()},
        "tools": [{"name": t.name, "permission": t.permission, "requires_approval": t.requires_approval, "pre_authorisable": t.pre_authorisable, "description": t.description} for t in TOOLS.values()],
    }


@router.post("/copilot/chat", response_model=ChatOut)
def chat(body: ChatIn, ctx: Ctx = Depends(get_ctx), preauthorise: list[str] = Query(default=[])):
    _limit(ctx)
    return orchestrator.run_agent(ctx, message=body.message, history=[h.model_dump() for h in body.history], lead_id=body.lead_id, preauthorise=preauthorise)


@router.post("/agents/run", response_model=ChatOut)
def run_agent(body: AgentRunIn, ctx: Ctx = Depends(get_ctx)):
    _limit(ctx)
    agent = AGENTS[body.agent_type]
    if body.agent_type in ("lead_assistant", "proposal_assistant") and not body.lead_id:
        raise HTTPException(422, "This agent needs a lead_id")
    return orchestrator.run_agent(ctx, message=body.instruction or agent["default"], history=[], agent_type=body.agent_type, lead_id=body.lead_id)


@router.get("/agents/runs", response_model=list[AgentRunOut])
def runs(ctx: Ctx = Depends(get_ctx), limit: int = Query(50, ge=1, le=200)):
    q = select(AIAgentRun).where(AIAgentRun.tenant_id == ctx.tenant_id)
    if not ctx.sees_all:
        q = q.where(AIAgentRun.user_id == ctx.user.id)
    return list(ctx.db.scalars(q.order_by(AIAgentRun.created_at.desc()).limit(limit)))


@router.get("/approvals", response_model=list[ApprovalOut])
def approvals(ctx: Ctx = Depends(get_ctx), status: str = Query("pending", pattern="^(pending|executed|rejected|failed|expired|all)$")):
    q = select(AIActionApproval).where(AIActionApproval.tenant_id == ctx.tenant_id)
    if status != "all":
        q = q.where(AIActionApproval.status == status)
    if not ctx.sees_all:
        q = q.where(AIActionApproval.requested_by == ctx.user.id)
    return list(ctx.db.scalars(q.order_by(AIActionApproval.created_at.desc()).limit(100)))


@router.post("/approvals/{approval_id}/approve", response_model=ApprovalOut)
def approve(approval_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    return orchestrator.decide(ctx, approval_id, True)


@router.post("/approvals/{approval_id}/reject", response_model=ApprovalOut)
def reject(approval_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    return orchestrator.decide(ctx, approval_id, False)


@router.get("/usage")
def usage(ctx: Ctx = Depends(require_role("admin"))):
    rows = ctx.db.execute(
        select(AIUsage.provider, AIUsage.model, func.count(), func.sum(AIUsage.input_tokens), func.sum(AIUsage.output_tokens), func.sum(AIUsage.estimated_cost))
        .where(AIUsage.tenant_id == ctx.tenant_id).group_by(AIUsage.provider, AIUsage.model)
    ).all()
    return [{"provider": p, "model": m, "requests": n, "input_tokens": int(i or 0), "output_tokens": int(o or 0), "estimated_cost_usd": float(c or 0)} for p, m, n, i, o, c in rows]
