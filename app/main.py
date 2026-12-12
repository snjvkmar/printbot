from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.admin import create_admin_router
from app.channels.webchat import WebChatChannel, create_router
from app.channels.whatsapp import WhatsAppChannel, create_router as create_whatsapp_router
from app.gateway import register_channel

STATIC = Path(__file__).parent / "static"
FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"


def create_app() -> FastAPI:
    app = FastAPI(title="printbot")
    webchat = WebChatChannel()
    register_channel("webchat", webchat)
    app.include_router(create_router(webchat))
    whatsapp = WhatsAppChannel.from_env()
    if whatsapp is not None:
        register_channel("whatsapp", whatsapp)
        app.include_router(create_whatsapp_router(whatsapp))
    app.include_router(create_admin_router())

    @app.get("/healthz")
    def healthz():
        return {"ok": True}

    @app.get("/")
    def index():
        return FileResponse(STATIC / "chat.html")

    app.mount("/fonts", StaticFiles(directory=FONTS), name="fonts")
    return app


app = create_app()
