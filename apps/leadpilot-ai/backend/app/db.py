from collections.abc import Iterator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session

from .config import get_settings

engine = create_engine(get_settings().database_url, pool_pre_ping=True, future=True)


@event.listens_for(engine, "checkin")
def _reset_tenant(dbapi_conn, _record):  # pragma: no cover - pool hook
    # Never let one request's tenant context leak into the next pooled use.
    try:
        cur = dbapi_conn.cursor()
        cur.execute("RESET app.tenant_id")
        cur.close()
        dbapi_conn.commit()
    except Exception:
        pass


def new_session() -> Session:
    """A session pinned to one connection, so the RLS tenant setting survives commits."""
    conn = engine.connect()
    return Session(bind=conn, autoflush=False, expire_on_commit=False)


def close_session(db: Session) -> None:
    conn = db.get_bind()
    db.close()
    conn.close()


class Base(DeclarativeBase):
    pass


def set_tenant_context(db: Session, tenant_id) -> None:
    """Sets the Postgres RLS tenant for this connection (defence in depth)."""
    db.execute(text("SELECT set_config('app.tenant_id', :t, false)"), {"t": str(tenant_id) if tenant_id else ""})
    db.commit()  # set_config is transactional; commit so a later rollback can't undo it


def get_db() -> Iterator[Session]:
    db = new_session()
    try:
        yield db
    finally:
        close_session(db)
