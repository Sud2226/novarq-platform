from sqlalchemy import func, select

from .conftest import add_member


def test_lead_crud_scoring_and_duplicates(client, owner):
    r = owner.post("/leads", {"title": "Website redesign enquiry", "contact_name": "Example Customer", "email": "customer@example.com",
                              "phone": "+919000000000", "source": "Website", "priority": "medium", "estimated_value": 25000})
    assert r.status_code == 201, r.text
    lead = r.json()
    assert lead["status"] == "new" and lead["score"] > 0 and lead["contact"]["email"] == "customer@example.com"
    dup = owner.post("/leads", {"title": "Same person again", "phone": "9000000000"}).json()
    assert lead["id"] in [str(x) for x in dup["duplicate_of"]]
    upd = owner.patch(f"/leads/{lead['id']}", {"priority": "high", "status": "qualified"}).json()
    assert upd["priority"] == "high" and upd["score"] > lead["score"]
    assert owner.get("/leads?q=redesign").json()["total"] == 1
    assert owner.get("/leads?status=qualified").json()["total"] == 1
    hist = owner.get(f"/leads/{lead['id']}/history").json()
    assert {h["action"] for h in hist} >= {"lead.created", "lead.updated"}
    assert owner.delete(f"/leads/{lead['id']}").status_code == 204
    assert owner.get(f"/leads/{lead['id']}").status_code == 404


def test_rep_sees_only_assigned(client, owner):
    rep = add_member(client, owner, "rep")
    owner.post("/leads", {"title": "Owner's lead"})
    owner.post("/leads", {"title": "Rep's lead", "assigned_to": rep.user_id})
    mine = rep.get("/leads").json()
    assert [l["title"] for l in mine["items"]] == ["Rep's lead"]
    other = owner.get("/leads?q=Owner").json()["items"][0]
    assert rep.get(f"/leads/{other['id']}").status_code == 404
    # reps cannot assign to others
    assert rep.post("/leads", {"title": "x", "assigned_to": owner.user_id}).status_code == 403


def test_pipeline_stage_change(client, owner):
    lead = owner.post("/leads", {"title": "Deal lead"}).json()
    opp = owner.post("/opportunities", {"name": "Deal", "lead_id": lead["id"], "amount": 50000}).json()
    assert owner.patch(f"/opportunities/{opp['id']}/stage", {"stage": "lost"}).status_code == 422
    r = owner.patch(f"/opportunities/{opp['id']}/stage", {"stage": "proposal"})
    assert r.json()["stage"] == "proposal"
    assert owner.get(f"/leads/{lead['id']}").json()["status"] == "proposal"
    owner.patch(f"/opportunities/{opp['id']}/stage", {"stage": "lost", "win_loss_reason": "Budget"})
    assert owner.get(f"/leads/{lead['id']}").json()["lost_reason"] == "Budget"


def test_activities_and_followups(client, owner):
    lead = owner.post("/leads", {"title": "Activity lead"}).json()
    a = owner.post("/activities", {"lead_id": lead["id"], "activity_type": "call", "description": "Call back", "due_at": "2020-01-01T10:00:00Z"}).json()
    assert [x["id"] for x in owner.get("/activities?view=overdue").json()] == [a["id"]]
    done = owner.post(f"/activities/{a['id']}/complete").json()
    assert done["completed_at"]
    l2 = owner.get(f"/leads/{lead['id']}").json()
    assert l2["status"] == "contacted" and l2["last_contacted_at"]
    assert owner.get("/activities?view=overdue").json() == []
    assert len(owner.get(f"/leads/{lead['id']}/activities").json()) == 1


def test_dashboard_matches_db(client, owner):
    from app.db import close_session, new_session, set_tenant_context
    from app.models import Lead, Opportunity

    for i, stage in enumerate(["new", "qualified", "won", "lost"]):
        l = owner.post("/leads", {"title": f"L{i}", "estimated_value": 1000}).json()
        o = owner.post("/opportunities", {"name": f"O{i}", "lead_id": l["id"], "amount": 1000 * (i + 1)}).json()
        owner.patch(f"/opportunities/{o['id']}/stage", {"stage": stage, "win_loss_reason": "x"})
    s = owner.get("/dashboard/summary").json()
    db = new_session()
    set_tenant_context(db, owner.ws)
    assert s["total_leads"] == db.scalar(select(func.count()).select_from(Lead).where(Lead.deleted_at.is_(None)))
    assert s["qualified_leads"] == 1
    assert s["open_opportunities"] == 2 and s["won_opportunities"] == 1 and s["lost_opportunities"] == 1
    assert s["pipeline_value"] == float(db.scalar(select(func.sum(Opportunity.amount)).where(Opportunity.stage.in_(("new", "qualified")))))
    assert s["conversion_rate"] == 50.0
    close_session(db)
    stages = {x["stage"]: x for x in owner.get("/dashboard/pipeline").json()["stages"]}
    assert stages["won"]["value"] == 3000


def test_csv_import_skips_duplicates(client, owner):
    owner.post("/leads", {"title": "Existing", "email": "dupe@example.com"})
    csv_data = "title,contact_name,email,phone,estimated_value,priority\nNew site,Asha,asha@example.com,,10000,high\nAgain,Dupe,dupe@example.com,,,\n,,,,,\nBad,Val,v@example.com,,abc,low\n"
    r = client.post("/api/v1/leads/import", headers=owner.h(), files={"file": ("leads.csv", csv_data, "text/csv")})
    body = r.json()
    assert body["created"] == 1 and body["skipped_duplicates"] == 1 and len(body["errors"]) == 2


def test_contacts(client, owner):
    c = owner.post("/contacts", {"name": "Ravi", "company": "Ravi Co", "email": "RAVI@Example.com"}).json()
    assert c["email"] == "ravi@example.com"
    assert owner.get("/contacts?q=ravi").json()[0]["id"] == c["id"]
    assert owner.patch(f"/contacts/{c['id']}", {"phone": "123"}).json()["phone"] == "123"


def test_onboarding_checklist_and_badges(client, owner):
    o = owner.get("/dashboard/onboarding").json()
    assert o["completed"] == 0 and o["total"] == 6 and o["overdue_activities"] == 0
    lead = owner.post("/leads", {"title": "First"}).json()
    owner.post("/activities", {"lead_id": lead["id"], "activity_type": "task", "description": "x", "due_at": "2020-01-01T00:00:00Z"})
    owner.post("/ai/copilot/chat", {"message": "draft a follow-up email", "lead_id": lead["id"]})
    o = owner.get("/dashboard/onboarding").json()
    done = {s["key"] for s in o["steps"] if s["done"]}
    assert done == {"lead", "activity", "ai"}
    assert o["overdue_activities"] == 1 and o["pending_approvals"] == 1


def test_sample_data_only_for_empty_workspace(client, owner):
    assert owner.post("/dashboard/sample-data").json()["created"] == 5
    assert owner.get("/leads").json()["total"] == 5
    assert len(owner.get("/opportunities").json()) == 4
    assert owner.post("/dashboard/sample-data").status_code == 409
