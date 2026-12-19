"""Digital employees, workflows, executions, webhooks."""
import secrets
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func, case
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import Principal, get_principal, require, get_owned
from app.engine.catalog import NODE_CATALOG
from app.engine.graph import save_version, validate_graph
from app.engine.templates import TEMPLATES, TEMPLATES_BY_KEY, template_graph
from app.engine.triggers import start_execution, compute_next_run
from app.models import (DigitalEmployee, Department, User, Workflow, WorkflowVersion, WorkflowExecution, ExecutionLog,
                        Approval)
from app.services.audit import audit_p
from app.services.usage import enforce_limit

router = APIRouter(tags=["workforce"])

TRIGGERS = {"manual", "schedule", "email", "webhook", "file", "event", "api"}


# ================================================================= digital employees
class EmployeeIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    role_title: str = ""
    avatar: str = "bot-blue"
    department_id: Optional[str] = None
    responsibilities: list[str] = []
    skills: list[str] = []
    connected_apps: list[str] = []
    schedule: dict = {}
    supervisor_id: Optional[str] = None
    permissions: dict = {}
    hourly_minutes_saved: int = Field(6, ge=0, le=600)


class EmployeeUpdate(EmployeeIn):
    name: Optional[str] = None  # type: ignore


def employee_stats(db: Session, emp_ids: list[str]) -> dict:
    if not emp_ids:
        return {}
    rows = db.execute(select(WorkflowExecution.digital_employee_id, func.count(),
                             func.sum(case((WorkflowExecution.status == "succeeded", 1), else_=0)),
                             func.sum(case((WorkflowExecution.status == "failed", 1), else_=0)),
                             func.max(WorkflowExecution.created_at))
                      .where(WorkflowExecution.digital_employee_id.in_(emp_ids))
                      .group_by(WorkflowExecution.digital_employee_id)).all()
    wf = dict(db.execute(select(Workflow.digital_employee_id, func.count()).where(
        Workflow.digital_employee_id.in_(emp_ids), Workflow.deleted_at.is_(None)).group_by(Workflow.digital_employee_id)).all())
    out = {i: {"executions": 0, "succeeded": 0, "failed": 0, "success_rate": None, "last_run_at": None,
               "workflows": wf.get(i, 0)} for i in emp_ids}
    for eid, total, ok, failed, last in rows:
        done = (ok or 0) + (failed or 0)
        out[eid].update(executions=total, succeeded=ok or 0, failed=failed or 0, last_run_at=last,
                        success_rate=round(100 * (ok or 0) / done, 1) if done else None)
    return out


def emp_out(e: DigitalEmployee, stats: dict) -> dict:
    return {"id": e.id, "name": e.name, "role_title": e.role_title, "avatar": e.avatar,
            "department_id": e.department_id, "department": e.department.name if e.department else None,
            "responsibilities": e.responsibilities, "skills": e.skills, "connected_apps": e.connected_apps,
            "schedule": e.schedule, "status": e.status, "supervisor_id": e.supervisor_id,
            "supervisor": e.supervisor.full_name if e.supervisor else None, "permissions": e.permissions,
            "hourly_minutes_saved": e.hourly_minutes_saved, "created_at": e.created_at,
            "stats": stats.get(e.id, {})}


def _check_refs(db, p, data):
    if data.get("department_id"):
        get_owned(db, Department, data["department_id"], p.org_id)
    if data.get("supervisor_id"):
        get_owned(db, User, data["supervisor_id"], p.org_id)


@router.get("/employees")
def list_employees(status: Optional[str] = None, p: Principal = Depends(require("employees.read")),
                   db: Session = Depends(get_db)):
    q = select(DigitalEmployee).where(DigitalEmployee.org_id == p.org_id, DigitalEmployee.deleted_at.is_(None))
    if status:
        q = q.where(DigitalEmployee.status == status)
    rows = db.scalars(q.order_by(DigitalEmployee.created_at)).all()
    st = employee_stats(db, [e.id for e in rows])
    return [emp_out(e, st) for e in rows]


