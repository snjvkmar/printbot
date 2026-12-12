import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import gateway
from app.core.i18n import t
from app.channels.webchat import WebChatChannel, create_router
from app.db.models import Base, make_engine, make_session_factory
from app.storage import LocalStorage

MATH = "Lag et matteark med pluss for 2. trinn, 12 oppgaver"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    engine = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    deps = gateway.Deps(make_session_factory(engine), LocalStorage(tmp_path))
    gateway._pending.clear()
    monkeypatch.delenv("REVIEW_MODE", raising=False)
    app = FastAPI()
    app.include_router(create_router(WebChatChannel()))
    app.dependency_overrides[gateway.get_deps] = lambda: deps
    return TestClient(app)


def say(client, user, text, channel="webchat"):
    return client.post("/chat", json={"user_id": user, "channel": channel, "text": text})


def accept(client, user):
    say(client, user, "hei")
    say(client, user, "ja")


def texts(resp):
    return [m["text"] for m in resp.json()["messages"]]


def test_consent_then_math_request_delivers_pdf(client):
    first = say(client, "p1", MATH)
    assert gateway.consent_prompt() in texts(first) and first.json()["request_id"] is None
    assert t("welcome") in texts(say(client, "p1", "ja"))
    resp = say(client, "p1", MATH)
    rid = resp.json()["request_id"]
    assert rid
    status = client.get(f"/chat/{rid}", params={"user_id": "p1"}).json()
    assert status["status"] == "delivered"
    assert any(m["type"] == "document" for m in status["messages"])
    pdf = client.get(status["pdf_url"])
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_clarifying_answer_is_joined_to_original(client):
    accept(client, "p2")
    q = say(client, "p2", "Lag en quiz om dyr med 3 spørsmål")
    assert q.json()["request_id"] is None and "trinn" in texts(q)[0].lower()
    rid = say(client, "p2", "2. trinn").json()["request_id"]
    assert rid
    assert client.get(f"/chat/{rid}", params={"user_id": "p2"}).json()["status"] == "delivered"


def test_review_mode_holds_pdf_back(client, monkeypatch):
    monkeypatch.setenv("REVIEW_MODE", "on")
    accept(client, "p3")
    rid = say(client, "p3", MATH).json()["request_id"]
    assert client.get(f"/chat/{rid}", params={"user_id": "p3"}).json()["status"] == "pending_review"
    assert client.get(f"/chat/{rid}/pdf", params={"user_id": "p3"}).status_code == 404


def test_failure_sends_apology(client, monkeypatch):
    def boom(spec):
        raise RuntimeError("model down")

    monkeypatch.setattr(gateway, "generate_content", boom)
    accept(client, "p4")
    rid = say(client, "p4", MATH).json()["request_id"]
    body = client.get(f"/chat/{rid}", params={"user_id": "p4"}).json()
    assert body["status"] == "failed"
    assert t("apology") in [m["text"] for m in body["messages"]]


def test_other_user_cannot_read_request(client):
    accept(client, "p5")
    rid = say(client, "p5", MATH).json()["request_id"]
    assert client.get(f"/chat/{rid}", params={"user_id": "intruder"}).status_code == 404
    assert client.get(f"/chat/{rid}/pdf", params={"user_id": "intruder"}).status_code == 404


def test_wrong_channel_is_400(client):
    assert say(client, "p6", "hei", channel="whatsapp").status_code == 400


def _delivered(client, user):
    accept(client, user)
    return say(client, user, MATH).json()["request_id"]


def test_consent_text_has_placeholders_and_delete_hint(client, monkeypatch):
    text = texts(say(client, "c1", "hei"))[0]
    assert "[NAVN PÅ BEHANDLINGSANSVARLIG]" in text and "slett data" in text
    monkeypatch.setenv("CONTROLLER_NAME", "Hei Skole AS")
    monkeypatch.setenv("CONTROLLER_EMAIL", "post@example.no")
    text = texts(say(client, "c2", "hei"))[0]
    assert "Hei Skole AS" in text and "post@example.no" in text


def test_feedback_is_asked_and_stored(client):
    rid = _delivered(client, "f1")
    messages = client.get(f"/chat/{rid}", params={"user_id": "f1"}).json()["messages"]
    assert t("feedback_question") in [m["text"] for m in messages]
    assert t("feedback_thanks") in texts(say(client, "f1", "ja"))
    with client.app.dependency_overrides[gateway.get_deps]().session_factory() as session:
        from app.db.models import Feedback

        fb = session.query(Feedback).one()
        assert fb.request_id == rid and fb.printed == 1


def test_delete_my_data_erases_rows_and_pdfs(client, tmp_path):
    rid = _delivered(client, "d1")
    assert (tmp_path / f"{rid}.pdf").exists()
    assert t("deleted") in texts(say(client, "d1", "Slett data"))
    assert not (tmp_path / f"{rid}.pdf").exists()
    deps = client.app.dependency_overrides[gateway.get_deps]()
    from app.db.models import Consent, Request, User

    with deps.session_factory() as session:
        assert session.query(User).count() == 0
        assert session.query(Request).count() == 0 and session.query(Consent).count() == 0
    assert client.get(f"/chat/{rid}", params={"user_id": "d1"}).status_code == 404


EN_MATH = "Make an addition worksheet for grade 2"


def test_english_user_gets_english_replies_and_pdf(client):
    first = say(client, "e1", "hello")
    assert texts(first) == [gateway.consent_prompt("en")] and "Reply \"yes\"" in texts(first)[0]
    assert texts(say(client, "e1", "yes")) == [t("welcome", "en")]
    resp = say(client, "e1", EN_MATH)
    assert texts(resp) == [t("working", "en")]
    rid = resp.json()["request_id"]
    body = client.get(f"/chat/{rid}", params={"user_id": "e1"}).json()
    assert body["status"] == "delivered"
    assert [m["text"] for m in body["messages"] if m["type"] == "text"] == [t("feedback_question", "en")]
    assert next(m for m in body["messages"] if m["type"] == "document")["text"] == t("delivered_caption", "en")
    from io import BytesIO

    from pypdf import PdfReader

    pdf = client.get(body["pdf_url"]).content
    text = " ".join(page.extract_text() for page in PdfReader(BytesIO(pdf)).pages)
    assert "Answer key" in text and "Name:" in text and "Fasit" not in text


def test_language_follows_the_latest_clear_message(client):
    accept(client, "m1")  # Norwegian: "hei" / "ja"
    assert texts(say(client, "m1", "delete data")) == [t("deleted", "en")]
    accept(client, "m2")
    assert texts(say(client, "m2", "Slett data")) == [t("deleted", "nb")]


def test_ambiguous_message_keeps_stored_language_else_uses_locale():
    assert gateway._reply_lang("ok", "nb-NO", "en") == "en"
    assert gateway._reply_lang("ok", "en-US", None) == "en"
    assert gateway._reply_lang("ok", "nb-NO", None) == "nb"
    assert gateway._reply_lang("hello", "nb-NO", "nb") == "en"  # a clear message beats the stored language


def test_model_failure_while_parsing_gives_apology_not_500(client, monkeypatch):
    def down(text, locale):
        raise RuntimeError("credit balance too low")

    monkeypatch.setattr(gateway, "parse_request", down)
    accept(client, "x1")
    resp = say(client, "x1", MATH)
    assert resp.status_code == 200 and resp.json()["request_id"] is None
    assert any(t("apology", "en") in m for m in texts(resp))
