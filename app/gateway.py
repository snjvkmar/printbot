"""Channel-agnostic entry point: consent -> parse -> clarify -> generate -> render -> deliver."""
from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from typing import Any

from app.channels.base import Channel
from app.core.llm import estimate_cost_cents, track_usage
from app.core.generate import ContentRejected, UnsupportedRequest, generate_content
from app.core.parse import parse_request
from app.core.render import render_pdf, template_for
from app.core.schemas import ClarifyQuestion, InboundMessage, RequestSpec
from app.db import repo
from app.db.models import DELIVERED, PENDING, FAILED, PENDING_REVIEW, REJECTED, Base, Request, hash_channel_user, make_engine, make_session_factory
from app.storage import Storage, get_storage

log = logging.getLogger(__name__)

CONSENT_VERSION = "v1"
CONSENT_ACCEPT = {"ja", "ja takk", "jeg godtar", "godtar", "godta", "ok", "yes"}
DELETE_COMMANDS = {"slett data", "slett dataene mine", "slett alt"}
PRINTED_YES = {"ja", "ja takk", "yes"}
PRINTED_NO = {"nei", "nei takk", "no"}


def consent_prompt() -> str:
    """Consent text v1. Controller name and email come from env; the defaults are visible placeholders."""
    controller = os.environ.get("CONTROLLER_NAME", "[NAVN PÅ BEHANDLINGSANSVARLIG]")
    email = os.environ.get("CONTROLLER_EMAIL", "[KONTAKT-E-POST]")
    return (
        "Hei! Jeg er en robot som lager utskriftsklare ark, quizer, spill og historier til barn på 1.–4. trinn. "
        f"Behandlingsansvarlig er {controller} ({email}). "
        "Jeg lagrer meldingene dine, hva du ber om og tilbakemeldingene dine. "
        "Skriv aldri navn på barnet, for det trenger jeg ikke. "
        "Dataene brukes bare til å lage arkene og forbedre tjenesten. "
        "Du kan når som helst skrive «slett data», så sletter jeg alt jeg har om deg. "
        "Svar «ja» hvis du godtar dette."
    )


WELCOME = "Takk! Hva vil du at jeg skal lage? For eksempel «Lag et matteark med pluss for 2. trinn»."
WORKING = "Takk, jeg lager det nå. Det tar et lite øyeblikk."
DELIVERED_CAPTION = "Her er arket ditt! Skriv ut på A4."
FEEDBACK_QUESTION = "Skrev du ut arket? Svar «ja» eller «nei», eller send et tall fra 1 til 5 for hvor fornøyd du er."
FEEDBACK_THANKS = "Takk for tilbakemeldingen!"
DELETED = "Ferdig! Jeg har slettet alt jeg hadde om deg. Skriv til meg igjen hvis du vil lage flere ark."
APOLOGY = "Beklager, noe gikk galt, og jeg klarte ikke å lage arket. Prøv gjerne igjen om litt."
UNSUPPORTED = "Beklager, den typen matteoppgaver kan jeg ikke lage ennå. Prøv pluss, minus, gange eller dele."
NOT_ALLOWED = "Tjenesten er foreløpig bare åpen for pilotbrukere. Takk for interessen!"
USER_LIMIT = "Du har brukt dagens {n} ark. Prøv igjen i morgen!"
SPEND_CAP = "Tjenesten hviler til i morgen. Prøv igjen da!"
PENDING_TTL_SECONDS = 30 * 60


@dataclass
class Deps:
    session_factory: Any
    storage: Storage


_deps: Deps | None = None
# channel name -> adapter, so background work (admin approve) can reply on the original channel
CHANNELS: dict[str, Channel] = {}


def register_channel(name: str, channel: Channel) -> None:
    CHANNELS[name] = channel

# user hash -> (text so far, monotonic time). Lost on restart; fine for the pilot.
_pending: dict[str, tuple[str, float]] = {}


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _allowed(channel: str, raw_id: str) -> bool:
    """PILOT_ALLOWLIST: comma-separated user hashes (see scripts/hash_user.py). Empty means open."""
    allow = {h.strip() for h in os.environ.get("PILOT_ALLOWLIST", "").split(",") if h.strip()}
    return not allow or hash_channel_user(channel, raw_id) in allow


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


def _feedback_answer(word: str) -> dict | None:
    if word in PRINTED_YES:
        return {"printed": True}
    if word in PRINTED_NO:
        return {"printed": False}
    if word in {"1", "2", "3", "4", "5"}:
        return {"rating": int(word)}
    return None


def _to(message: InboundMessage) -> str:
    return message.reply_ref or message.user_id


def handle_inbound(message: InboundMessage, channel: Channel, background: Any = None, deps: Deps | None = None) -> str | None:
    """Handle one inbound message. Returns the request id if a job was started."""
    deps = deps or get_deps()
    to = _to(message)
    key = hash_channel_user(message.channel, message.user_id)
    text = message.text.strip()

    word = text.lower().strip(" .!")

    if not _allowed(message.channel, message.user_id):
        channel.send_text(to, NOT_ALLOWED)
        return None

    with deps.session_factory() as session:
        user = repo.get_or_create_user(session, message.channel, message.user_id)
        if word in DELETE_COMMANDS:
            request_ids = repo.delete_user_data(session, user)
            session.commit()
            _pending.pop(key, None)
            for request_id in request_ids:
                deps.storage.delete(request_id)
            channel.send_text(to, DELETED)
            return None
        if not user.consents:
            if word in CONSENT_ACCEPT:
                repo.record_consent(session, user, CONSENT_VERSION)
                session.commit()
                channel.send_text(to, WELCOME)
            else:
                session.commit()
                channel.send_text(to, consent_prompt())
            return None

        answer = _feedback_answer(word)
        if answer:
            unrated = repo.latest_unrated_request(session, user)
            if unrated is not None:
                repo.add_feedback(session, unrated.id, **answer)
                session.commit()
                channel.send_text(to, FEEDBACK_THANKS)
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

        if repo.spend_today_cents(session) >= _int_env("DAILY_SPEND_CAP_CENTS", 500):
            session.commit()
            channel.send_text(to, SPEND_CAP)
            return None
        limit = _int_env("DAILY_LIMIT_PER_USER", 5)
        if repo.requests_today(session, user) >= limit:
            session.commit()
            channel.send_text(to, USER_LIMIT.format(n=limit))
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
        with track_usage() as usage:
            try:
                content = generate_content(spec)
            finally:
                cents = estimate_cost_cents(usage)
                log.info("request %s tokens in=%d out=%d cost_cents=%d", request_id, usage.input_tokens, usage.output_tokens, cents)
                with deps.session_factory() as session:
                    repo.update_status(session, request_id, PENDING, cost_cents=cents)
                    session.commit()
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
    channel.send_text(to, FEEDBACK_QUESTION)
