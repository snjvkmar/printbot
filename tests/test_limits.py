import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import gateway
from app.core.i18n import t
from app.channels.webchat import WebChatChannel, create_router
from app.core import llm
from app.db.models import Base, Request, hash_channel_user, make_engine, make_session_factory
from app.storage import LocalStorage

MATH = "Lag et matteark med pluss for 2. trinn, 12 oppgaver"


@pytest.fixture()
def env(tmp_path, monkeypatch):
    engine = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    deps = gateway.Deps(make_session_factory(engine), LocalStorage(tmp_path))
    gateway._pending.clear()
    for name in ("PILOT_ALLOWLIST", "DAILY_LIMIT_PER_USER", "DAILY_SPEND_CAP_CENTS", "REVIEW_MODE"):
        monkeypatch.delenv(name, raising=False)
    app = FastAPI()
    app.include_router(create_router(WebChatChannel()))
    app.dependency_overrides[gateway.get_deps] = lambda: deps
    return TestClient(app), deps


def say(client, user, text):
    r = client.post("/chat", json={"user_id": user, "channel": "webchat", "text": text})
    return r.json()


def accept(client, user):
    say(client, user, "hei")
    say(client, user, "ja")


def texts(body):
    return [m["text"] for m in body["messages"]]


def test_allowlist_blocks_unknown_users(env, monkeypatch):
    client, deps = env
    monkeypatch.setenv("PILOT_ALLOWLIST", "x," + hash_channel_user("webchat", "ok-user"))
    assert texts(say(client, "stranger", "hei")) == [t("not_allowed")]
    assert gateway.consent_prompt() in texts(say(client, "ok-user", "hei"))
    with deps.session_factory() as s:
        assert s.query(Base.metadata.tables["users"]).count() == 1  # only the allowed user got a row


def test_per_user_daily_limit(env, monkeypatch):
    client, _ = env
    monkeypatch.setenv("DAILY_LIMIT_PER_USER", "1")
    accept(client, "u1")
    assert say(client, "u1", MATH)["request_id"]
    blocked = say(client, "u1", MATH)
    assert blocked["request_id"] is None and t("user_limit", n=1) in texts(blocked)


def test_global_spend_cap(env, monkeypatch):
    client, deps = env
    monkeypatch.setenv("DAILY_SPEND_CAP_CENTS", "5")
    accept(client, "a")
    accept(client, "b")
    rid = say(client, "a", MATH)["request_id"]
    with deps.session_factory() as s:
        s.get(Request, rid).cost_cents = 5
        s.commit()
    blocked = say(client, "b", MATH)
    assert blocked["request_id"] is None and t("spend_cap") in texts(blocked)


def test_cost_is_recorded_on_the_request(env, monkeypatch):
    client, deps = env
    real = gateway.generate_content

    def spending(spec):
        llm.record_usage(200_000, 20_000)  # 0.2 * $3 + 0.02 * $15 = $0.90
        return real(spec)

    monkeypatch.setattr(gateway, "generate_content", spending)
    accept(client, "c")
    rid = say(client, "c", MATH)["request_id"]
    with deps.session_factory() as s:
        assert s.get(Request, rid).cost_cents == 90


def test_estimate_cost_rounds_up_and_uses_env(monkeypatch):
    assert llm.estimate_cost_cents(llm.Usage(0, 0)) == 0
    assert llm.estimate_cost_cents(llm.Usage(1000, 500)) == 2  # 1.05 cents, rounded up
    monkeypatch.setenv("LLM_PRICE_IN", "1")
    monkeypatch.setenv("LLM_PRICE_OUT", "5")
    assert llm.estimate_cost_cents(llm.Usage(1_000_000, 1_000_000)) == 600
