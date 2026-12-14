def test_reminders_and_expiry(client, owner):
    from app.worker import expire_approvals, send_due_reminders

    lead = owner.post("/leads", {"title": "Remind me"}).json()
    owner.post("/activities", {"lead_id": lead["id"], "activity_type": "call", "description": "call", "due_at": "2020-01-01T00:00:00Z"})
    assert send_due_reminders() >= 1
    assert send_due_reminders() == 0  # idempotent
    assert expire_approvals() >= 0
