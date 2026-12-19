"""Seed reference data (plans, permissions, system roles). `python -m app.seed --demo` also creates a demo organisation.

Demo data contains only configuration (org, users, digital employees, workflows). Executions, documents and metrics
appear only after workflows actually run (e.g. `python -m app.demo_run`)."""
import sys

from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.permissions import PERMISSIONS, ROLES
from app.core.security import hash_password
from app.models import SubscriptionPlan, Permission, Role, Organisation, User, Department, DigitalEmployee

PLANS = [
    ("free", "Free", 0, 2, 1, 100, 50, ["Core automation", "Email import", "OCR"]),
    ("starter", "Starter", 2999, 10, 5, 2000, 1000, ["Everything in Free", "IMAP mailbox", "Approvals", "API keys"]),
    ("growth", "Growth", 9999, 50, 25, 20000, 10000, ["Everything in Starter", "Browser automation", "AI Copilot",
                                                       "Priority support"]),
    ("enterprise", "Enterprise", 49999, 1000, 500, 1000000, 500000, ["Unlimited scale", "SSO (roadmap)",
                                                                     "Dedicated support"]),
]

EMPLOYEE_PRESETS = {
    "Email Processing Assistant": {"department": "Operations", "role_title": "Inbox triage", "avatar": "bot-cyan",
                                   "skills": ["email.read", "email.classify", "email.draft_reply"],
                                   "responsibilities": ["Classify incoming email", "Route to departments",
                                                        "Prepare draft replies"], "minutes": 3},
    "Invoice Processing Bot": {"department": "Accounts", "role_title": "Accounts payable clerk", "avatar": "bot-blue",
                               "skills": ["document.ocr", "document.extract_data", "data.validate", "db.update"],
                               "responsibilities": ["Read invoice emails", "Extract invoice data",
                                                    "Validate GSTIN and totals", "Post approved invoices"],
                               "minutes": 12},
    "Accounts Reconciliation Bot": {"department": "Accounts", "role_title": "Reconciliation", "avatar": "bot-indigo",
                                    "skills": ["document.ocr", "excel.read", "logic.compare"],
                                    "responsibilities": ["Match bank statements with ledger"], "minutes": 20},
    "HR Recruitment Assistant": {"department": "HR", "role_title": "Recruitment coordinator", "avatar": "bot-violet",
                                 "skills": ["email.read", "document.ocr", "task.create"],
                                 "responsibilities": ["Parse resumes", "Create screening tasks"], "minutes": 10},
    "Sales Lead Processing Bot": {"department": "Sales", "role_title": "Lead qualification", "avatar": "bot-emerald",
                                  "skills": ["email.read", "document.extract_data", "crm.create_lead", "crm.assign"],
                                  "responsibilities": ["Capture enquiries", "Create CRM leads",
                                                       "Assign sales executives"], "minutes": 8},
    "Purchase Order Processing Bot": {"department": "Purchase", "role_title": "PO desk", "avatar": "bot-amber",
                                      "skills": ["document.ocr", "logic.compare"],
                                      "responsibilities": ["Read POs", "Match with invoices"], "minutes": 10},
    "Customer Support Assistant": {"department": "Customer Support", "role_title": "Support triage", "avatar": "bot-rose",
                                   "skills": ["email.classify", "task.create"],
                                   "responsibilities": ["Log tickets", "Draft acknowledgements"], "minutes": 4},
    "Data Entry Automation Bot": {"department": "Operations", "role_title": "Data entry", "avatar": "bot-slate",
                                  "skills": ["csv.read", "excel.write", "browser.fill"],
                                  "responsibilities": ["Move data between files and systems"], "minutes": 15},
    "Document Verification Bot": {"department": "Operations", "role_title": "KYC & document checks", "avatar": "bot-teal",
                                  "skills": ["document.ocr", "data.validate"],
                                  "responsibilities": ["Verify documents", "Flag mismatches"], "minutes": 10},
    "MIS Reporting Assistant": {"department": "Accounts", "role_title": "MIS analyst", "avatar": "bot-sky",
                                "skills": ["db.query", "data.aggregate", "excel.write", "email.draft_reply"],
                                "responsibilities": ["Prepare daily MIS", "Distribute after approval"], "minutes": 45},
}


