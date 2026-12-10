from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from app.channels.webchat import WebChatChannel, create_router

STATIC = Path(__file__).parent / "static"


def create_app() -> FastAPI:
    app = FastAPI(title="printbot")
    app.include_router(create_router(WebChatChannel()))

    @app.get("/")
    def index():
        return FileResponse(STATIC / "chat.html")

    return app


app = create_app()
