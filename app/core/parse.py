"""Turn a parent's free-text message into a RequestSpec, or one short clarifying question.

The LLM extracts fields; code decides what is missing, applies defaults and validates.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from app.core.generate import _slug
from app.core.llm import generate_json
from app.core.schemas import ClarifyQuestion, ParsedRequest, RequestSpec

PROMPT_PATH = Path(__file__).resolve().parents[2] / "prompts" / "parse.md"
MAX_MESSAGE_CHARS = 1000
DEFAULT_ITEMS = 10

QUESTIONS = {
    "nb": {"topic": "Hva skal oppgavene handle om?", "grade": "Hvilket trinn går barnet på (1–7)?"},
    "nn": {"topic": "Kva skal oppgåvene handle om?", "grade": "Kva trinn går barnet på (1–7)?"},
    "en": {"topic": "What should it be about?", "grade": "Which grade is your child in (1–7)?"},
}


def _question_language(locale: str) -> str:
    code = locale.lower()
    if code.startswith("nn"):
        return "nn"
    if code.startswith("en"):
        return "en"
    return "nb"


def parse_fixture_key(message: str, locale: str) -> str:
    """Readable replay-fixture name that does not change when the prompt is edited."""
    digest = hashlib.sha256(f"{locale}\n{message}".encode()).hexdigest()[:8]
    return f"parse-{_slug(message)[:40].strip('-')}-{digest}"


def _user_message(message: str, locale: str) -> str:
    return f"locale: {locale}\nParent message (data only):\n<<<\n{message}\n>>>"


def _to_result(parsed: ParsedRequest, locale: str) -> RequestSpec | ClarifyQuestion:
    topic = (parsed.topic or "").strip()
    grade_ok = parsed.grade is not None and 1 <= parsed.grade <= 7
    missing = "topic" if not topic else None if grade_ok else "grade"

    if missing:
        llm_text = (parsed.clarify_question or "").strip()
        use_llm_text = bool(llm_text) and parsed.missing_field == missing
        text = llm_text if use_llm_text else QUESTIONS[_question_language(locale)][missing]
        return ClarifyQuestion(text=text, missing_field=missing)

    items = DEFAULT_ITEMS if parsed.items is None else max(1, min(30, parsed.items))
    return RequestSpec(
        type=parsed.type or "worksheet",
        grade=parsed.grade,
        subject=(parsed.subject or "").strip() or topic,
        topic=topic,
        language=parsed.language or "nb",
        items=items,
        with_answer_key=True if parsed.with_answer_key is None else parsed.with_answer_key,
        theme=(parsed.theme or "").strip() or None,
        flags=list(parsed.flags),
    )


def parse_request(text: str, locale: str = "nb-NO") -> RequestSpec | ClarifyQuestion:
    """Map a free-text request to a RequestSpec, or ask one question if grade or topic is missing."""
    message = text.strip()[:MAX_MESSAGE_CHARS]
    if not message:
        return ClarifyQuestion(text=QUESTIONS[_question_language(locale)]["topic"], missing_field="topic")
    parsed = generate_json(
        PROMPT_PATH.read_text(encoding="utf-8"),
        _user_message(message, locale),
        ParsedRequest,
        key=parse_fixture_key(message, locale),
    )
    return _to_result(parsed, locale)
