from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from app.admin import create_admin_router
from app.channels.webchat import WebChatChannel, create_router
from app.gateway import register_channel

STATIC = Path(__file__).parent / "static"


def create_app() -> FastAPI:
    app = FastAPI(title="printbot")
    webchat = WebChatChannel()
    register_channel("webchat", webchat)
    app.include_router(create_router(webchat))
    app.include_router(create_admin_router())

    @app.get("/")
    def index():
        return FileResponse(STATIC / "chat.html")

    return app


app = create_app()
