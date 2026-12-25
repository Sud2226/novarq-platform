"""Who may see and use an account. Every route and query goes through here."""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import HTTPException, Request
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import InstagramAccount
from .models import Publication, PublicationTarget, SocialAccount


@dataclass(frozen=True)
class Me:
    id: str
    name: str
    level: str = "admin"

    @property
    def manager(self) -> bool:
        return self.level in ("manager", "admin")


def me(request: Request) -> Me:
    """The signed-in platform user. A standalone install has one user."""
    u = getattr(request.state, "platform_user", None)
    return Me(u.user_id, u.name or u.username, u.level) if u else Me("studio", "studio")


def seen(who: Me):
    return or_(SocialAccount.owner == who.id, SocialAccount.shared.is_(True))


def account_ids(db: Session, who: Me) -> set[int]:
    return set(db.scalars(select(SocialAccount.id).where(seen(who))).all())


def account(db: Session, aid: int, who: Me, manage: bool = False) -> SocialAccount:
    a = db.get(SocialAccount, aid)
    if a is None or not (a.owner == who.id or a.shared):
        raise HTTPException(404, "Account not found")  # never says that somebody else has it
    if manage and not (a.owner == who.id or (a.shared and who.manager)):
        raise HTTPException(403, f"Only {a.owner_name or 'a manager'} can change this account")
    return a


def visible_publications(who: Me, ids: set[int]):
    mine = Publication.owner == who.id
    return or_(mine, Publication.id.in_(select(PublicationTarget.publication_id).where(PublicationTarget.account_id.in_(ids)))) if ids else mine


def publication(db: Session, pid: int, who: Me, edit: bool = False) -> Publication:
    p = db.get(Publication, pid)
    ids = account_ids(db, who)
    if p is None or not (p.owner == who.id or any(t.account_id in ids for t in p.targets)):
        raise HTTPException(404, "Post not found")
    if edit and p.owner != who.id and not who.manager:
        raise HTTPException(403, f"Only {p.owner_name or 'its creator'} or a manager can change this post")
    return p


def target(db: Session, tid: int, who: Me, edit: bool = False) -> PublicationTarget:
    t = db.get(PublicationTarget, tid)
    if t is None or not (t.publication.owner == who.id or t.account_id in account_ids(db, who)):
        raise HTTPException(404, "Post not found")
    if edit and t.publication.owner != who.id and t.account.owner != who.id and not who.manager:
        raise HTTPException(403, "Only the person who made this post or a manager can change it")
    return t


# ------------------------------------------------------------------ Instagram rows made by the older screens
def mirror_instagram(db: Session) -> None:
    """Every Instagram connection appears as a social account. Ones from before owners existed belong to the team."""
    known = {a.ig_id: a for a in db.scalars(select(SocialAccount).where(SocialAccount.platform == "instagram")).all()}
    for ig in db.scalars(select(InstagramAccount)).all():
        a = known.get(ig.id)
        if a is None:
            a = SocialAccount(platform="instagram", external_id=ig.ig_user_id, ig_id=ig.id, owner="", shared=True, connected_at=ig.connected_at)
            try:
                with db.begin_nested():
                    db.add(a)
            except IntegrityError:  # another request added it a moment ago
                a = db.scalar(select(SocialAccount).where(SocialAccount.ig_id == ig.id))
                if a is None:
                    continue
        sync_instagram(a, ig)
    db.flush()


def sync_instagram(a: SocialAccount, ig: InstagramAccount) -> None:
    a.name, a.handle = ig.name or ig.username, ig.username
    a.account_type = (ig.account_type or "Professional account").replace("_", " ").title()
    a.avatar_url, a.url = ig.profile_picture_url, f"https://www.instagram.com/{ig.username}/" if ig.username else ""
    a.active, a.is_default, a.expires_at, a.scopes = ig.active, ig.is_default, ig.token_expires_at, ig.scopes
    a.reauth_required, a.last_error, a.last_sync_at = ig.reauth_required, ig.last_error, ig.last_sync_at or a.last_sync_at
    missing = bool(ig.scopes) and "instagram_content_publish" not in ig.scopes
    a.can_publish, a.problem = not missing, "Publishing permission wasn't given. Connect it again and allow content publishing." if missing else ""
    a.stats = {**(a.stats or {}), "followers": ig.followers_count, "posts": ig.media_count}


def instagram_ids(db: Session, request: Request) -> set[int]:
    """instagram_accounts rows this person may use, for the older routes."""
    mirror_instagram(db)
    return set(db.scalars(select(SocialAccount.ig_id).where(SocialAccount.platform == "instagram", seen(me(request)))).all())


def instagram(db: Session, ig_id: int, request: Request, manage: bool = False) -> InstagramAccount:
    mirror_instagram(db)
    a = db.scalar(select(SocialAccount).where(SocialAccount.ig_id == ig_id))
    if a is None:
        raise HTTPException(404, "Account not found")
    account(db, a.id, me(request), manage)
    return db.get(InstagramAccount, ig_id)
