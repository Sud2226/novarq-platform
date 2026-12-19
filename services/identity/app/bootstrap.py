"""First-run setup, run by deploy/install.sh after migrations:

    python -m app.bootstrap                 # add missing apps; create `admin` if there are no users yet
    python -m app.bootstrap --reset-admin   # break-glass: new one-time password for `admin`, ends its sessions

The password is printed once, to this terminal only. It is never logged or stored in plain text,
and it must be changed at first sign-in.
"""
from __future__ import annotations

import argparse
import sys

from sqlalchemy import func, select

from . import audit, sessions
from .db import new_session
from .models import User
from .registry import ensure_apps
from .security import generate_password, hash_password

ADMIN = "admin"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--reset-admin", action="store_true", help="issue a new one-time password for the admin account")
    args = p.parse_args(argv)

    db = new_session()
    try:
        added = ensure_apps(db)
        if added:
            print(f"Registered {added} application(s).")
        users = db.scalar(select(func.count()).select_from(User)) or 0
        admin = db.scalar(select(User).where(User.username == ADMIN))

        if users == 0:
            password = generate_password()
            admin = User(username=ADMIN, full_name="Administrator", platform_role="super_admin",
                         password_hash=hash_password(password), must_change_password=True)
            db.add(admin)
            db.flush()
            audit.record(db, "user.bootstrap", actor=admin, target_type="user", target_id=admin.id)
            db.commit()
            _show(password, created=True)
        elif args.reset_admin:
            if admin is None:
                print("There is no 'admin' account to reset.", file=sys.stderr)
                return 1
            password = generate_password()
            admin.password_hash = hash_password(password)
            admin.must_change_password = True
            admin.status = "active"
            admin.failed_logins = 0
            admin.locked_until = None
            sessions.revoke_all(db, admin.id)
            audit.record(db, "user.password_reset", actor=admin, target_type="user", target_id=admin.id,
                         detail={"via": "bootstrap --reset-admin"})
            db.commit()
            _show(password, created=False)
        else:
            print("Users already exist; nothing to create.")
        return 0
    finally:
        db.close()


def _show(password: str, *, created: bool) -> None:
    what = "Created the first account" if created else "Reset the admin password"
    print(f"\n  {what}.\n    Username: {ADMIN}\n    One-time password: {password}\n"
          "  Sign in and choose a new password (at least 12 characters). This password is shown only once.\n")


if __name__ == "__main__":
    raise SystemExit(main())
