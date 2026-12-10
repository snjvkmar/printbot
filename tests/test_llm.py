import pytest

from app.core import llm
from app.core.llm import LLMError, generate_json
from app.core.schemas import Story

VALID = '{"title": "Reven", "paragraphs": ["Det var en gang en rev."], "questions": []}'


@pytest.fixture()
def fixtures_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "FIXTURES_DIR", tmp_path)
    return tmp_path


def _fail_if_called(*args, **kwargs):
    raise AssertionError("the model must not be called")


def test_replay_returns_validated_object(fixtures_dir, monkeypatch):
    (fixtures_dir / "k1.json").write_text(VALID, encoding="utf-8")
    monkeypatch.setattr(llm, "_call_model", _fail_if_called)
    story = generate_json("sys", "user", Story, key="k1")
    assert story.title == "Reven"


def test_replay_missing_fixture_raises(fixtures_dir, monkeypatch):
    monkeypatch.setattr(llm, "_call_model", _fail_if_called)
    with pytest.raises(LLMError, match="no replay fixture"):
        generate_json("sys", "user", Story, key="missing")


def test_default_key_is_hash_of_system_and_user(fixtures_dir):
    assert llm.fixture_path("a", "b") == llm.fixture_path("a", "b")
    assert llm.fixture_path("a", "b") != llm.fixture_path("a", "c")


def test_retries_once_then_succeeds(monkeypatch):
    monkeypatch.delenv("LLM_FIXTURES")
    prompts = []

    def fake(system, user, model_env="LLM_MODEL"):
        prompts.append(user)
        return "not json at all" if len(prompts) == 1 else f"```json\n{VALID}\n```"

    monkeypatch.setattr(llm, "_call_model", fake)
    story = generate_json("sys", "make a story", Story)
    assert story.title == "Reven"
    assert len(prompts) == 2
    assert "invalid" in prompts[1] and prompts[1].startswith("make a story")


def test_fails_after_second_invalid_answer(monkeypatch):
    monkeypatch.delenv("LLM_FIXTURES")
    calls = []
    monkeypatch.setattr(llm, "_call_model", lambda s, u, m: calls.append(u) or '{"title": ""}')
    with pytest.raises(LLMError, match="failed validation twice"):
        generate_json("sys", "user", Story)
    assert len(calls) == 2


def test_record_saves_fixture_that_replay_can_read(fixtures_dir, monkeypatch):
    monkeypatch.setenv("LLM_FIXTURES", "record")
    monkeypatch.setattr(llm, "_call_model", lambda s, u, m: VALID)
    recorded = generate_json("sys", "user", Story, key="rec")
    assert (fixtures_dir / "rec.json").exists()

    monkeypatch.setenv("LLM_FIXTURES", "replay")
    monkeypatch.setattr(llm, "_call_model", _fail_if_called)
    assert generate_json("sys", "user", Story, key="rec") == recorded


def test_invalid_mode_rejected(monkeypatch):
    monkeypatch.setenv("LLM_FIXTURES", "sometimes")
    with pytest.raises(LLMError):
        generate_json("sys", "user", Story)


def test_live_mode_requires_model_name(monkeypatch):
    monkeypatch.delenv("LLM_FIXTURES")
    monkeypatch.delenv("LLM_MODEL", raising=False)
    with pytest.raises(LLMError, match="LLM_MODEL"):
        generate_json("sys", "user", Story)
