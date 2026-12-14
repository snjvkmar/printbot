import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine

from app.db import repo
from app.db.models import DELIVERED, PENDING_REVIEW, Base, make_engine, make_session_factory


@pytest.fixture()
def session():
    engine = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with make_session_factory(engine)() as s:
        yield s


def test_user_is_hashed_and_reused(session):
    a = repo.get_or_create_user(session, "webchat", "parent-1")
    b = repo.get_or_create_user(session, "webchat", "parent-1")
    c = repo.get_or_create_user(session, "webchat", "parent-2")
    assert a.id == b.id != c.id
    assert "parent-1" not in a.channel_user_hash


def test_consent_request_status_feedback(session):
    user = repo.get_or_create_user(session, "webchat", "p")
    repo.record_consent(session, user, "v1")
    assert len(user.consents) == 1
    req = repo.create_request(session, user, "{}", reply_ref="+4712345678")
    assert req.status == "pending" and len(req.id) == 32
    repo.update_status(session, req.id, PENDING_REVIEW)
    done = repo.update_status(session, req.id, DELIVERED, cost_cents=3, clear_reply_ref=True)
    assert done.delivered_at is not None and done.reply_ref is None and done.cost_cents == 3
    fb = repo.add_feedback(session, req.id, rating=5, printed=True)
    assert fb.printed == 1


def test_update_status_unknown_request(session):
    with pytest.raises(KeyError):
        repo.update_status(session, "nope", DELIVERED)


def test_mark_message_seen_dedupes(session):
    assert repo.mark_message_seen(session, "m1") is True
    assert repo.mark_message_seen(session, "m1") is False
    assert repo.mark_message_seen(session, "m2") is True


def test_migration_matches_models(tmp_path):
    url = f"sqlite:///{tmp_path / 'm.db'}"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    with create_engine(url).connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_pending_clarification_is_saved_popped_and_expires(session):
    repo.set_pending(session, "k", "Lag en quiz")
    repo.set_pending(session, "k", "Lag en quiz om dyr")  # replaces
    assert repo.pop_pending(session, "k", 1800) == "Lag en quiz om dyr"
    assert repo.pop_pending(session, "k", 1800) is None  # popped once
    repo.set_pending(session, "k", "old")
    assert repo.pop_pending(session, "k", -1) is None  # expired


def test_outbox_is_ordered_and_drained_once(session):
    repo.push_outbox(session, "h", {"type": "text", "text": "først æ"})
    repo.push_outbox(session, "h", {"type": "text", "text": "så"})
    repo.push_outbox(session, "other", {"type": "text", "text": "x"})
    assert [m["text"] for m in repo.drain_outbox(session, "h")] == ["først æ", "så"]
    assert repo.drain_outbox(session, "h") == []
    assert len(repo.drain_outbox(session, "other")) == 1


def test_delete_user_data_clears_chat_state(session):
    user = repo.get_or_create_user(session, "webchat", "gone")
    repo.set_pending(session, user.channel_user_hash, "text")
    repo.push_outbox(session, user.channel_user_hash, {"type": "text", "text": "x"})
    repo.delete_user_data(session, user)
    assert repo.pop_pending(session, user.channel_user_hash, 1800) is None
    assert repo.drain_outbox(session, user.channel_user_hash) == []
