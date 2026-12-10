import json

import pytest

from app.core import llm
from app.core.schemas import Quiz, RequestSpec, Story, WordSearch, Worksheet
from app.core.validate import review_key, validate


def make_spec(**overrides) -> RequestSpec:
    base = dict(type="worksheet", grade=2, subject="norsk", topic="ord", items=3)
    base.update(overrides)
    return RequestSpec(**base)


def make_worksheet(**overrides) -> Worksheet:
    base = dict(title="Ord", instructions="Skriv.", items=["a", "b", "c"], answer_key=["1", "2", "3"])
    base.update(overrides)
    return Worksheet(**base)


def make_quiz() -> Quiz:
    return Quiz(
        title="Dyr",
        questions=[{"question": "Hva sier katten?", "options": ["Voff", "Mjau"], "correct_index": 1}],
    )


def test_valid_content_passes():
    result = validate(make_spec(), make_worksheet())
    assert result.ok and result.issues == []


def test_rule_item_count_must_match_spec():
    result = validate(make_spec(items=5), make_worksheet())
    assert not result.ok
    assert any("expected 5 items, got 3" in issue for issue in result.issues)


def test_rule_quiz_question_count_must_match_spec():
    result = validate(make_spec(type="quiz", items=2), make_quiz())
    assert any("expected 2 questions" in issue for issue in result.issues)


def test_rule_story_question_count_is_capped_at_six():
    story = Story(title="Reven", paragraphs=["Det var en gang en rev."], questions=["Hvem?"] * 6)
    assert validate(make_spec(type="story", items=10), story).ok
    assert not validate(make_spec(type="story", items=3), story).ok


def test_rule_no_empty_fields():
    result = validate(make_spec(), make_worksheet(items=["a", "  ", "c"]))
    assert any("item 2 is empty" in issue for issue in result.issues)
    assert any("title is empty" in i for i in validate(make_spec(), make_worksheet(title="  ")).issues)


def test_rule_answer_key_present_when_requested():
    missing = validate(make_spec(), make_worksheet(answer_key=[]))
    assert any("answer key requested but missing" in issue for issue in missing.issues)
    assert validate(make_spec(with_answer_key=False), make_worksheet(answer_key=[])).ok


def test_rule_quiz_options_must_be_distinct():
    quiz = Quiz(
        title="Dyr",
        questions=[{"question": "Hva sier katten?", "options": ["Mjau", "mjau"], "correct_index": 0}],
    )
    assert any("duplicate options" in issue for issue in validate(make_spec(type="quiz", items=1), quiz).issues)


def test_rule_text_length_depends_on_grade():
    long_item = "x" * 150
    worksheet = make_worksheet(items=[long_item, "b", "c"])
    assert any("item 1 is too long for grade 2" in i for i in validate(make_spec(grade=2), worksheet).issues)
    assert validate(make_spec(grade=6), worksheet).ok


def test_rule_wordsearch_solution_must_match_grid():
    grid = [list("KATTZPLO")] + [list("ABCDEFGH")] * 7
    words = ["KATT", "HUND", "FISK"]
    good = WordSearch(
        title="Ord",
        words=words,
        grid=grid,
        solution=[{"word": "KATT", "row": 0, "col": 0, "direction": "E"}],
    )
    bad = WordSearch(
        title="Ord",
        words=words,
        grid=grid,
        solution=[{"word": "KATT", "row": 1, "col": 0, "direction": "E"}],
    )
    spec = make_spec(type="game")
    assert validate(spec, good).ok
    assert any("not where the solution says" in issue for issue in validate(spec, bad).issues)


def test_blocklist_catches_characters_and_brands():
    story = Story(title="Eventyr", paragraphs=["Pikachu møtte en rev."], questions=[])
    result = validate(make_spec(type="story", items=0 + 1), story)
    assert any("Pikachu" in issue for issue in result.issues)
    quiz = Quiz(
        title="Quiz",
        questions=[{"question": "Hvem er sterkest?", "options": ["Spider-Man", "En mus"], "correct_index": 1}],
    )
    assert any("Spider-Man" in i for i in validate(make_spec(type="quiz", items=1), quiz).issues)


def test_blocklist_matches_whole_words_only():
    story = Story(title="Eventyr", paragraphs=["Mariner og marionetter danset."], questions=["Hvem?"])
    assert validate(make_spec(type="story", items=1), story).ok


@pytest.fixture()
def fixtures_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "FIXTURES_DIR", tmp_path)
    return tmp_path


def test_llm_review_issues_fail_validation(fixtures_dir):
    quiz = make_quiz()
    (fixtures_dir / f"{review_key(quiz)}.json").write_text(
        json.dumps({"issues": ["Spørsmål 1 har en skrivefeil."]}), encoding="utf-8"
    )
    result = validate(make_spec(type="quiz", items=1), quiz, llm_check=True)
    assert not result.ok
    assert result.issues == ["review: Spørsmål 1 har en skrivefeil."]


def test_llm_review_without_issues_passes(fixtures_dir):
    quiz = make_quiz()
    (fixtures_dir / f"{review_key(quiz)}.json").write_text('{"issues": []}', encoding="utf-8")
    assert validate(make_spec(type="quiz", items=1), quiz, llm_check=True).ok


def test_llm_review_is_skipped_unless_requested_and_when_rules_already_fail(fixtures_dir):
    quiz = make_quiz()  # no review fixture exists: calling the LLM would raise
    assert validate(make_spec(type="quiz", items=1), quiz).ok
    result = validate(make_spec(type="quiz", items=2), quiz, llm_check=True)
    assert not result.ok and all(not i.startswith("review:") for i in result.issues)
