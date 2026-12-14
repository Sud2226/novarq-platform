"""Acceptance criterion: a second tenant cannot access the first tenant's records."""
import pytest
from sqlalchemy import select, text

from app.db import close_session, new_session, set_tenant_context
from app.models import AuditLog, Lead


def _seed(owner):
    lead = owner.post("/leads", {"title": "Secret A lead", "email": "a@example.com"}).json()
    opp = owner.post("/opportunities", {"name": "Secret opp", "lead_id": lead["id"], "amount": 10}).json()
    act = owner.post("/activities", {"lead_id": lead["id"], "activity_type": "task", "description": "secret"}).json()
    contact_id = lead["contact_id"]
    return lead, opp, act, contact_id


def test_api_cross_tenant_access_denied(client, owner, other_tenant):
    lead, opp, act, contact_id = _seed(owner)
    b = other_tenant
    # Using their own workspace: records are invisible
    assert b.get(f"/leads/{lead['id']}").status_code == 404
    assert b.patch(f"/leads/{lead['id']}", {"title": "pwned"}).status_code == 404
    assert b.delete(f"/leads/{lead['id']}").status_code == 404
    assert b.get(f"/leads/{lead['id']}/activities").status_code == 404
    assert b.patch(f"/opportunities/{opp['id']}/stage", {"stage": "won"}).status_code == 404
    assert b.post(f"/activities/{act['id']}/complete").status_code == 404
    assert b.get(f"/contacts/{contact_id}").status_code == 404
    assert b.get("/leads").json()["total"] == 0
    assert b.get("/dashboard/summary").json()["total_leads"] == 0
    # Linking to another tenant's lead is refused
    assert b.post("/opportunities", {"name": "x", "lead_id": lead["id"]}).status_code == 404
    assert b.post("/activities", {"lead_id": lead["id"], "activity_type": "task", "description": "x"}).status_code == 404
    # Spoofing the workspace header is refused (membership is verified server-side)
    assert b.get("/leads", ws=owner.ws).status_code == 403
    assert b.get(f"/workspaces/{owner.ws}/members").status_code == 403
    assert b.post(f"/workspaces/{owner.ws}/members", {"email": "evil@example.com", "role": "admin"}).status_code == 403
    # Assigning to a user from another tenant is refused
    assert b.post("/leads", {"title": "x", "assigned_to": owner.user_id}).status_code == 422
    assert owner.get(f"/leads/{lead['id']}").json()["title"] == "Secret A lead"


def test_ai_cross_tenant(client, owner, other_tenant):
    lead, *_ = _seed(owner)
    r = other_tenant.post("/ai/copilot/chat", {"message": "summarise this lead", "lead_id": lead["id"]})
    assert r.status_code == 404
    r = other_tenant.post("/ai/copilot/chat", {"message": f"summarise lead {lead['id']}"}).json()
    assert "Secret" not in r["reply"]
    assert r["tool_calls"][0]["status"] == "error"
    # Approvals from tenant A can't be decided by tenant B
    a = owner.post("/ai/copilot/chat", {"message": "draft a follow-up email", "lead_id": lead["id"]}).json()
    ap = a["proposed_actions"][0]["id"]
    assert other_tenant.post(f"/ai/approvals/{ap}/approve").status_code == 404


def test_rls_blocks_rows_without_matching_tenant(client, owner, other_tenant):
    _seed(owner)
    db = new_session()
    try:
        set_tenant_context(db, None)
        assert db.scalars(select(Lead)).all() == []  # no tenant set -> nothing visible
        set_tenant_context(db, other_tenant.ws)
        assert all(str(l.tenant_id) == other_tenant.ws for l in db.scalars(select(Lead)))
        assert db.scalars(select(Lead).where(Lead.title == "Secret A lead")).all() == []
        # inserting a row for another tenant is rejected by the WITH CHECK policy
        with pytest.raises(Exception):
            db.add(Lead(tenant_id=owner.ws, title="injected"))
            db.flush()
        db.rollback()
    finally:
        close_session(db)


def test_audit_log_is_append_only(client, owner):
    owner.post("/leads", {"title": "Audit me"})
    db = new_session()
    try:
        set_tenant_context(db, owner.ws)
        assert db.scalars(select(AuditLog)).first() is not None
        with pytest.raises(Exception, match="append-only"):
            db.execute(text("UPDATE audit_logs SET action = 'x'"))
        db.rollback()
        set_tenant_context(db, owner.ws)
        with pytest.raises(Exception, match="append-only"):
            db.execute(text("DELETE FROM audit_logs"))
        db.rollback()
    finally:
        close_session(db)