@router.post("/employees", status_code=201)
def create_employee(data: EmployeeIn, request: Request, p: Principal = Depends(require("employees.write")),
                    db: Session = Depends(get_db)):
    enforce_limit(db, p.org_id, "digital_employees")
    d = data.model_dump()
    _check_refs(db, p, d)
    e = DigitalEmployee(org_id=p.org_id, **d)
    db.add(e)
    db.flush()
    audit_p(db, p, "employee.created", "digital_employee", e.id, {"name": e.name}, request)
    db.commit()
    db.refresh(e)
    return emp_out(e, {})


@router.get("/employees/{emp_id}")
def get_employee(emp_id: str, p: Principal = Depends(require("employees.read")), db: Session = Depends(get_db)):
    e = get_owned(db, DigitalEmployee, emp_id, p.org_id)
    out = emp_out(e, employee_stats(db, [e.id]))
    wfs = db.scalars(select(Workflow).where(Workflow.digital_employee_id == e.id, Workflow.deleted_at.is_(None))).all()
    out["workflows"] = [{"id": w.id, "name": w.name, "status": w.status, "trigger_type": w.trigger_type} for w in wfs]
    exs = db.scalars(select(WorkflowExecution).where(WorkflowExecution.digital_employee_id == e.id)
                     .order_by(WorkflowExecution.created_at.desc()).limit(25)).all()
    out["history"] = [exec_out(x) for x in exs]
    return out


@router.patch("/employees/{emp_id}")
def update_employee(emp_id: str, data: EmployeeUpdate, request: Request,
                    p: Principal = Depends(require("employees.write")), db: Session = Depends(get_db)):
    e = get_owned(db, DigitalEmployee, emp_id, p.org_id)
    upd = data.model_dump(exclude_unset=True)
    _check_refs(db, p, upd)
    for k, v in upd.items():
        setattr(e, k, v)
    audit_p(db, p, "employee.updated", "digital_employee", e.id, {"fields": list(upd)}, request)
    db.commit()
    db.refresh(e)
    return emp_out(e, employee_stats(db, [e.id]))


@router.post("/employees/{emp_id}/{action}")
def employee_action(emp_id: str, action: str, request: Request, p: Principal = Depends(require("employees.write")),
                    db: Session = Depends(get_db)):
    e = get_owned(db, DigitalEmployee, emp_id, p.org_id)
    mapping = {"activate": "active", "pause": "paused", "deactivate": "inactive"}
    if action not in mapping:
        raise HTTPException(404, "Unknown action")
    e.status = mapping[action]
    audit_p(db, p, f"employee.{action}d" if action != "pause" else "employee.paused", "digital_employee", e.id,
            None, request)
    db.commit()
    return emp_out(e, employee_stats(db, [e.id]))


@router.delete("/employees/{emp_id}")
def delete_employee(emp_id: str, request: Request, p: Principal = Depends(require("employees.write")),
                    db: Session = Depends(get_db)):
    e = get_owned(db, DigitalEmployee, emp_id, p.org_id)
    e.deleted_at = datetime.now(timezone.utc)
    e.status = "inactive"
    audit_p(db, p, "employee.deleted", "digital_employee", e.id, None, request)
    db.commit()
    return {"ok": True}


# ================================================================= workflows
class WorkflowIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: Optional[str] = None
    category: str = "general"
    digital_employee_id: Optional[str] = None
    trigger_type: str = "manual"
    trigger_config: dict = {}
    input_params: list = []
    output_params: list = []
    retry_config: dict = {"max_retries": 1, "delay_seconds": 2}
    timeout_seconds: int = Field(600, ge=10, le=86400)
    requires_approval: bool = False
    graph: Optional[dict] = None


class WorkflowUpdate(WorkflowIn):
    name: Optional[str] = None  # type: ignore


class GraphIn(BaseModel):
    graph: dict
    note: Optional[str] = None


class RunIn(BaseModel):
    inputs: dict = {}
    payload: dict = {}


