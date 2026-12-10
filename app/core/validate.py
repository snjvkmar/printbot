"""Validate generated content before it is rendered: deterministic rules, a franchise
blocklist and an optional LLM review (age-appropriateness, spelling and grammar)."""
from __future__ import annotations

import hashlib
import re
from functools import lru_cache
from pathlib import Path

from app.core.llm import generate_json
from app.core.schemas import (
    Content,
    LLMReview,
    Quiz,
    RequestSpec,
    Story,
    ValidationResult,
    WordSearch,
    Worksheet,
)
from app.generators.wordsearch import word_at

ROOT = Path(__file__).resolve().parents[2]
BLOCKLIST_PATH = ROOT / "data" / "blocklist.txt"
REVIEW_PROMPT_PATH = ROOT / "prompts" / "review.md"

STORY_MAX_QUESTIONS = 6
MIN_WORDS = 3
OPTION_MAX_CHARS = 80
ITEM_MAX_CHARS = (120, 200, 300)  # grades 1-2, 3-4, 5-7
PARAGRAPH_MAX_CHARS = (250, 400, 600)


def _limit(grade: int, limits: tuple[int, int, int]) -> int:
    return limits[0] if grade <= 2 else limits[1] if grade <= 4 else limits[2]


def _fields(content: Content) -> list[tuple[str, str]]:
    """Every required text field with a label for error messages."""
    fields = [("title", content.title)]
    if isinstance(content, Worksheet):
        fields += [(f"item {i}", t) for i, t in enumerate(content.items, 1)]
        fields += [(f"answer {i}", t) for i, t in enumerate(content.answer_key, 1)]
    elif isinstance(content, Quiz):
        for i, q in enumerate(content.questions, 1):
            fields.append((f"question {i}", q.question))
            fields += [(f"question {i} option {j}", o) for j, o in enumerate(q.options, 1)]
    elif isinstance(content, Story):
        fields += [(f"paragraph {i}", t) for i, t in enumerate(content.paragraphs, 1)]
        fields += [(f"story question {i}", t) for i, t in enumerate(content.questions, 1)]
    elif isinstance(content, WordSearch):
        fields += [(f"word {i}", t) for i, t in enumerate(content.words, 1)]
    return fields


def _all_text(content: Content) -> str:
    extra = getattr(content, "instructions", "")
    return "\n".join([t for _, t in _fields(content)] + [extra])


def _check_counts(spec: RequestSpec, content: Content, issues: list[str]) -> None:
    if isinstance(content, Worksheet) and len(content.items) != spec.items:
        issues.append(f"expected {spec.items} items, got {len(content.items)}")
    elif isinstance(content, Quiz) and len(content.questions) != spec.items:
        issues.append(f"expected {spec.items} questions, got {len(content.questions)}")
    elif isinstance(content, Story):
        expected = min(spec.items, STORY_MAX_QUESTIONS)
        if len(content.questions) != expected:
            issues.append(f"expected {expected} story questions, got {len(content.questions)}")
    elif isinstance(content, WordSearch):
        if len(content.words) < MIN_WORDS:
            issues.append(f"expected at least {MIN_WORDS} words, got {len(content.words)}")
        for placement in content.solution:
            try:
                ok = word_at(content.grid, placement) == placement.word
            except IndexError:
                ok = False
            if not ok:
                issues.append(f"word {placement.word} is not where the solution says")


def _check_empty(content: Content, issues: list[str]) -> None:
    for label, text in _fields(content):
        if not text.strip():
            issues.append(f"{label} is empty")


def _check_answer_key(spec: RequestSpec, content: Content, issues: list[str]) -> None:
    if isinstance(content, Worksheet) and spec.with_answer_key and not content.answer_key:
        issues.append("answer key requested but missing")
    if isinstance(content, Quiz):
        for i, q in enumerate(content.questions, 1):
            if len({o.strip().lower() for o in q.options}) != len(q.options):
                issues.append(f"question {i} has duplicate options")


def _check_lengths(spec: RequestSpec, content: Content, issues: list[str]) -> None:
    item_max = _limit(spec.grade, ITEM_MAX_CHARS)
    paragraph_max = _limit(spec.grade, PARAGRAPH_MAX_CHARS)

    def too_long(label: str, text: str, maximum: int) -> None:
        if len(text) > maximum:
            issues.append(f"{label} is too long for grade {spec.grade} ({len(text)} > {maximum} characters)")

    if isinstance(content, Worksheet):
        for i, text in enumerate(content.items, 1):
            too_long(f"item {i}", text, item_max)
    elif isinstance(content, Quiz):
        for i, q in enumerate(content.questions, 1):
            too_long(f"question {i}", q.question, item_max)
            for j, option in enumerate(q.options, 1):
                too_long(f"question {i} option {j}", option, OPTION_MAX_CHARS)
    elif isinstance(content, Story):
        for i, text in enumerate(content.paragraphs, 1):
            too_long(f"paragraph {i}", text, paragraph_max)
        for i, text in enumerate(content.questions, 1):
            too_long(f"story question {i}", text, item_max)


@lru_cache(maxsize=1)
def _blocklist() -> list[tuple[str, re.Pattern[str]]]:
    terms = [t.strip() for t in BLOCKLIST_PATH.read_text(encoding="utf-8").splitlines() if t.strip()]
    return [(t, re.compile(rf"(?<!\w){re.escape(t)}(?!\w)", re.IGNORECASE)) for t in terms]


def _check_blocklist(content: Content, issues: list[str]) -> None:
    text = _all_text(content)
    for term, pattern in _blocklist():
        if pattern.search(text):
            issues.append(f"mentions a protected character or brand: {term}")


def review_key(content: Content) -> str:
    """Replay-fixture name for an LLM review of this exact content."""
    return "review-" + hashlib.sha256(content.model_dump_json().encode()).hexdigest()[:12]


def _llm_review(spec: RequestSpec, content: Content) -> list[str]:
    system = REVIEW_PROMPT_PATH.read_text(encoding="utf-8")
    user = f"grade: {spec.grade}\nlanguage: {spec.language}\ncontent:\n{content.model_dump_json()}"
    review = generate_json(system, user, LLMReview, key=review_key(content), model_env="LLM_MODEL_CHEAP")
    return [f"review: {issue}" for issue in review.issues]


def validate(spec: RequestSpec, content: Content, *, llm_check: bool = False) -> ValidationResult:
    """Run the deterministic rules and blocklist; the LLM review runs only if those pass."""
    issues: list[str] = []
    _check_counts(spec, content, issues)
    _check_empty(content, issues)
    _check_answer_key(spec, content, issues)
    _check_lengths(spec, content, issues)
    _check_blocklist(content, issues)
    if llm_check and not issues:
        issues += _llm_review(spec, content)
    return ValidationResult(ok=not issues, issues=issues)
