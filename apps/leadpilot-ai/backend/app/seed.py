"""Seed a demo workspace: python -m app.seed  (idempotent: skips if the demo owner exists)."""
import random
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select

from .db import close_session, new_session, set_tenant_context
from .models import Activity, Contact, Lead, Membership, Opportunity, User
from .security import hash_password
from .services.crm import now, score_lead
from .services.workspaces import create_workspace

DEMO_PASSWORD = "demo1234"
PEOPLE = [
    ("Priya Sharma", "Bloom Interiors", "Interior design", "Website redesign with booking flow", "Website", 85000),
    ("Arjun Mehta", "Mehta Dental Care", "Healthcare", "Google Ads and local SEO for 3 clinics", "Referral", 120000),
    ("Neha Kapoor", "Kapoor Consulting", "Consulting", "LinkedIn lead generation campaign", "LinkedIn", 45000),
    ("Rahul Verma", "UrbanFit Gym", "Fitness", "Instagram content + paid social", "Instagram", 30000),
    ("Ananya Iyer", "Iyer & Co CA", "Accounting", "New brand identity and website", "Website", 150000),
    ("Vikram Rao", "Rao Logistics", "Logistics", "CRM integration and landing pages", "Event", 200000),
    ("Sneha Patil", "Green Leaf Cafe", "Food & beverage", "Social media management, 6 months", "Walk-in", 60000),
    ("Karan Singh", "Singh Realty", "Real estate", "Lead gen ads for new project launch", "Referral", 250000),
    ("Meera Nair", "Nair Architects", "Architecture", "Portfolio website and SEO", "Website", 70000),
    ("Rohan Das", "Das Electronics", "Retail", "E-commerce store setup", "Inbound", 180000),
    ("Fatima Khan", "Khan Boutique", "Fashion", "Influencer campaign for festive season", "Instagram", 40000),
    ("Aditya Joshi", "Joshi Tutorials", "Education", "Admissions campaign, Google + Meta", "Website", 55000),
]
STAGES = ["new", "contacted", "qualified", "proposal", "negotiation", "won", "lost", "contacted", "qualified", "proposal", "new", "won"]


def run():
    db = new_session()
    try:
        if db.scalar(select(User).where(User.email == "owner@demo.leadpilot.app")):
            print("Demo data already present.")
            return
        owner = User(full_name="Sudha Owner", email="owner@demo.leadpilot.app", password_hash=hash_password(DEMO_PASSWORD))
        mgr = User(full_name="Manoj Manager", email="manager@demo.leadpilot.app", password_hash=hash_password(DEMO_PASSWORD))
        rep = User(full_name="Riya Rep", email="rep@demo.leadpilot.app", password_hash=hash_password(DEMO_PASSWORD))
        db.add_all([owner, mgr, rep])
        db.flush()
        t = create_workspace(db, "Demo Digital Agency", owner)
        db.add_all([Membership(tenant_id=t.id, user_id=mgr.id, role="manager"), Membership(tenant_id=t.id, user_id=rep.id, role="rep")])
        db.commit()
        set_tenant_context(db, t.id)
        rnd = random.Random(7)
        n = now()
        for i, (name, biz, ind, req, src, val) in enumerate(PEOPLE):
            c = Contact(tenant_id=t.id, name=name, company=biz, email=f"{name.split()[0].lower()}@{biz.split()[0].lower()}.example", phone=f"+91 98{rnd.randint(10000000, 99999999)}")
            db.add(c)
            db.flush()
            stage = STAGES[i]
            assignee = [owner, mgr, rep][i % 3]
            created = n - timedelta(days=rnd.randint(1, 40))
            lead = Lead(
                tenant_id=t.id, contact_id=c.id, title=req, source=src, industry=ind, requirement=f"{req}. Wants to start within {rnd.choice([2, 4, 6])} weeks.",
                budget_range=f"₹{val // 1000 - 10}k–{val // 1000 + 10}k", status=stage, priority=rnd.choice(["low", "medium", "high"]),
                assigned_to=assignee.id, created_by=owner.id, estimated_value=Decimal(val), created_at=created,
                next_follow_up_at=None if stage in ("won", "lost") else n + timedelta(days=rnd.randint(-6, 7), hours=rnd.randint(0, 8)),
                last_contacted_at=None if stage == "new" else n - timedelta(days=rnd.randint(1, 20)),
                lost_reason="Chose a cheaper vendor" if stage == "lost" else None,
            )
            lead.score = score_lead(lead, c)
            db.add(lead)
            db.flush()
            if stage != "new":
                db.add(Opportunity(tenant_id=t.id, lead_id=lead.id, name=f"{biz} — {req[:40]}", stage=stage, amount=Decimal(val),
                                   expected_close_date=(n + timedelta(days=rnd.randint(5, 45))).date(), owner_id=assignee.id,
                                   win_loss_reason="Chose a cheaper vendor" if stage == "lost" else None,
                                   stage_changed_at=n - timedelta(days=rnd.randint(0, 25)), created_at=created))
                db.add(Activity(tenant_id=t.id, lead_id=lead.id, activity_type=rnd.choice(["call", "email", "whatsapp"]),
                                description=f"Intro conversation with {name.split()[0]}", completed_at=lead.last_contacted_at,
                                assigned_to=assignee.id, created_by=assignee.id, created_at=lead.last_contacted_at))
            if stage not in ("won", "lost"):
                db.add(Activity(tenant_id=t.id, lead_id=lead.id, activity_type=rnd.choice(["call", "meeting", "task"]),
                                description=rnd.choice(["Share case studies", "Send proposal", "Confirm budget", "Book discovery call"]),
                                due_at=lead.next_follow_up_at, assigned_to=assignee.id, created_by=owner.id))
        db.commit()
        print(f"Seeded workspace '{t.name}'. Log in as owner@ / manager@ / rep@demo.leadpilot.app, password {DEMO_PASSWORD}")
    finally:
        close_session(db)


if __name__ == "__main__":
    run()
