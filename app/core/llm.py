"""Thin Anthropic wrapper. Every LLM call in the app goes through generate_json().

LLM_MODEL        model name for live and record modes (required there).
LLM_FIXTURES     unset = live API; "replay" = read saved JSON, never call the API;
                 "record" = call the API and save the validated result.
Fixtures live in tests/fixtures/<key>.json. The key defaults to a hash of system+user;
callers may pass a readable, prompt-independent key so editing a prompt does not
invalidate saved fixtures.
"""
from __future__ import annotations

import contextlib
import contextvars
import hashlib
import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

ROOT = Path(__file__).resolve().parents[2]
FIXTURES_DIR = ROOT / "tests" / "fixtures"
MAX_TOKENS = 4096


class LLMError(RuntimeError):
    pass


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0


_usage: contextvars.ContextVar[Usage | None] = contextvars.ContextVar("llm_usage", default=None)


@contextlib.contextmanager
def track_usage():
    """Collect token usage of every live LLM call made inside the block (in this thread)."""
    usage = Usage()
    token = _usage.set(usage)
    try:
        yield usage
    finally:
        _usage.reset(token)


def record_usage(input_tokens: int, output_tokens: int) -> None:
    usage = _usage.get()
    if usage is not None:
        usage.input_tokens += input_tokens
        usage.output_tokens += output_tokens


def estimate_cost_cents(usage: Usage) -> int:
    """Rounded up to whole cents. Prices in USD per million tokens from LLM_PRICE_IN / LLM_PRICE_OUT
    (defaults 3 and 15); one price pair covers all models, so the cheap review model is overestimated."""
    price_in = float(os.environ.get("LLM_PRICE_IN", "3"))
    price_out = float(os.environ.get("LLM_PRICE_OUT", "15"))
    dollars = (usage.input_tokens * price_in + usage.output_tokens * price_out) / 1_000_000
    return math.ceil(round(dollars * 100, 6))


def fixtures_mode() -> str:
    mode = os.environ.get("LLM_FIXTURES", "").strip().lower()
    if mode not in ("", "replay", "record"):
        raise LLMError(f"LLM_FIXTURES must be unset, 'replay' or 'record', got {mode!r}")
    return mode


def fixture_path(system: str, user: str, key: str | None = None) -> Path:
    name = key or hashlib.sha256(f"{system}\n\x00\n{user}".encode()).hexdigest()[:16]
    return FIXTURES_DIR / f"{name}.json"


def _extract_json(text: str) -> str:
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object found in model output")
    return text[start : end + 1]


def _call_model(system: str, user: str, model_env: str = "LLM_MODEL") -> str:
    model = os.environ.get(model_env) or os.environ.get("LLM_MODEL")
    if not model:
        raise LLMError(f"{model_env} (or LLM_MODEL) is not set")
    import anthropic  # imported lazily so replay-only runs do not need the package

    client = anthropic.Anthropic()
    response = client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    record_usage(response.usage.input_tokens, response.usage.output_tokens)
    return "".join(block.text for block in response.content if block.type == "text")


def _ask_with_retry(system: str, user: str, model_class: type[T], model_env: str) -> T:
    prompt = user
    error: ValueError | None = None
    for _ in range(2):
        text = _call_model(system, prompt, model_env)
        try:
            return model_class.model_validate_json(_extract_json(text))
        except ValueError as exc:  # pydantic ValidationError is a ValueError
            error = exc
            prompt = (
                f"{user}\n\nYour previous answer was invalid ({str(exc)[:500]}). "
                "Return only the corrected JSON object."
            )
    raise LLMError(f"model output failed validation twice: {str(error)[:500]}") from error


def generate_json(
    system: str,
    user: str,
    model_class: type[T],
    *,
    key: str | None = None,
    model_env: str = "LLM_MODEL",
) -> T:
    """Return a validated `model_class` instance, retrying once if validation fails.

    `model_env` names the env var holding the model; it falls back to LLM_MODEL
    (for example LLM_MODEL_CHEAP for the review step).
    """
    mode = fixtures_mode()
    path = fixture_path(system, user, key)
    if mode == "replay":
        if not path.exists():
            raise LLMError(f"no replay fixture at {path}; record one with LLM_FIXTURES=record")
        return model_class.model_validate_json(path.read_text(encoding="utf-8"))
    result = _ask_with_retry(system, user, model_class, model_env)
    if mode == "record":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
    return result
