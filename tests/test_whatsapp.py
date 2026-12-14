import hashlib
import hmac
import json
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import gateway
from app.channels.whatsapp import WhatsAppChannel, create_router
from app.core.i18n import t, t_both
from app.db.models import Base, make_engine, make_session_factory
from app.storage import LocalStorage

FIX = Path(__file__).parent / "fixtures" / "whatsapp"
SECRET = "app-secret"
WA_ID = "15551234567"
NOW = 1765400100.0


def load(name, text=None, msg_id=None):
    data = json.loads((FIX / name).read_text())
    msg = data["entry"][0]["changes"][0]["value"].get("messages", [{}])[0]
    if text is not None:
        msg["text"]["body"] = text
    if msg_id is not None:
        msg["id"] = msg_id
    return data


@pytest.fixture()
def env(tmp_path):
    sent = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        if request.url.path.endswith("/media"):
            return httpx.Response(200, json={"id": "media-1"})
        return httpx.Response(200, json={"messages": [{"id": "wamid.out"}]})

    channel = WhatsAppChannel(
        "tok", "100000000000001", SECRET, "verify-me",
        http=httpx.Client(transport=httpx.MockTransport(handler)), clock=lambda: NOW,
    )
    engine = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    deps = gateway.Deps(make_session_factory(engine), LocalStorage(tmp_path))
    gateway._pending.clear()
    app = FastAPI()
    app.include_router(create_router(channel))
    app.dependency_overrides[gateway.get_deps] = lambda: deps
    return TestClient(app), channel, sent


def post(client, payload, secret=SECRET, signed=True):
    body = json.dumps(payload).encode()
    headers = {"Content-Type": "application/json"}
    if signed:
        headers["X-Hub-Signature-256"] = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post("/webhooks/whatsapp", content=body, headers=headers)


def bodies(sent):
    return [json.loads(r.content) for r in sent if r.url.path.endswith("/messages")]


def test_verification_handshake(env):
    client, *_ = env
    ok = client.get("/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "1234"})
    assert ok.status_code == 200 and ok.text == "1234"
    bad = client.get("/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "nope", "hub.challenge": "1"})
    assert bad.status_code == 403


def test_bad_or_missing_signature_is_rejected(env):
    client, _, sent = env
    assert post(client, load("text_message.json"), secret="wrong").status_code == 403
    assert post(client, load("text_message.json"), signed=False).status_code == 403
    assert sent == []


def test_text_message_gets_consent_prompt(env):
    client, _, sent = env
    assert post(client, load("text_message.json")).status_code == 200
    out = bodies(sent)
    assert len(out) == 1 and out[0]["to"] == WA_ID and out[0]["text"]["body"] == gateway.consent_prompt()
    assert sent[0].headers["Authorization"] == "Bearer tok"


def test_duplicate_delivery_is_ignored(env):
    client, _, sent = env
    post(client, load("text_message.json"))
    post(client, load("text_message.json"))
    assert len(bodies(sent)) == 1


def test_full_flow_sends_pdf_as_document(env):
    client, _, sent = env
    post(client, load("text_message.json", "hei", "wamid.1"))
    post(client, load("text_message.json", "ja", "wamid.2"))
    post(client, load("text_message.json", msg_id="wamid.3"))
    docs = [b for b in bodies(sent) if b["type"] == "document"]
    assert len(docs) == 1 and docs[0]["document"]["id"] == "media-1" and docs[0]["document"]["filename"].endswith(".pdf")
    upload = next(r for r in sent if r.url.path.endswith("/media"))
    assert b"%PDF" in upload.content
    assert bodies(sent)[-1]["text"]["body"] == t("feedback_question")


def test_status_updates_are_ignored(env):
    client, _, sent = env
    assert post(client, load("status_update.json")).status_code == 200
    assert sent == []


def test_non_text_message_gets_hint(env):
    client, _, sent = env
    post(client, load("image_message.json"))
    assert [b["text"]["body"] for b in bodies(sent)] == [t_both("text_only")]


def test_closed_service_window_sends_nothing(env):
    client, channel, sent = env
    channel.note_inbound(WA_ID, NOW - 25 * 3600)
    channel.send_text(WA_ID, "hei")
    channel.send_document(WA_ID, "x.pdf", b"%PDF")
    assert sent == []
    channel.note_inbound(WA_ID, NOW - 3600)
    channel.send_text(WA_ID, "hei")
    assert len(sent) == 1


def test_from_env_names_missing_variables(monkeypatch, caplog):
    for name in ("WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    assert WhatsAppChannel.from_env() is None and not caplog.records  # nothing set: stays quiet
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "v")
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "s")
    assert WhatsAppChannel.from_env() is None
    assert "WHATSAPP_TOKEN" in caplog.text and "WHATSAPP_PHONE_NUMBER_ID" in caplog.text and "WHATSAPP_APP_SECRET" not in caplog.text
