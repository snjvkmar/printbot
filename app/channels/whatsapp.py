"""WhatsApp Cloud API adapter: webhook in, messages out. No business logic here.

Env: WHATSAPP_TOKEN, WHATSAPP_PHONE_NUMBER_ID, WHATSAPP_APP_SECRET, WHATSAPP_VERIFY_TOKEN
(optional WHATSAPP_API_VERSION, default v21.0)."""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import time
from typing import Callable

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request as HttpRequest
from fastapi.responses import PlainTextResponse

from app.core.i18n import t_both
from app.core.schemas import InboundMessage
from app.db import repo
from app.gateway import Deps, get_deps, handle_inbound

log = logging.getLogger(__name__)

GRAPH_URL = "https://graph.facebook.com"
SERVICE_WINDOW_SECONDS = 24 * 60 * 60


class WhatsAppChannel:
    def __init__(
        self,
        token: str,
        phone_number_id: str,
        app_secret: str,
        verify_token: str,
        *,
        api_version: str = "v21.0",
        http: httpx.Client | None = None,
        clock: Callable[[], float] = time.time,
    ):
        self.token, self.phone_number_id = token, phone_number_id
        self.app_secret, self.verify_token = app_secret, verify_token
        self.base = f"{GRAPH_URL}/{api_version}/{phone_number_id}"
        self.http = http or httpx.Client(timeout=30)
        self.clock = clock
        # wa_id -> time of the user's last message. In memory: after a restart the window is
        # unknown, and unknown is treated as open (Meta rejects a closed-window send anyway).
        self._last_inbound: dict[str, float] = {}

    @classmethod
    def from_env(cls) -> "WhatsAppChannel | None":
        names = ("WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN")
        values = [os.environ.get(n) for n in names]
        if not all(values):
            missing = [n for n, v in zip(names, values) if not v]
            if len(missing) < len(names):
                log.warning("WhatsApp channel disabled: these variables are missing or empty: %s", ", ".join(missing))
            return None
        return cls(*values, api_version=os.environ.get("WHATSAPP_API_VERSION", "v21.0"))

    # --- inbound helpers -------------------------------------------------
    def signature_ok(self, body: bytes, header: str | None) -> bool:
        if not header or not header.startswith("sha256="):
            return False
        expected = hmac.new(self.app_secret.encode(), body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, header.removeprefix("sha256="))

    def note_inbound(self, wa_id: str, timestamp: float) -> None:
        self._last_inbound[wa_id] = timestamp

    def window_open(self, to: str) -> bool:
        last = self._last_inbound.get(to)
        return last is None or self.clock() - last < SERVICE_WINDOW_SECONDS

    # --- outbound --------------------------------------------------------
    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}

    def _post_message(self, payload: dict) -> None:
        resp = self.http.post(f"{self.base}/messages", headers=self._headers(), json={"messaging_product": "whatsapp", **payload})
        resp.raise_for_status()

    def send_text(self, to: str, text: str) -> None:
        if not self.window_open(to):
            log.warning("whatsapp: 24h service window closed, text not sent")
            return
        self._post_message({"to": to, "type": "text", "text": {"body": text}})

    def send_document(self, to: str, filename: str, data: bytes, caption: str = "") -> None:
        if not self.window_open(to):
            log.warning("whatsapp: 24h service window closed, document not sent")
            return
        upload = self.http.post(
            f"{self.base}/media",
            headers=self._headers(),
            data={"messaging_product": "whatsapp", "type": "application/pdf"},
            files={"file": (filename, data, "application/pdf")},
        )
        upload.raise_for_status()
        document = {"id": upload.json()["id"], "filename": filename}
        if caption:
            document["caption"] = caption
        self._post_message({"to": to, "type": "document", "document": document})


def parse_webhook(payload: dict) -> list[dict]:
    """Flatten a webhook payload into message dicts (id, from, type, text, timestamp). Statuses are ignored."""
    out = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            for msg in change.get("value", {}).get("messages", []):
                out.append(
                    {
                        "id": msg.get("id", ""),
                        "from": msg.get("from", ""),
                        "type": msg.get("type", ""),
                        "text": (msg.get("text") or {}).get("body", ""),
                        "timestamp": float(msg.get("timestamp") or 0) or None,
                    }
                )
    return out


def _handle(msg: InboundMessage, channel: WhatsAppChannel, deps: Deps) -> None:
    try:
        handle_inbound(msg, channel, None, deps)
    except Exception:  # noqa: BLE001 - the parent must get an answer, and Meta must still get a 200
        log.exception("whatsapp: handling failed")
        try:
            channel.send_text(msg.reply_ref or msg.user_id, t_both("apology"))
        except Exception:  # noqa: BLE001
            log.exception("whatsapp: apology failed")


def create_router(channel: WhatsAppChannel) -> APIRouter:
    router = APIRouter()

    @router.get("/webhooks/whatsapp")
    def verify(request: HttpRequest):
        q = request.query_params
        if q.get("hub.mode") == "subscribe" and hmac.compare_digest(q.get("hub.verify_token", ""), channel.verify_token):
            return PlainTextResponse(q.get("hub.challenge", ""))
        raise HTTPException(403)

    @router.post("/webhooks/whatsapp")
    async def receive(request: HttpRequest, background: BackgroundTasks, deps: Deps = Depends(get_deps)):
        body = await request.body()
        if not channel.signature_ok(body, request.headers.get("X-Hub-Signature-256")):
            raise HTTPException(403)
        try:
            payload = await request.json()
        except ValueError:
            raise HTTPException(400) from None
        for m in parse_webhook(payload):
            if not m["id"] or not m["from"]:
                continue
            with deps.session_factory() as session:
                is_new = repo.mark_message_seen(session, m["id"])
                session.commit()
            if not is_new:
                continue
            channel.note_inbound(m["from"], m["timestamp"] or channel.clock())
            if m["type"] != "text":
                background.add_task(channel.send_text, m["from"], t_both("text_only"))
                continue
            inbound = InboundMessage(user_id=m["from"], channel="whatsapp", text=m["text"], reply_ref=m["from"])
            background.add_task(_handle, inbound, channel, deps)
        return {"ok": True}

    return router
