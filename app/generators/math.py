"""Deterministic math worksheet generator. Answers are computed here, never by an LLM."""
from __future__ import annotations

import random
from typing import Literal

from app.core.schemas import Language, Worksheet

Operation = Literal["addition", "subtraction", "multiplication", "division"]

SYMBOLS = {"addition": "+", "subtraction": "−", "multiplication": "·", "division": ":"}

LABELS = {
    "nb": {"addition": "Pluss", "subtraction": "Minus", "multiplication": "Gange", "division": "Dele"},
    "nn": {"addition": "Pluss", "subtraction": "Minus", "multiplication": "Gonger", "division": "Dele"},
    "en": {
        "addition": "Addition",
        "subtraction": "Subtraction",
        "multiplication": "Multiplication",
        "division": "Division",
    },
}
GRADE_LABEL = {"nb": "{g}. trinn", "nn": "{g}. trinn", "en": "Grade {g}"}
INSTRUCTIONS = {
    "nb": "Regn ut oppgavene. Skriv svaret på streken.",
    "nn": "Rekn ut oppgåvene. Skriv svaret på streken.",
    "en": "Solve the problems. Write the answer on the line.",
}


def _digits(n: int) -> list[int]:
    return [int(c) for c in reversed(str(n))]


def _carries(a: int, b: int) -> int:
    """Number of digit positions that carry when adding a + b."""
    carry = count = 0
    for da, db in _pad(_digits(a), _digits(b)):
        total = da + db + carry
        carry = 1 if total >= 10 else 0
        count += carry
    return count


def _borrows(a: int, b: int) -> int:
    """Number of digit positions that borrow when subtracting a - b (a >= b)."""
    borrow = count = 0
    for da, db in _pad(_digits(a), _digits(b)):
        borrow = 1 if da - borrow < db else 0
        count += borrow
    return count


def _pad(x: list[int], y: list[int]) -> list[tuple[int, int]]:
    n = max(len(x), len(y))
    x = x + [0] * (n - len(x))
    y = y + [0] * (n - len(y))
    return list(zip(x, y))


def _draw_addition(rng: random.Random, grade: int) -> tuple[int, int]:
    lo, hi = {1: (1, 19), 2: (11, 89), 3: (100, 899)}.get(grade, (1000, 8999))
    limit = {1: 20, 2: 100, 3: 1000}.get(grade, 10000)
    while True:
        a, b = rng.randint(lo, hi), rng.randint(lo, hi)
        if a + b <= limit:
            return a, b


def _draw_subtraction(rng: random.Random, grade: int) -> tuple[int, int]:
    lo, hi = {1: (1, 20), 2: (11, 99), 3: (100, 999)}.get(grade, (1000, 9999))
    while True:
        a, b = rng.randint(lo, hi), rng.randint(lo, hi)
        if a > b:
            return a, b


def _draw_multiplication(rng: random.Random, grade: int) -> tuple[int, int]:
    if grade == 1:
        return rng.choice([2, 5, 10]), rng.randint(1, 5)
    if grade == 2:
        return rng.choice([2, 3, 4, 5, 10]), rng.randint(1, 10)
    if grade == 3:
        return rng.randint(2, 10), rng.randint(2, 10)
    return rng.randint(11, 99), rng.randint(2, 9)


def _draw_division(rng: random.Random, grade: int) -> tuple[int, int]:
    """Returns (dividend, divisor) with an exact integer quotient."""
    if grade <= 2:
        divisor, quotient = rng.choice([2, 5, 10]), rng.randint(1, 10)
    elif grade == 3:
        divisor, quotient = rng.randint(2, 10), rng.randint(2, 10)
    else:
        divisor, quotient = rng.randint(2, 9), rng.randint(11, 99)
    return divisor * quotient, divisor


def _difficulty(op: Operation, a: int, b: int) -> int:
    if op == "addition":
        return _carries(a, b)
    if op == "subtraction":
        return _borrows(a, b)
    return 0


def _answer(op: Operation, a: int, b: int) -> int:
    if op == "addition":
        return a + b
    if op == "subtraction":
        return a - b
    if op == "multiplication":
        return a * b
    return a // b


def generate_math_worksheet(
    operation: Operation,
    grade: int,
    items: int = 10,
    seed: int = 0,
    language: Language = "nb",
    with_answer_key: bool = True,
) -> Worksheet:
    """Build a worksheet; same arguments always give the same worksheet."""
    if not 1 <= grade <= 7:
        raise ValueError("grade must be between 1 and 7")
    if not 1 <= items <= 30:
        raise ValueError("items must be between 1 and 30")
    draw = {
        "addition": _draw_addition,
        "subtraction": _draw_subtraction,
        "multiplication": _draw_multiplication,
        "division": _draw_division,
    }[operation]
    rng = random.Random(f"{operation}:{grade}:{seed}")

    pairs: list[tuple[int, int]] = []
    seen: set[tuple[int, int]] = set()
    for _ in range(items * 50):
        if len(pairs) == items:
            break
        pair = draw(rng, grade)
        if pair not in seen:
            seen.add(pair)
            pairs.append(pair)
    while len(pairs) < items:  # small problem space: allow repeats
        pairs.append(rng.choice(pairs))

    # Easier problems first (fewer carries or borrows), stable otherwise.
    pairs.sort(key=lambda p: _difficulty(operation, *p))

    symbol = SYMBOLS[operation]
    title = f"{LABELS[language][operation]} – {GRADE_LABEL[language].format(g=grade)}"
    return Worksheet(
        title=title,
        instructions=INSTRUCTIONS[language],
        items=[f"{a} {symbol} {b} =" for a, b in pairs],
        answer_key=[str(_answer(operation, a, b)) for a, b in pairs] if with_answer_key else [],
    )