def wf_out(w: Workflow, db: Session, full=False) -> dict:
    out = {"id": w.id, "name": w.name, "description": w.description, "category": w.category,
           "digital_employee_id": w.digital_employee_id,
           "digital_employee": w.digital_employee.name if w.digital_employee else None,
           "trigger_type": w.trigger_type, "trigger_config": w.trigger_config, "input_params": w.input_params,
           "output_params": w.output_params, "retry_config": w.retry_config, "timeout_seconds": w.timeout_seconds,
           "requires_approval": w.requires_approval, "status": w.status, "current_version_id": w.current_version_id,
           "next_run_at": w.next_run_at, "template_key": w.template_key, "created_at": w.created_at,
           "updated_at": w.updated_at,
           "webhook_path": f"/api/v1/hooks/{w.webhook_token}" if w.webhook_token else None}
    stats = db.execute(select(func.count(), func.sum(case((WorkflowExecution.status == "succeeded", 1), else_=0)),
                              func.max(WorkflowExecution.created_at))
                       .where(WorkflowExecution.workflow_id == w.id)).one()
    out["stats"] = {"executions": stats[0], "succeeded": stats[1] or 0, "last_run_at": stats[2]}
    if full and w.current_version_id:
        v = db.get(WorkflowVersion, w.current_version_id)
        out["version"] = v.version
        out["graph"] = v.graph
    return out


def _apply_trigger(w: Workflow):
    if w.trigger_type not in TRIGGERS:
        raise HTTPException(422, f"Unknown trigger type {w.trigger_type}")
    if w.trigger_type == "webhook" and not w.webhook_token:
        w.webhook_token = secrets.token_urlsafe(24)
    if w.trigger_type == "schedule":
        from croniter import croniter
        cron = (w.trigger_config or {}).get("cron")
        if not cron or not croniter.is_valid(cron):
            raise HTTPException(422, "Scheduled workflows need a valid cron expression, e.g. '0 9 * * *'")
    w.next_run_at = compute_next_run(w) if w.status == "active" else None


@router.get("/catalog/nodes")
def catalog(p: Principal = Depends(get_principal)):
    return NODE_CATALOG


@router.get("/templates")
def templates(p: Principal = Depends(get_principal)):
    return [{k: v for k, v in t.items() if k != "graph"} | {"steps": [n["data"]["label"] for n in t["graph"]["nodes"]]}
            for t in TEMPLATES]


@router.get("/workflows")
def list_workflows(p: Principal = Depends(require("workflows.read")), db: Session = Depends(get_db)):
    rows = db.scalars(select(Workflow).where(Workflow.org_id == p.org_id, Workflow.deleted_at.is_(None))
                      .order_by(Workflow.updated_at.desc())).all()
    return [wf_out(w, db) for w in rows]


def create_workflow_obj(db: Session, p: Principal, data: WorkflowIn, template_key=None) -> Workflow:
    if data.digital_employee_id:
        get_owned(db, DigitalEmployee, data.digital_employee_id, p.org_id)
    d = data.model_dump(exclude={"graph"})
    w = Workflow(org_id=p.org_id, created_by=p.user_id, template_key=template_key, **d)
    db.add(w)
    db.flush()
    _apply_trigger(w)
    graph = data.graph or {"nodes": [{"id": "start", "type": "trigger.start", "position": {"x": 0, "y": 0},
                                      "data": {"label": "Start", "config": {}}}], "edges": []}
    save_version(db, w, graph, p.user_id, "Initial version")
    return w


@router.post("/workflows", status_code=201)
def create_workflow(data: WorkflowIn, request: Request, p: Principal = Depends(require("workflows.write")),
                    db: Session = Depends(get_db)):
    w = create_workflow_obj(db, p, data)
    audit_p(db, p, "workflow.created", "workflow", w.id, {"name": w.name}, request)
    db.commit()
    return wf_out(w, db, full=True)


class FromTemplateIn(BaseModel):
    template_key: str
    name: Optional[str] = None
    digital_employee_id: Optional[str] = None
    create_employee: bool = True


