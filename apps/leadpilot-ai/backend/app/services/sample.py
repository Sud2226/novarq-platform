"""Sample data for a new workspace, so first-time users can explore with realistic records."""
from datetime import timedelta
from decimal import Decimal

from .. import audit
from ..deps import Ctx
from ..models import Activity, Contact, Lead, Opportunity
from .crm import now, score_lead

SAMPLES = [
    # name, company, need, source, value, status, priority, follow-up offset (days), task
    ("Priya Sharma", "Bloom Cafe", "New website with online ordering", "Website", 85000, "qualified", "high", -1, "Send proposal"),
    ("Arjun Mehta", "Mehta Dental", "Google Ads for 2 clinics", "Referral", 120000, "proposal", "high", 1, "Call to review the proposal"),
    ("Neha Kapoor", "Kapoor Consulting", "LinkedIn lead generation", "LinkedIn", 45000, "contacted", "medium", 0, "Book a discovery call"),
    ("Rahul Verma", "UrbanFit Gym", "Instagram content, 3 months", "Instagram", 30000, "new", "medium", 2, "First call to qualify"),
    ("Meera Nair", "Nair Architects", "Portfolio website + SEO", "Website", 70000, "negotiation", "medium", 3, "Agree final scope"),
]


def load(ctx: Ctx) -> int:
    n = now()
    for name, company, need, source, value, status, prio, fu, task in SAMPLES:
        c = Contact(tenant_id=ctx.tenant_id, name=name, company=company, email=f"{name.split()[0].lower()}@example.com", phone="+91 98000 0000" + str(len(name) % 10))
        ctx.db.add(c)
        ctx.db.flush()
        lead = Lead(
            tenant_id=ctx.tenant_id, contact_id=c.id, title=need, source=source, requirement=f"{need}. (Sample data)",
            status=status, priority=prio, estimated_value=Decimal(value), assigned_to=ctx.user.id, created_by=ctx.user.id,
            next_follow_up_at=(n + timedelta(days=fu)).replace(hour=10, minute=0, second=0, microsecond=0),
            last_contacted_at=None if status == "new" else n - timedelta(days=3),
        )
        lead.score = score_lead(lead, c)
        ctx.db.add(lead)
        ctx.db.flush()
        if status != "new":
            ctx.db.add(Opportunity(tenant_id=ctx.tenant_id, lead_id=lead.id, name=f"{company}: {need}", stage=status, amount=Decimal(value),
                                   owner_id=ctx.user.id, expected_close_date=(n + timedelta(days=21)).date()))
            ctx.db.add(Activity(tenant_id=ctx.tenant_id, lead_id=lead.id, activity_type="call", description=f"Intro call with {name.split()[0]}",
                                completed_at=n - timedelta(days=3), assigned_to=ctx.user.id, created_by=ctx.user.id))
        ctx.db.add(Activity(tenant_id=ctx.tenant_id, lead_id=lead.id, activity_type="task", description=task, due_at=lead.next_follow_up_at,
                            assigned_to=ctx.user.id, created_by=ctx.user.id))
    audit.record(ctx.db, tenant_id=ctx.tenant_id, actor_id=ctx.user.id, action="workspace.sample_data_loaded", entity_type="workspace", entity_id=ctx.tenant_id)
    return len(SAMPLES)
