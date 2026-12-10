import json

import pytest

from app.core import llm
from app.core.generate import (
    ContentRejected,
    UnsupportedRequest,
    detect_operation,
    fixture_key,
    generate_content,
)
from app.core.llm import LLMError
from app.core.schemas import Quiz, RequestSpec, Story, WordSearch, Worksheet


def make_spec(**overrides) -> RequestSpec:
    base = dict(type="quiz", grade=2, subject="naturfag", topic="dyr", language="nb", items=3)
    base.update(overrides)
    return RequestSpec(**base)


def test_quiz_uses_llm_fixture():
    quiz = generate_content(make_spec())
    assert isinstance(quiz, Quiz)
    assert len(quiz.questions) == 3


def test_story_uses_llm_fixture():
    story = generate_content(make_spec(type="story", subject="norsk", topic="reven og månen"))
    assert isinstance(story, Story)
    assert len(story.questions) == 3


def test_non_math_worksheet_uses_llm_fixture():
    spec = make_spec(type="worksheet", subject="norsk", topic="motsetninger", items=4)
    ws = generate_content(spec)
    assert isinstance(ws, Worksheet)
    assert len(ws.items) == len(ws.answer_key) == 4
    assert generate_content(spec.model_copy(update={"with_answer_key": False})).answer_key == []


def test_game_builds_word_search_in_code():
    spec = make_spec(type="game", items=6)
    puzzle = generate_content(spec, seed=1)
    assert isinstance(puzzle, WordSearch)
    assert puzzle.title == "Finn dyrene"
    assert puzzle.words == ["KATT", "HUND", "FISK", "HEST", "FUGL", "SAU"]
    assert {p.direction for p in puzzle.solution} <= {"E", "S"}  # grade 2: easy directions
    assert generate_content(spec, seed=1) == puzzle


def test_math_worksheet_needs_no_llm_fixture():
    spec = make_spec(type="worksheet", subject="matte", topic="addisjon opp til 100", items=8)
    ws = generate_content(spec, seed=3)  # no fixture exists; replay mode would raise
    assert ws.title.startswith("Pluss")
    assert len(ws.items) == len(ws.answer_key) == 8
    assert generate_content(spec, seed=3) == ws


def test_math_without_operation_is_unsupported():
    spec = make_spec(type="worksheet", subject="matte", topic="klokka")
    with pytest.raises(UnsupportedRequest):
        generate_content(spec)


def test_missing_replay_fixture_raises():
    with pytest.raises(LLMError, match="no replay fixture"):
        generate_content(make_spec(topic="noe helt ukjent"))


@pytest.mark.parametrize(
    "text,expected",
    [
        ("addisjon av tosifrede tall", "addition"),
        ("pluss og minus", "addition"),
        ("minus og pluss", "subtraction"),
        ("subtraction within 20", "subtraction"),
        ("gangetabellen", "multiplication"),
        ("gonger med 2 og 5", "multiplication"),
        ("divisjon", "division"),
        ("dele på 2", "division"),
        ("dyr i skogen", None),
    ],
)
def test_detect_operation(text, expected):
    assert detect_operation(text) == expected


def test_fixture_key_is_readable_and_stable():
    spec = make_spec(topic="reven og månen", subject="norsk", theme="Vinter")
    assert fixture_key("story", spec, 3) == "story-g2-norsk-reven-og-manen-nb-n3-vinter"


def _quiz_json(n_questions: int) -> str:
    question = {"question": "Hva sier katten?", "options": ["Voff", "Mjau"], "correct_index": 1}
    return json.dumps({"title": "Dyr", "questions": [question] * n_questions})


def test_invalid_content_is_regenerated_once(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "FIXTURES_DIR", tmp_path)
    spec = make_spec()  # quiz, 3 items
    key = fixture_key("quiz", spec, 3)
    (tmp_path / f"{key}.json").write_text(_quiz_json(2), encoding="utf-8")  # wrong count
    (tmp_path / f"{key}-retry.json").write_text(_quiz_json(3), encoding="utf-8")
    assert len(generate_content(spec).questions) == 3


def test_content_rejected_when_retry_also_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "FIXTURES_DIR", tmp_path)
    spec = make_spec()
    key = fixture_key("quiz", spec, 3)
    (tmp_path / f"{key}.json").write_text(_quiz_json(2), encoding="utf-8")
    (tmp_path / f"{key}-retry.json").write_text(_quiz_json(1), encoding="utf-8")
    with pytest.raises(ContentRejected) as error:
        generate_content(spec)
    assert any("expected 3 questions" in issue for issue in error.value.issues)