@router.post("/workflows/from-template", status_code=201)
def from_template(data: FromTemplateIn, request: Request, p: Principal = Depends(require("workflows.write")),
                  db: Session = Depends(get_db)):
    t = TEMPLATES_BY_KEY.get(data.template_key)
    if not t:
        raise HTTPException(404, "Template not found")
    emp_id = data.digital_employee_id
    if not emp_id and data.create_employee and t.get("employee"):
        existing = db.scalar(select(DigitalEmployee).where(DigitalEmployee.org_id == p.org_id,
                                                           DigitalEmployee.name == t["employee"],
                                                           DigitalEmployee.deleted_at.is_(None)))
        if existing:
            emp_id = existing.id
        elif p.can("employees.write"):
            from app.seed import EMPLOYEE_PRESETS
            preset = EMPLOYEE_PRESETS.get(t["employee"], {})
            enforce_limit(db, p.org_id, "digital_employees")
            dept = db.scalar(select(Department).where(Department.org_id == p.org_id,
                                                      Department.name == preset.get("department")))
            e = DigitalEmployee(org_id=p.org_id, name=t["employee"], role_title=preset.get("role_title", ""),
                                avatar=preset.get("avatar", "bot-blue"), department_id=dept.id if dept else None,
                                responsibilities=preset.get("responsibilities", []), skills=preset.get("skills", []),
                                status="active", supervisor_id=p.user_id,
                                schedule={"days": ["mon", "tue", "wed", "thu", "fri", "sat"], "start": "00:00",
                                          "end": "23:59"}, hourly_minutes_saved=preset.get("minutes", 6))
            db.add(e)
            db.flush()
            emp_id = e.id
    inputs = list(t.get("input_params", []))
    if t["key"] == "daily_mis" and p.user:
        inputs = [{"name": "recipients", "type": "string", "default": p.user.email}]
    w = create_workflow_obj(db, p, WorkflowIn(
        name=data.name or t["name"], description=t["description"], category=t["category"],
        digital_employee_id=emp_id, trigger_type=t["trigger_type"], trigger_config=t["trigger_config"],
        input_params=inputs, requires_approval=t.get("requires_approval", False),
        graph=template_graph(t["key"])), template_key=t["key"])
    audit_p(db, p, "workflow.created_from_template", "workflow", w.id, {"template": t["key"]}, request)
    db.commit()
    return wf_out(w, db, full=True)


@router.get("/workflows/{wf_id}")
def get_workflow(wf_id: str, p: Principal = Depends(require("workflows.read")), db: Session = Depends(get_db)):
    return wf_out(get_owned(db, Workflow, wf_id, p.org_id), db, full=True)


@router.patch("/workflows/{wf_id}")
def update_workflow(wf_id: str, data: WorkflowUpdate, request: Request,
                    p: Principal = Depends(require("workflows.write")), db: Session = Depends(get_db)):
    w = get_owned(db, Workflow, wf_id, p.org_id)
    upd = data.model_dump(exclude_unset=True, exclude={"graph"})
    if upd.get("digital_employee_id"):
        get_owned(db, DigitalEmployee, upd["digital_employee_id"], p.org_id)
    for k, v in upd.items():
        setattr(w, k, v)
    _apply_trigger(w)
    if data.graph:
        save_version(db, w, data.graph, p.user_id)
    audit_p(db, p, "workflow.updated", "workflow", w.id, {"fields": list(upd)}, request)
    db.commit()
    return wf_out(w, db, full=True)


@router.put("/workflows/{wf_id}/graph")
def save_graph(wf_id: str, data: GraphIn, request: Request, p: Principal = Depends(require("workflows.write")),
               db: Session = Depends(get_db)):
    w = get_owned(db, Workflow, wf_id, p.org_id)
    v = save_version(db, w, data.graph, p.user_id, data.note)
    w.updated_at = datetime.now(timezone.utc)
    audit_p(db, p, "workflow.version_saved", "workflow", w.id, {"version": v.version}, request)
    db.commit()
    return {"version": v.version, "version_id": v.id, "graph": v.graph}


