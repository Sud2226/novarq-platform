"""Request context (tenant + user). Phase 1 runs single-tenant without login; Phase 7 replaces
`get_context` with JWT/OIDC validation and RBAC checks without touching the routers."""
from __future__ import annotations

from dataclasses import dataclass

from .config import settings


@dataclass
class Context:
    tenant_id: str
    user_id: str | None = None
    role: str = "admin"


def get_context() -> Context:
    return Context(tenant_id=settings.default_tenant)
