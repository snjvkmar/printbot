import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import gateway
from app.admin import create_admin_router
from app.channels.webchat import WebChatChannel, create_router
from app.db.models import Base, make_engine, make_session_factory
from app.storage import LocalStorage

MATH = "Lag et matteark med pluss for 2. trinn, 12 oppgaver"
AUTH = ("admin", "pw")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    engine = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    deps = gateway.Deps(make_session_factory(engine), LocalStorage(tmp_path))
    gateway._pending.clear()
    monkeypatch.setenv("REVIEW_MODE", "on")
    monkeypatch.setenv("ADMIN_USER", "admin")
    monkeypatch.setenv("ADMIN_PASSWORD", "pw")
    webchat = WebChatChannel()
    gateway.register_channel("webchat", webchat)
    app = FastAPI()
    app.include_router(create_router(webchat))
    app.include_router(create_admin_router())
    app.dependency_overrides[gateway.get_deps] = lambda: deps
    c = TestClient(app, follow_redirects=False)
    c.webchat = webchat
    return c


def queued(client, user="p1"):
    for text in ("hei", "ja"):
        client.post("/chat", json={"user_id": user, "channel": "webchat", "text": text})
    return client.post("/chat", json={"user_id": user, "channel": "webchat", "text": MATH}).json()["request_id"]


def test_requires_auth(client):
    assert client.get("/admin").status_code == 401
    assert client.get("/admin", auth=("admin", "wrong")).status_code == 401


def test_disabled_without_credentials(client, monkeypatch):
    monkeypatch.delenv("ADMIN_PASSWORD")
    assert client.get("/admin", auth=AUTH).status_code == 503


def test_queue_review_and_pdf(client):
    rid = queued(client)
    assert rid[:8] in client.get("/admin", auth=AUTH).text or rid in client.get("/admin", auth=AUTH).text
    page = client.get(f"/admin/{rid}", auth=AUTH)
    assert page.status_code == 200 and "worksheet" in page.text
    assert client.get(f"/admin/{rid}/pdf", auth=AUTH).content.startswith(b"%PDF")


def test_approve_delivers_to_parent(client):
    rid = queued(client)
    assert client.post(f"/admin/{rid}/approve", auth=AUTH).status_code == 303
    body = client.get(f"/chat/{rid}", params={"user_id": "p1"}).json()
    assert body["status"] == "delivered"
    assert client.get(body["pdf_url"]).content.startswith(b"%PDF")
    assert client.post(f"/admin/{rid}/approve", auth=AUTH).status_code == 409


def test_reject_sends_reason_and_blocks_pdf(client):
    rid = queued(client)
    assert client.post(f"/admin/{rid}/reject", data={"reason": "For vanskelig"}, auth=AUTH).status_code == 303
    body = client.get(f"/chat/{rid}", params={"user_id": "p1"}).json()
    assert body["status"] == "rejected"
    assert any("For vanskelig" in m["text"] for m in body["messages"])
    assert client.get(f"/chat/{rid}/pdf", params={"user_id": "p1"}).status_code == 404
    assert "Nothing to review" in client.get("/admin", auth=AUTH).text