@router.post("/workflows/validate")
def validate(data: GraphIn, p: Principal = Depends(get_principal)):
    return {"errors": validate_graph(data.graph)}


@router.get("/workflows/{wf_id}/versions")
def versions(wf_id: str, p: Principal = Depends(require("workflows.read")), db: Session = Depends(get_db)):
    get_owned(db, Workflow, wf_id, p.org_id)
    rows = db.scalars(select(WorkflowVersion).where(WorkflowVersion.workflow_id == wf_id)
                      .order_by(WorkflowVersion.version.desc())).all()
    return [{"id": v.id, "version": v.version, "note": v.note, "created_at": v.created_at,
             "nodes": len(v.graph.get("nodes", []))} for v in rows]


@router.post("/workflows/{wf_id}/versions/{version_id}/restore")
def restore_version(wf_id: str, version_id: str, request: Request, p: Principal = Depends(require("workflows.write")),
                    db: Session = Depends(get_db)):
    w = get_owned(db, Workflow, wf_id, p.org_id)
    v = db.get(WorkflowVersion, version_id)
    if not v or v.workflow_id != w.id:
        raise HTTPException(404, "Version not found")
    nv = save_version(db, w, v.graph, p.user_id, f"Restored v{v.version}")
    audit_p(db, p, "workflow.version_restored", "workflow", w.id, {"from": v.version}, request)
    db.commit()
    return {"version": nv.version}


@router.post("/workflows/{wf_id}/status/{status}")
def set_status(wf_id: str, status: str, request: Request, p: Principal = Depends(require("workflows.write")),
               db: Session = Depends(get_db)):
    if status not in ("active", "paused", "draft", "archived"):
        raise HTTPException(422, "Invalid status")
    w = get_owned(db, Workflow, wf_id, p.org_id)
    w.status = status
    _apply_trigger(w)
    audit_p(db, p, f"workflow.{status}", "workflow", w.id, None, request)
    db.commit()
    return wf_out(w, db)


@router.delete("/workflows/{wf_id}")
def delete_workflow(wf_id: str, request: Request, p: Principal = Depends(require("workflows.write")),
                    db: Session = Depends(get_db)):
    w = get_owned(db, Workflow, wf_id, p.org_id)
    w.deleted_at = datetime.now(timezone.utc)
    w.status = "archived"
    w.next_run_at = None
    audit_p(db, p, "workflow.deleted", "workflow", w.id, None, request)
    db.commit()
    return {"ok": True}


@router.post("/workflows/{wf_id}/run", status_code=202)
def run_workflow(wf_id: str, data: RunIn, request: Request, p: Principal = Depends(require("workflows.execute")),
                 db: Session = Depends(get_db)):
    """Manual run (user) or API trigger (X-API-Key with workflows.execute scope)."""
    w = get_owned(db, Workflow, wf_id, p.org_id)
    payload = dict(data.payload or {}, inputs=data.inputs)
    ttype = "api" if p.actor_type == "api" else "manual"
    if ttype == "api" and w.status != "active":
        raise HTTPException(409, "Workflow is not active")
    ex = start_execution(db, w, ttype, payload, p.user_id, p.name, enforce_status=False)
    db.refresh(ex)
    return exec_out(ex)


# ================================================================= executions
def exec_out(x: WorkflowExecution) -> dict:
    return {"id": x.id, "workflow_id": x.workflow_id, "workflow": x.workflow.name if x.workflow else None,
            "digital_employee_id": x.digital_employee_id, "status": x.status, "trigger_type": x.trigger_type,
            "error": x.error, "started_at": x.started_at, "finished_at": x.finished_at, "duration_ms": x.duration_ms,
            "created_at": x.created_at, "outputs": x.outputs}


