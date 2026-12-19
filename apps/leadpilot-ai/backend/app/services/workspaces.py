import re
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Membership, Tenant, User


def slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "workspace"
    return f"{base}-{secrets.token_hex(3)}"


def create_workspace(db: Session, name: str, owner: User) -> Tenant:
    t = Tenant(name=name, slug=slugify(name))
    db.add(t)
    db.flush()
    db.add(Membership(tenant_id=t.id, user_id=owner.id, role="owner"))
    db.flush()
    return t


def workspaces_for(db: Session, user: User):
    rows = db.execute(
        select(Tenant, Membership.role)
        .join(Membership, Membership.tenant_id == Tenant.id)
        .where(Membership.user_id == user.id, Membership.status == "active")
        .order_by(Membership.created_at)
    ).all()
    return [{"id": t.id, "name": t.name, "slug": t.slug, "role": role} for t, role in rows]
