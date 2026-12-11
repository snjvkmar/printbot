"""The only database functions the app uses. They flush; the caller commits."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import (
    DELIVERED,
    Consent,
    Feedback,
    Request,
    SeenMessage,
    User,
    hash_channel_user,
)


def get_or_create_user(session: Session, channel: str, raw_id: str) -> User:
    digest = hash_channel_user(channel, raw_id)
    user = session.scalar(select(User).where(User.channel == channel, User.channel_user_hash == digest))
    if user is None:
        user = User(channel=channel, channel_user_hash=digest)
        session.add(user)
        session.flush()
    return user


def record_consent(session: Session, user: User, text_version: str) -> Consent:
    consent = Consent(user_id=user.id, text_version=text_version)
    session.add(consent)
    session.flush()
    return consent


def create_request(session: Session, user: User, spec_json: str, reply_ref: str | None = None) -> Request:
    req = Request(id=uuid.uuid4().hex, user_id=user.id, spec_json=spec_json, reply_ref=reply_ref)
    session.add(req)
    session.flush()
    return req


def update_status(
    session: Session, request_id: str, status: str, *, cost_cents: int | None = None, clear_reply_ref: bool = False
) -> Request:
    req = session.get(Request, request_id)
    if req is None:
        raise KeyError(request_id)
    req.status = status
    if cost_cents is not None:
        req.cost_cents = cost_cents
    if status == DELIVERED:
        req.delivered_at = datetime.now(timezone.utc)
    if clear_reply_ref:
        req.reply_ref = None
    session.flush()
    return req


def add_feedback(
    session: Session, request_id: str, *, rating: int | None = None, printed: bool | None = None, comment: str | None = None
) -> Feedback:
    fb = Feedback(
        request_id=request_id,
        rating=rating,
        printed=None if printed is None else int(printed),
        comment=comment,
    )
    session.add(fb)
    session.flush()
    return fb


def mark_message_seen(session: Session, message_id: str) -> bool:
    """True if the message is new, False if it was already handled."""
    try:
        with session.begin_nested():
            session.add(SeenMessage(message_id=message_id))
            session.flush()
    except IntegrityError:
        return False
    return True


def latest_unrated_request(session: Session, user: User) -> Request | None:
    """Most recent delivered request of the user that has no feedback yet."""
    return session.scalar(
        select(Request)
        .where(Request.user_id == user.id, Request.status == DELIVERED)
        .where(~select(Feedback.id).where(Feedback.request_id == Request.id).exists())
        .order_by(Request.delivered_at.desc())
        .limit(1)
    )


def delete_user_data(session: Session, user: User) -> list[str]:
    """Erase the user and everything linked to them. Returns the request ids (for stored PDFs)."""
    ids = list(session.scalars(select(Request.id).where(Request.user_id == user.id)))
    if ids:
        session.execute(delete(Feedback).where(Feedback.request_id.in_(ids)))
        session.execute(delete(Request).where(Request.id.in_(ids)))
    session.execute(delete(Consent).where(Consent.user_id == user.id))
    session.delete(user)
    session.flush()
    return ids


def _start_of_utc_day() -> datetime:
    return datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)


def requests_today(session: Session, user: User) -> int:
    return session.scalar(
        select(func.count()).select_from(Request).where(Request.user_id == user.id, Request.created_at >= _start_of_utc_day())
    ) or 0


def spend_today_cents(session: Session) -> int:
    return session.scalar(select(func.coalesce(func.sum(Request.cost_cents), 0)).where(Request.created_at >= _start_of_utc_day())) or 0
