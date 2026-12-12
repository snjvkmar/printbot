from fastapi.testclient import TestClient

from app.main import create_app


def test_healthz():
    r = TestClient(create_app()).get("/healthz")
    assert r.status_code == 200 and r.json() == {"ok": True}


def test_chat_page_and_fonts_are_served():
    client = TestClient(create_app())
    page = client.get("/")
    assert page.status_code == 200 and "Hanna" in page.text
    assert client.get("/fonts/Andika-Regular.ttf").status_code == 200
