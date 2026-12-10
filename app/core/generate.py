"""Turn a RequestSpec into content. Anything with a right answer is computed in code;
the LLM only supplies text (quiz, story, non-math worksheets) and word lists.
Every result is validated; on failure the content is regenerated once with the issues as feedback."""
from __future__ import annotations

import os
import re
import secrets
from pathlib import Path

from app.core.llm import generate_json
from app.core.schemas import Content, Quiz, RequestSpec, Story, WordList, WordSearch, Worksheet
from app.core.validate import validate
from app.generators.math import Operation, generate_math_worksheet
from app.generators.wordsearch import directions_for_grade, generate_wordsearch, normalize_word

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"

MATH_SUBJECTS = {"math", "maths", "mathematics", "matte", "matematikk", "regning"}
OPERATION_PATTERNS: dict[Operation, str] = {
    "addition": r"addisjon|addition|pluss|\bplus\b|legge sammen|legg sammen",
    "subtraction": r"subtraksjon|subtraction|minus|trekke fra|trekk fra",
    "multiplication": r"multiplikasjon|multiplication|gangetabell|gange|gonger|multiply",
    "division": r"divisjon|division|\bdele\b|\bdeling|dele(?:oppgave|tabell)|dividere|divide",
}
MAX_WORD_LENGTH = 12
_TRANSLIT = str.maketrans({"æ": "ae", "ø": "o", "å": "a"})


class UnsupportedRequest(ValueError):
    pass


class ContentRejected(Exception):
    """Content still failed validation after one regeneration."""

    def __init__(self, issues: list[str]):
        super().__init__("; ".join(issues))
        self.issues = issues


def detect_operation(text: str) -> Operation | None:
    """Earliest-mentioned arithmetic operation in free text (nb, nn or en), if any."""
    text = text.lower()
    best: tuple[int, Operation] | None = None
    for operation, pattern in OPERATION_PATTERNS.items():
        match = re.search(pattern, text)
        if match and (best is None or match.start() < best[0]):
            best = (match.start(), operation)
    return best[1] if best else None


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower().translate(_TRANSLIT)).strip("-")


def fixture_key(kind: str, spec: RequestSpec, items: int) -> str:
    """Readable replay-fixture name that does not change when a prompt is edited."""
    parts = [kind, f"g{spec.grade}", _slug(spec.subject), _slug(spec.topic), spec.language, f"n{items}"]
    if spec.theme:
        parts.append(_slug(spec.theme))
    return "-".join(parts)


def _user_message(spec: RequestSpec, items: int) -> str:
    lines = [
        f"type: {spec.type}",
        f"grade: {spec.grade}",
        f"subject: {spec.subject}",
        f"topic: {spec.topic}",
        f"language: {spec.language}",
        f"items: {items}",
    ]
    if spec.theme:
        lines.append(f"theme: {spec.theme}")
    return "Create content for this request.\n" + "\n".join(lines)


def _ask(kind: str, spec: RequestSpec, model_class, items: int, feedback: list[str] | None = None):
    system = (PROMPTS_DIR / f"{kind}.md").read_text(encoding="utf-8")
    user = _user_message(spec, items)
    key = fixture_key(kind, spec, items)
    if feedback:
        user += "\n\nThe previous attempt had these problems. Fix them:\n" + "\n".join(f"- {i}" for i in feedback)
        key += "-retry"
    return generate_json(system, user, model_class, key=key)


def _word_search(spec: RequestSpec, seed: int, feedback: list[str] | None) -> WordSearch:
    wanted = min(max(spec.items, 4), 12)
    word_list: WordList = _ask("wordlist", spec, WordList, wanted, feedback)
    words: list[str] = []
    for raw in word_list.words:
        try:
            word = normalize_word(raw)
        except ValueError:
            continue
        if len(word) <= MAX_WORD_LENGTH:
            words.append(word)
    words = list(dict.fromkeys(words))
    if len(words) < 3:
        raise UnsupportedRequest("the word list had fewer than 3 usable words")
    return generate_wordsearch(
        words, title=word_list.title, seed=seed, directions=directions_for_grade(spec.grade)
    )


def _is_math_worksheet(spec: RequestSpec) -> bool:
    return spec.type == "worksheet" and detect_operation(f"{spec.topic} {spec.subject}") is not None


def _build(spec: RequestSpec, seed: int, feedback: list[str] | None) -> Content:
    if spec.type == "worksheet":
        operation = detect_operation(f"{spec.topic} {spec.subject}")
        if operation:
            return generate_math_worksheet(
                operation, spec.grade, spec.items, seed, spec.language, spec.with_answer_key
            )
        if spec.subject.strip().lower() in MATH_SUBJECTS:
            raise UnsupportedRequest(
                "math worksheet without a recognised operation (addition, subtraction, "
                "multiplication or division)"
            )
        worksheet: Worksheet = _ask("worksheet", spec, Worksheet, spec.items, feedback)
        if not spec.with_answer_key:
            worksheet = worksheet.model_copy(update={"answer_key": []})
        return worksheet
    if spec.type == "quiz":
        return _ask("quiz", spec, Quiz, spec.items, feedback)
    if spec.type == "story":
        return _ask("story", spec, Story, min(spec.items, 6), feedback)
    return _word_search(spec, seed, feedback)  # type == "game"


def _llm_written(spec: RequestSpec) -> bool:
    """Quiz, story and non-math worksheet text comes from the LLM and is worth reviewing."""
    return spec.type in ("quiz", "story") or (spec.type == "worksheet" and not _is_math_worksheet(spec))


def review_enabled() -> bool:
    return os.environ.get("LLM_REVIEW", "off").strip().lower() == "on"


def generate_content(spec: RequestSpec, seed: int | None = None, *, review: bool | None = None) -> Content:
    """Build validated content for `spec`.

    `seed` makes code-generated parts reproducible. `review` turns the LLM review on or off
    (default: env LLM_REVIEW=on). Raises ContentRejected if content still fails after one retry.
    """
    if seed is None:
        seed = secrets.randbelow(2**32)
    llm_check = (review_enabled() if review is None else review) and _llm_written(spec)

    issues: list[str] = []
    for attempt in range(2):
        content = _build(spec, seed + attempt, issues or None)
        result = validate(spec, content, llm_check=llm_check)
        if result.ok:
            return content
        issues = result.issues
    raise ContentRejected(issues)
