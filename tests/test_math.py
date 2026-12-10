import re

import pytest

from app.generators.math import generate_math_worksheet

ITEM = re.compile(r"^(\d+) ([+−·:]) (\d+) =$")
OPS = ["addition", "subtraction", "multiplication", "division"]


def _check_item(item: str, answer: str) -> None:
    m = ITEM.match(item)
    assert m, f"unparseable item: {item!r}"
    a, sym, b = int(m.group(1)), m.group(2), int(m.group(3))
    if sym == "+":
        expected = a + b
    elif sym == "−":
        assert a >= b, f"negative result: {item}"
        expected = a - b
    elif sym == "·":
        expected = a * b
    else:
        assert b >= 2 and a % b == 0, f"inexact division: {item}"
        expected = a // b
    assert int(answer) == expected, f"{item} -> {answer}, expected {expected}"


@pytest.mark.parametrize("operation", OPS)
def test_answers_correct_across_200_seeds(operation):
    for seed in range(200):
        grade = 1 + seed % 7
        ws = generate_math_worksheet(operation, grade=grade, items=10, seed=seed)
        assert len(ws.items) == 10
        assert len(ws.answer_key) == 10
        for item, answer in zip(ws.items, ws.answer_key):
            _check_item(item, answer)


@pytest.mark.parametrize("operation", OPS)
def test_same_seed_same_worksheet(operation):
    a = generate_math_worksheet(operation, grade=3, items=12, seed=7)
    b = generate_math_worksheet(operation, grade=3, items=12, seed=7)
    c = generate_math_worksheet(operation, grade=3, items=12, seed=8)
    assert a == b
    assert a != c


def test_grade_2_addition_within_100_and_easy_first():
    for seed in range(50):
        ws = generate_math_worksheet("addition", grade=2, items=10, seed=seed)
        assert all(int(x) <= 100 for x in ws.answer_key)
        # problems with more carries never come before problems with fewer
        carries = []
        for item in ws.items:
            a, _, b = ITEM.match(item).groups()
            a, b = int(a), int(b)
            ones = (a % 10) + (b % 10) >= 10
            tens = ((a // 10) % 10) + ((b // 10) % 10) + ones >= 10
            carries.append(int(ones) + int(tens))
        assert carries == sorted(carries)


def test_items_are_unique_when_space_allows():
    ws = generate_math_worksheet("multiplication", grade=3, items=30, seed=1)
    assert len(set(ws.items)) == 30


def test_small_problem_space_allows_repeats():
    ws = generate_math_worksheet("multiplication", grade=1, items=30, seed=1)
    assert len(ws.items) == 30
    for item, answer in zip(ws.items, ws.answer_key):
        _check_item(item, answer)


def test_answer_key_can_be_omitted():
    ws = generate_math_worksheet("subtraction", grade=2, items=5, seed=3, with_answer_key=False)
    assert ws.answer_key == []


@pytest.mark.parametrize("language,expected", [("nb", "Pluss"), ("nn", "Pluss"), ("en", "Addition")])
def test_titles_by_language(language, expected):
    ws = generate_math_worksheet("addition", grade=2, seed=0, language=language)
    assert ws.title.startswith(expected)


def test_invalid_arguments_rejected():
    with pytest.raises(ValueError):
        generate_math_worksheet("addition", grade=0)
    with pytest.raises(ValueError):
        generate_math_worksheet("addition", grade=2, items=31)
