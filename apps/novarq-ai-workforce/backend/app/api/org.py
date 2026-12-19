import secrets
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.api.auth import org_out, user_out, _password_ok
from app.core.db import get_db
from app.core.deps import Principal, get_principal, require, get_owned
from app.core.permissions import ROLES
from app.core.security import hash_password
from app.models import Organisation, Department, User, Role, ApprovalPolicy, SubscriptionPlan, Notification
from app.services.audit import audit_p
from app.services.gstin import validate_gstin
from app.services.usage import enforce_limit, get_usage, plan_for
from sqlalchemy import or_

router = APIRouter(tags=["organisation"])


class OrgUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=200)
    org_type: Optional[str] = Field(None, pattern="^(micro|small|medium|enterprise)$")
    industry: Optional[str] = None
    gstin: Optional[str] = None
    address: Optional[str] = None
    country: Optional[str] = None
    timezone: Optional[str] = None
    onboarded: Optional[bool] = None
    settings: Optional[dict] = None


@router.get("/org")
def get_org(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    return org_out(db.get(Organisation, p.org_id))


@router.patch("/org")
def update_org(data: OrgUpdate, request: Request, p: Principal = Depends(require("org.manage")),
               db: Session = Depends(get_db)):
    org = db.get(Organisation, p.org_id)
    upd = data.model_dump(exclude_unset=True)
    if upd.get("gstin"):
        ok, msg = validate_gstin(upd["gstin"])
        if not ok:
            raise HTTPException(422, msg)
        upd["gstin"] = upd["gstin"].upper()
    if "settings" in upd:
        allowed = {"retention_days", "allowed_domains", "hourly_cost_inr", "working_hours", "notify_on_failure"}
        s = dict(org.settings or {})
        s.update({k: v for k, v in upd.pop("settings").items() if k in allowed})
        if "allowed_domains" in s:
            s["allowed_domains"] = [d.strip().lower() for d in s["allowed_domains"] if d and d.strip()]
        org.settings = s
    for k, v in upd.items():
        setattr(org, k, v)
    audit_p(db, p, "org.updated", "organisation", org.id, {"fields": list(data.model_dump(exclude_unset=True))},
            request)
    db.commit()
    return org_out(org)


# ---------------------------------------------------------------- departments
class DeptIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: Optional[str] = None


def dept_out(d: Department, db) -> dict:
    n = db.scalar(select(func.count()).select_from(User).where(User.department_id == d.id, User.deleted_at.is_(None)))
    return {"id": d.id, "name": d.name, "description": d.description, "user_count": n}


@router.get("/departments")
def list_departments(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    rows = db.scalars(select(Department).where(Department.org_id == p.org_id, Department.deleted_at.is_(None))
                      .order_by(Department.name)).all()
    return [dept_out(d, db) for d in rows]


@router.post("/departments", status_code=201)
def create_department(data: DeptIn, request: Request, p: Principal = Depends(require("org.manage")),
                      db: Session = Depends(get_db)):
    d = Department(org_id=p.org_id, name=data.name, description=data.description)
    db.add(d)
    db.flush()
    audit_p(db, p, "department.created", "department", d.id, {"name": d.name}, request)
    db.commit()
    return dept_out(d, db)


@router.patch("/departments/{dept_id}")
def update_department(dept_id: str, data: DeptIn, request: Request, p: Principal = Depends(require("org.manage")),
                      db: Session = Depends(get_db)):
    d = get_owned(db, Department, dept_id, p.org_id)
    d.name, d.description = data.name, data.description
    audit_p(db, p, "department.updated", "department", d.id, None, request)
    db.commit()
    return dept_out(d, db)


@router.delete("/departments/{dept_id}")
def delete_department(dept_id: str, request: Request, p: Principal = Depends(require("org.manage")),
                      db: Session = Depends(get_db)):
    d = get_owned(db, Department, dept_id, p.org_id)
    d.deleted_at = datetime.now(timezone.utc)
    audit_p(db, p, "department.deleted", "department", d.id, None, request)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- roles & users
@router.get("/roles")
def list_roles(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    rows = db.scalars(select(Role).where(Role.org_id.is_(None))).all()
    order = list(ROLES)
    out = [{"key": r.key, "name": r.name, "permissions": sorted(x.key for x in r.permissions)} for r in rows
           if r.key != "super_admin" or p.can("platform.admin")]
    return sorted(out, key=lambda r: order.index(r["key"]) if r["key"] in order else 99)


class UserIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    role: str
    department_id: Optional[str] = None
    job_title: Optional[str] = None
    password: Optional[str] = None


class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    role: Optional[str] = None
    department_id: Optional[str] = None
    job_title: Optional[str] = None
    is_active: Optional[bool] = None


def _role(db, key: str, p: Principal) -> Role:
    if key == "super_admin" and not p.can("platform.admin"):
        raise HTTPException(403, "Only platform super admins can grant Super Admin")
    r = db.scalar(select(Role).where(Role.key == key, Role.org_id.is_(None)))
    if not r:
        raise HTTPException(422, f"Unknown role {key}")
    return r


@router.get("/users")
def list_users(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    rows = db.scalars(select(User).where(User.org_id == p.org_id, User.deleted_at.is_(None))
                      .order_by(User.created_at)).all()
    return [user_out(u) for u in rows]


@router.post("/users", status_code=201)
def create_user(data: UserIn, request: Request, p: Principal = Depends(require("users.manage")),
                db: Session = Depends(get_db)):
    enforce_limit(db, p.org_id, "users")
    if db.scalar(select(User).where(User.email == data.email.lower())):
        raise HTTPException(409, "A user with this email already exists")
    if data.department_id:
        get_owned(db, Department, data.department_id, p.org_id)
    temp = data.password or ("Nvq" + secrets.token_urlsafe(9) + "7")
    _password_ok(temp)
    u = User(org_id=p.org_id, email=data.email.lower(), full_name=data.full_name, role_id=_role(db, data.role, p).id,
             department_id=data.department_id, job_title=data.job_title, password_hash=hash_password(temp))
    db.add(u)
    db.flush()
    audit_p(db, p, "user.created", "user", u.id, {"email": u.email, "role": data.role}, request)
    db.commit()
    db.refresh(u)
    out = user_out(u)
    if not data.password:
        out["temporary_password"] = temp  # shown once; share securely (email invites need SMTP)
    return out


@router.patch("/users/{user_id}")
def update_user(user_id: str, data: UserUpdate, request: Request, p: Principal = Depends(require("users.manage")),
                db: Session = Depends(get_db)):
    u = get_owned(db, User, user_id, p.org_id)
    upd = data.model_dump(exclude_unset=True)
    if "role" in upd:
        if u.id == p.user_id and upd["role"] != u.role.key:
            raise HTTPException(400, "You cannot change your own role")
        u.role_id = _role(db, upd.pop("role"), p).id
        u.token_version += 1
    if upd.get("department_id"):
        get_owned(db, Department, upd["department_id"], p.org_id)
    if upd.get("is_active") is False:
        if u.id == p.user_id:
            raise HTTPException(400, "You cannot deactivate yourself")
        u.token_version += 1
    for k, v in upd.items():
        setattr(u, k, v)
    audit_p(db, p, "user.updated", "user", u.id, data.model_dump(exclude_unset=True), request)
    db.commit()
    db.refresh(u)
    return user_out(u)


# ---------------------------------------------------------------- approval policies
class PolicyIn(BaseModel):
    requires_approval: bool
    approver_role: str = "approver"
    amount_threshold: Optional[float] = None


@router.get("/approval-policies")
def list_policies(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    rows = db.scalars(select(ApprovalPolicy).where(ApprovalPolicy.org_id == p.org_id).order_by(ApprovalPolicy.action))
    return [{"id": r.id, "action": r.action, "requires_approval": r.requires_approval, "approver_role": r.approver_role,
             "amount_threshold": r.amount_threshold, "description": r.description} for r in rows]


@router.put("/approval-policies/{policy_id}")
def update_policy(policy_id: str, data: PolicyIn, request: Request, p: Principal = Depends(require("org.manage")),
                  db: Session = Depends(get_db)):
    pol = get_owned(db, ApprovalPolicy, policy_id, p.org_id)
    _role(db, data.approver_role, p)
    pol.requires_approval, pol.approver_role, pol.amount_threshold = data.requires_approval, data.approver_role, data.amount_threshold
    audit_p(db, p, "approval_policy.updated", "approval_policy", pol.id, data.model_dump(), request)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- billing
@router.get("/billing")
def billing(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    plan = plan_for(db, p.org_id)
    plans = db.scalars(select(SubscriptionPlan).order_by(SubscriptionPlan.price_monthly_inr)).all()
    users = db.scalar(select(func.count()).select_from(User).where(User.org_id == p.org_id, User.deleted_at.is_(None)))
    from app.models import DigitalEmployee
    emps = db.scalar(select(func.count()).select_from(DigitalEmployee).where(DigitalEmployee.org_id == p.org_id,
                                                                             DigitalEmployee.deleted_at.is_(None)))
    return {
        "current_plan": plan.key if plan else None,
        "usage": {"executions": get_usage(db, p.org_id, "executions"), "documents": get_usage(db, p.org_id, "documents"),
                  "users": users, "digital_employees": emps},
        "plans": [{"key": x.key, "name": x.name, "price_monthly_inr": x.price_monthly_inr, "max_users": x.max_users,
                   "max_digital_employees": x.max_digital_employees, "max_executions_month": x.max_executions_month,
                   "max_documents_month": x.max_documents_month, "features": x.features} for x in plans],
        "payment_gateway": "not_configured",
    }


class PlanIn(BaseModel):
    plan: str


@router.post("/billing/plan")
def change_plan(data: PlanIn, request: Request, p: Principal = Depends(require("billing.manage")),
                db: Session = Depends(get_db)):
    plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.key == data.plan))
    if not plan:
        raise HTTPException(404, "Plan not found")
    org = db.get(Organisation, p.org_id)
    old = org.plan.key if org.plan else None
    org.plan_id = plan.id
    audit_p(db, p, "billing.plan_changed", "organisation", org.id, {"from": old, "to": plan.key}, request)
    db.commit()
    return {"ok": True, "plan": plan.key}


# ---------------------------------------------------------------- notifications
@router.get("/notifications")
def notifications(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    rows = db.scalars(select(Notification).where(Notification.org_id == p.org_id,
                                                 or_(Notification.user_id.is_(None), Notification.user_id == p.user_id))
                      .order_by(Notification.created_at.desc()).limit(30)).all()
    return [{"id": n.id, "title": n.title, "body": n.body, "link": n.link, "level": n.level, "read": bool(n.read_at),
             "created_at": n.created_at} for n in rows]


@router.post("/notifications/read-all")
def read_all(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    for n in db.scalars(select(Notification).where(Notification.org_id == p.org_id, Notification.read_at.is_(None),
                                                   or_(Notification.user_id.is_(None), Notification.user_id == p.user_id))):
        n.read_at = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- platform admin
@router.get("/admin/organisations")
def admin_orgs(p: Principal = Depends(require("platform.admin")), db: Session = Depends(get_db)):
    rows = db.scalars(select(Organisation).order_by(Organisation.created_at.desc())).all()
    return [org_out(o) for o in rows]
