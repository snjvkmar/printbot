"""Web chat adapter: a tiny HTTP API plus an in-memory outbox. No business logic here."""
from __future__ import annotations

import logging
from collections import defaultdict

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response

from app.core.i18n import t_both
from app.core.schemas import InboundMessage
from app.db.models import DELIVERED, Request
from app.db.repo import get_or_create_user
from app.gateway import Deps, get_deps, handle_inbound

log = logging.getLogger(__name__)


class WebChatChannel:
    """Collects outgoing messages until the browser polls for them. Lost on restart."""

    def __init__(self) -> None:
        self.outbox: dict[str, list[dict]] = defaultdict(list)

    def send_text(self, to: str, text: str) -> None:
        self.outbox[to].append({"type": "text", "text": text})

    def send_document(self, to: str, filename: str, data: bytes, caption: str = "") -> None:
        # The PDF itself is served by GET /chat/{id}/pdf; the browser only needs to know it exists.
        self.outbox[to].append({"type": "document", "filename": filename, "text": caption})

    def drain(self, to: str) -> list[dict]:
        return self.outbox.pop(to, [])


def create_router(channel: WebChatChannel) -> APIRouter:
    router = APIRouter()

    def _owned_request(deps: Deps, request_id: str, user_id: str) -> Request:
        with deps.session_factory() as session:
            req = session.get(Request, request_id)
            if req is None:
                raise HTTPException(404)
            owner = get_or_create_user(session, "webchat", user_id)
            if req.user_id != owner.id:
                raise HTTPException(404)
            session.expunge(req)
            return req

    @router.post("/chat")
    def post_chat(message: InboundMessage, background: BackgroundTasks, deps: Deps = Depends(get_deps)):
        if message.channel != "webchat":
            raise HTTPException(400, "channel must be webchat")
        try:
            request_id = handle_inbound(message, channel, background, deps)
        except Exception:  # noqa: BLE001 - for example the model API is down or out of credit
            log.exception("webchat: handling failed")
            channel.send_text(message.user_id, t_both("apology"))
            request_id = None
        return {"request_id": request_id, "messages": channel.drain(message.user_id)}

    @router.get("/chat/{request_id}")
    def get_status(request_id: str, user_id: str, deps: Deps = Depends(get_deps)):
        req = _owned_request(deps, request_id, user_id)
        body = {"status": req.status, "messages": channel.drain(user_id)}
        if req.status == DELIVERED:
            body["pdf_url"] = f"/chat/{request_id}/pdf?user_id={user_id}"
        return body

    @router.get("/chat/{request_id}/pdf")
    def get_pdf(request_id: str, user_id: str, deps: Deps = Depends(get_deps)):
        req = _owned_request(deps, request_id, user_id)
        if req.status != DELIVERED:
            raise HTTPException(404)
        return Response(deps.storage.load(request_id), media_type="application/pdf")

    return router
