"""Channel-agnostic entry point: consent -> parse -> clarify -> generate -> render -> deliver."""
from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from typing import Any

from app.channels.base import Channel
from app.core.generate import ContentRejected, UnsupportedRequest, generate_content
from app.core.parse import parse_request
from app.core.render import render_pdf, template_for
from app.core.schemas import ClarifyQuestion, InboundMessage, RequestSpec
from app.db import repo
from app.db.models import DELIVERED, FAILED, PENDING_REVIEW, REJECTED, Base, Request, hash_channel_user, make_engine, make_session_factory
from app.storage import Storage, get_storage

log = logging.getLogger(__name__)

CONSENT_VERSION = "v1"
CONSENT_PROMPT = (
    "Hei! Jeg lager utskriftsklare ark, quizer, spill og historier til barn på 1.–4. trinn. "
    "Jeg lagrer meldingene dine og hva du ber om, men aldri navn på barn. "
    "Svar «ja» hvis du godtar dette, så setter vi i gang."
)
CONSENT_ACCEPT = {"ja", "ja takk", "jeg godtar", "godtar", "godta", "ok", "yes"}
WELCOME = "Takk! Hva vil du at jeg skal lage? For eksempel «Lag et matteark med pluss for 2. trinn»."
WORKING = "Takk, jeg lager det nå. Det tar et lite øyeblikk."
DELIVERED_CAPTION = "Her er arket ditt! Skriv ut på A4."
APOLOGY = "Beklager, noe gikk galt, og jeg klarte ikke å lage arket. Prøv gjerne igjen om litt."
UNSUPPORTED = "Beklager, den typen matteoppgaver kan jeg ikke lage ennå. Prøv pluss, minus, gange eller dele."
PENDING_TTL_SECONDS = 30 * 60


@dataclass
class Deps:
    session_factory: Any
    storage: Storage


_deps: Deps | None = None
# user hash -> (text so far, monotonic time). Lost on restart; fine for the pilot.
_pending: dict[str, tuple[str, float]] = {}


def default_deps() -> Deps:
    engine = make_engine()
    if engine.url.get_backend_name() == "sqlite":
        Base.metadata.create_all(engine)  # other databases use alembic
    return Deps(make_session_factory(engine), get_storage())


def get_deps() -> Deps:
    global _deps
    if _deps is None:
        _deps = default_deps()
    return _deps


def _to(message: InboundMessage) -> str:
    return message.reply_ref or message.user_id


def handle_inbound(message: InboundMessage, channel: Channel, background: Any = None, deps: Deps | None = None) -> str | None:
    """Handle one inbound message. Returns the request id if a job was started."""
    deps = deps or get_deps()
    to = _to(message)
    key = hash_channel_user(message.channel, message.user_id)
    text = message.text.strip()

    with deps.session_factory() as session:
        user = repo.get_or_create_user(session, message.channel, message.user_id)
        if not user.consents:
            if text.lower().strip(" .!") in CONSENT_ACCEPT:
                repo.record_consent(session, user, CONSENT_VERSION)
                session.commit()
                channel.send_text(to, WELCOME)
            else:
                session.commit()
                channel.send_text(to, CONSENT_PROMPT)
            return None

        pending = _pending.pop(key, None)
        if pending and time.monotonic() - pending[1] <= PENDING_TTL_SECONDS:
            text = f"{pending[0]}\n{text}"

        result = parse_request(text, message.locale)
        if isinstance(result, ClarifyQuestion):
            _pending[key] = (text, time.monotonic())
            session.commit()
            channel.send_text(to, result.text)
            return None

        req = repo.create_request(session, user, result.model_dump_json(), reply_ref=to)
        session.commit()
        request_id = req.id

    channel.send_text(to, WORKING)
    if background is not None:
        background.add_task(process_request, request_id, channel, deps)
    else:
        process_request(request_id, channel, deps)
    return request_id


def _finish(deps: Deps, request_id: str, status: str) -> None:
    with deps.session_factory() as session:
        repo.update_status(session, request_id, status, clear_reply_ref=True)
        session.commit()


def process_request(request_id: str, channel: Channel, deps: Deps) -> None:
    """Generate and render. Delivers right away, or parks the request for review when REVIEW_MODE=on."""
    with deps.session_factory() as session:
        req = session.get(Request, request_id)
        spec = RequestSpec.model_validate_json(req.spec_json)
        to = req.reply_ref
    try:
        content = generate_content(spec)
        deps.storage.save(request_id, render_pdf(content, template_for(content)))
    except UnsupportedRequest:
        _finish(deps, request_id, REJECTED)
        channel.send_text(to, UNSUPPORTED)
        return
    except Exception as exc:  # noqa: BLE001 - any failure must end in an apology, not a silent drop
        log.exception("request %s failed: %s", request_id, type(exc).__name__)
        _finish(deps, request_id, FAILED)
        channel.send_text(to, APOLOGY)
        return

    if os.environ.get("REVIEW_MODE", "off") == "on":
        with deps.session_factory() as session:
            repo.update_status(session, request_id, PENDING_REVIEW)
            session.commit()
        return
    deliver_request(request_id, channel, deps)


def deliver_request(request_id: str, channel: Channel, deps: Deps) -> None:
    """Send the stored PDF to the user and mark the request delivered. Also used by admin approve."""
    with deps.session_factory() as session:
        to = session.get(Request, request_id).reply_ref
    pdf = deps.storage.load(request_id)
    channel.send_document(to, f"ark-{request_id[:8]}.pdf", pdf, DELIVERED_CAPTION)
    _finish(deps, request_id, DELIVERED)
