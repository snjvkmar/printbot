"""The only database functions the app uses. They flush; the caller commits."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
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