@router.get("/executions")
def list_executions(status: Optional[str] = None, workflow_id: Optional[str] = None,
                    limit: int = Query(50, le=200), offset: int = 0,
                    p: Principal = Depends(require("executions.read")), db: Session = Depends(get_db)):
    q = select(WorkflowExecution).where(WorkflowExecution.org_id == p.org_id)
    if status:
        q = q.where(WorkflowExecution.status == status)
    if workflow_id:
        q = q.where(WorkflowExecution.workflow_id == workflow_id)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(WorkflowExecution.created_at.desc()).limit(limit).offset(offset)).all()
    return {"total": total, "items": [exec_out(x) for x in rows]}


@router.get("/executions/{ex_id}")
def get_execution(ex_id: str, p: Principal = Depends(require("executions.read")), db: Session = Depends(get_db)):
    x = get_owned(db, WorkflowExecution, ex_id, p.org_id)
    v = db.get(WorkflowVersion, x.version_id)
    logs = db.scalars(select(ExecutionLog).where(ExecutionLog.execution_id == x.id)
                      .order_by(ExecutionLog.created_at, ExecutionLog.id)).all()
    approvals = db.scalars(select(Approval).where(Approval.execution_id == x.id)).all()
    out = exec_out(x)
    st = x.state or {}
    out.update(graph=v.graph, version=v.version, node_status=st.get("node_status", {}),
               edge_status=st.get("edge_status", {}), node_outputs=st.get("outputs", {}),
               trigger_payload=x.trigger_payload,
               approvals=[{"id": a.id, "title": a.title, "status": a.status, "node_key": a.node_key} for a in approvals],
               logs=[{"id": l.id, "node_key": l.node_key, "node_type": l.node_type, "level": l.level,
                      "status": l.status, "message": l.message, "attempt": l.attempt, "data": l.data,
                      "duration_ms": l.duration_ms, "created_at": l.created_at} for l in logs])
    return out


@router.post("/executions/{ex_id}/cancel")
def cancel_execution(ex_id: str, request: Request, p: Principal = Depends(require("workflows.execute")),
                     db: Session = Depends(get_db)):
    x = get_owned(db, WorkflowExecution, ex_id, p.org_id)
    if x.status in ("succeeded", "failed", "cancelled"):
        raise HTTPException(409, "Execution already finished")
    x.status = "cancelled"
    x.finished_at = datetime.now(timezone.utc)
    for a in db.scalars(select(Approval).where(Approval.execution_id == x.id, Approval.status == "pending")):
        a.status = "cancelled"
    db.add(ExecutionLog(org_id=x.org_id, execution_id=x.id, level="warn", status="cancelled",
                        message=f"Cancelled by {p.name}"))
    audit_p(db, p, "workflow.execution_cancelled", "workflow_execution", x.id, None, request)
    db.commit()
    return exec_out(x)


@router.post("/executions/{ex_id}/retry", status_code=202)
def retry_execution(ex_id: str, request: Request, p: Principal = Depends(require("workflows.execute")),
                    db: Session = Depends(get_db)):
    x = get_owned(db, WorkflowExecution, ex_id, p.org_id)
    w = get_owned(db, Workflow, x.workflow_id, p.org_id)
    ex = start_execution(db, w, x.trigger_type if x.trigger_type != "api" else "manual",
                         dict(x.trigger_payload or {}, retry_of=x.id), p.user_id, p.name, enforce_status=False)
    db.refresh(ex)
    return exec_out(ex)


# ================================================================= public webhook trigger
@router.post("/hooks/{token}", status_code=202)
async def webhook(token: str, request: Request, db: Session = Depends(get_db)):
    w = db.scalar(select(Workflow).where(Workflow.webhook_token == token, Workflow.deleted_at.is_(None)))
    if not w or w.trigger_type != "webhook":
        raise HTTPException(404, "Unknown webhook")
    try:
        body = await request.json()
    except Exception:
        body = {"raw": (await request.body()).decode(errors="replace")[:20000]}
    if not isinstance(body, dict):
        body = {"data": body}
    ex = start_execution(db, w, "webhook", {"webhook": body, "inputs": body.get("inputs", {})},
                         actor_name="webhook")
    return {"execution_id": ex.id, "status": "accepted"}
