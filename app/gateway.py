"""Channel-agnostic entry point: consent -> parse -> clarify -> generate -> render -> deliver."""
from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from typing import Any

from app.channels.base import Channel
from app.core.i18n import detect_language, t
from app.core.llm import estimate_cost_cents, track_usage
from app.core.generate import ContentRejected, UnsupportedRequest, generate_content
from app.core.parse import parse_request
from app.core.render import render_pdf, template_for
from app.core.schemas import ClarifyQuestion, InboundMessage, RequestSpec
from app.db import repo
from app.db.models import DELIVERED, PENDING, FAILED, PENDING_REVIEW, REJECTED, Base, Request, User, hash_channel_user, make_engine, make_session_factory
from app.storage import Storage, get_storage

log = logging.getLogger(__name__)

CONSENT_VERSION = "v1"
CONSENT_ACCEPT = {
    "ja", "ja takk", "jeg godtar", "godtar", "godta", "ok",
    "yes", "yes please", "i agree", "i accept", "agree",
}
DELETE_COMMANDS = {
    "slett data", "slett dataene mine", "slett alt",
    "delete data", "delete my data", "delete everything",
}
PRINTED_YES = {"ja", "ja takk", "yes", "yes please"}
PRINTED_NO = {"nei", "nei takk", "no", "no thanks"}


def consent_prompt(lang: str = "nb") -> str:
    """Consent text v1. Controller name and email come from env; the defaults are visible placeholders."""
    return t(
        "consent",
        lang,
        controller=os.environ.get("CONTROLLER_NAME", "[NAVN PÅ BEHANDLINGSANSVARLIG]"),
        email=os.environ.get("CONTROLLER_EMAIL", "[KONTAKT-E-POST]"),
    )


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


def _reply_lang(text: str, locale: str, stored: str | None = None) -> str:
    """Language of the chat reply: what the message clearly is, else the user's stored language
    (only once they have one), else the locale, else Norwegian."""
    detected = detect_language(text)
    if detected:
        return detected
    if stored in ("nb", "en"):
        return stored
    return "en" if locale.lower().startswith("en") else "nb"


def _parse_locale(message: InboundMessage, lang: str) -> str:
    """Locale handed to the parser: the message's own if it matches the reply language."""
    if message.locale.lower().startswith(lang):
        return message.locale
    return "en-US" if lang == "en" else "nb-NO"


def _user_lang(session, user_id: int) -> str:
    user = session.get(User, user_id)
    return user.language if user and user.language in ("nb", "en") else "nb"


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
        channel.send_text(to, t("not_allowed", _reply_lang(text, message.locale)))
        return None

    with deps.session_factory() as session:
        user = repo.get_or_create_user(session, message.channel, message.user_id)
        lang = _reply_lang(text, message.locale, user.language if user.consents else None)
        if detect_language(text) and user.language != lang:
            user.language = lang
        if word in DELETE_COMMANDS:
            request_ids = repo.delete_user_data(session, user)
            session.commit()
            _pending.pop(key, None)
            for request_id in request_ids:
                deps.storage.delete(request_id)
            channel.send_text(to, t("deleted", lang))
            return None
        if not user.consents:
            if word in CONSENT_ACCEPT:
                repo.record_consent(session, user, CONSENT_VERSION)
                session.commit()
                channel.send_text(to, t("welcome", lang))
            else:
                session.commit()
                channel.send_text(to, consent_prompt(lang))
            return None

        answer = _feedback_answer(word)
        if answer:
            unrated = repo.latest_unrated_request(session, user)
            if unrated is not None:
                repo.add_feedback(session, unrated.id, **answer)
                session.commit()
                channel.send_text(to, t("feedback_thanks", lang))
                return None

        pending = _pending.pop(key, None)
        if pending and time.monotonic() - pending[1] <= PENDING_TTL_SECONDS:
            text = f"{pending[0]}\n{text}"

        result = parse_request(text, _parse_locale(message, lang))
        if isinstance(result, ClarifyQuestion):
            _pending[key] = (text, time.monotonic())
            session.commit()
            channel.send_text(to, result.text)
            return None

        if repo.spend_today_cents(session) >= _int_env("DAILY_SPEND_CAP_CENTS", 500):
            session.commit()
            channel.send_text(to, t("spend_cap", lang))
            return None
        limit = _int_env("DAILY_LIMIT_PER_USER", 5)
        if repo.requests_today(session, user) >= limit:
            session.commit()
            channel.send_text(to, t("user_limit", lang, n=limit))
            return None

        req = repo.create_request(session, user, result.model_dump_json(), reply_ref=to)
        session.commit()
        request_id = req.id

    channel.send_text(to, t("working", lang))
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
        lang = _user_lang(session, req.user_id)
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
        deps.storage.save(request_id, render_pdf(content, template_for(content), spec.language))
    except UnsupportedRequest:
        _finish(deps, request_id, REJECTED)
        channel.send_text(to, t("unsupported", lang))
        return
    except Exception as exc:  # noqa: BLE001 - any failure must end in an apology, not a silent drop
        log.exception("request %s failed: %s", request_id, type(exc).__name__)
        _finish(deps, request_id, FAILED)
        channel.send_text(to, t("apology", lang))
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
        req = session.get(Request, request_id)
        to, lang = req.reply_ref, _user_lang(session, req.user_id)
    pdf = deps.storage.load(request_id)
    channel.send_document(to, f"{'sheet' if lang == 'en' else 'ark'}-{request_id[:8]}.pdf", pdf, t("delivered_caption", lang))
    _finish(deps, request_id, DELIVERED)
    channel.send_text(to, t("feedback_question", lang))