def seed_reference(db):
    for key, name, price, users, emps, execs, docs, feats in PLANS:
        p = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.key == key))
        if not p:
            p = SubscriptionPlan(key=key)
            db.add(p)
        p.name, p.price_monthly_inr, p.max_users, p.max_digital_employees = name, price, users, emps
        p.max_executions_month, p.max_documents_month, p.features = execs, docs, feats
    perms = {}
    for key, desc in PERMISSIONS.items():
        pm = db.scalar(select(Permission).where(Permission.key == key))
        if not pm:
            pm = Permission(key=key, description=desc)
            db.add(pm)
        perms[key] = pm
    db.flush()
    for key, spec in ROLES.items():
        r = db.scalar(select(Role).where(Role.key == key, Role.org_id.is_(None)))
        if not r:
            r = Role(key=key, name=spec["name"], is_system=True)
            db.add(r)
        r.name = spec["name"]
        r.permissions = [perms[k] for k in spec["permissions"]]
    db.commit()


def seed_demo(db):
    from app.api.auth import create_organisation, RegisterIn
    from app.api.workforce import from_template, FromTemplateIn
    from app.core.deps import Principal
    if db.scalar(select(User).where(User.email == "admin@novarq.demo")):
        print("Demo organisation already exists")
        return
    org, admin = create_organisation(db, RegisterIn(org_name="Sharma Traders Pvt Ltd", org_type="small",
                                                    industry="Distribution & Wholesale", full_name="Priya Sharma",
                                                    email="admin@novarq.demo", password="Novarq@2026"))
    org.gstin = "27AAPFU0939F1ZV"
    org.onboarded = True
    org.address = "Plot 14, MIDC Bhosari, Pune 411026"
    org.plan_id = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.key == "growth")).id
    admin.role_id = db.scalar(select(Role).where(Role.key == "super_admin")).id
    depts = {d.name: d for d in db.scalars(select(Department).where(Department.org_id == org.id))}
    people = [("Rahul Mehta", "rahul@novarq.demo", "department_manager", "Accounts", "Finance Manager"),
              ("Anita Desai", "anita@novarq.demo", "approver", "Accounts", "Accounts Approver"),
              ("Vikram Rao", "vikram@novarq.demo", "operations_executive", "Sales", "Sales Executive"),
              ("Sneha Kulkarni", "sneha@novarq.demo", "operations_executive", "Sales", "Sales Executive"),
              ("Arjun Nair", "arjun@novarq.demo", "automation_developer", "Operations", "Automation Developer"),
              ("Meera Iyer", "meera@novarq.demo", "auditor", None, "Internal Auditor"),
              ("Karan Singh", "karan@novarq.demo", "viewer", None, "Director")]
    for name, email, role, dept, title in people:
        db.add(User(org_id=org.id, email=email, full_name=name, password_hash=hash_password("Novarq@2026"),
                    role_id=db.scalar(select(Role).where(Role.key == role)).id,
                    department_id=depts[dept].id if dept else None, job_title=title))
    db.commit()
    db.refresh(admin)
    p = Principal(user=admin, org_id=org.id, permissions={x.key for x in admin.role.permissions})
    req = type("R", (), {"client": None})()
    for key in ("invoice_automation", "lead_automation", "daily_mis"):
        from_template(FromTemplateIn(template_key=key), req, p, db)
    from app.models import Workflow
    for wf in db.scalars(select(Workflow).where(Workflow.org_id == org.id)):
        wf.status = "active"
        from app.engine.triggers import compute_next_run
        wf.next_run_at = compute_next_run(wf)
    for ename in ("Email Processing Assistant", "Customer Support Assistant"):
        pr = EMPLOYEE_PRESETS[ename]
        db.add(DigitalEmployee(org_id=org.id, name=ename, role_title=pr["role_title"], avatar=pr["avatar"],
                               department_id=depts[pr["department"]].id, skills=pr["skills"],
                               responsibilities=pr["responsibilities"], status="draft", supervisor_id=admin.id,
                               hourly_minutes_saved=pr["minutes"]))
    db.commit()
    print("Demo organisation created. Login: admin@novarq.demo / Novarq@2026 (other users share the password)")


if __name__ == "__main__":
    db = SessionLocal()
    seed_reference(db)
    print("Reference data seeded")
    if "--demo" in sys.argv:
        seed_demo(db)
    db.close()
