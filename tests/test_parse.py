from app.core import parse
from app.core.parse import parse_request
from app.core.schemas import ClarifyQuestion, ParsedRequest, RequestSpec


def test_complete_request():
    spec = parse_request("Lag et matteark med pluss for 2. trinn, 12 oppgaver")
    assert isinstance(spec, RequestSpec)
    assert (spec.type, spec.grade, spec.subject, spec.topic) == ("worksheet", 2, "matte", "pluss")
    assert spec.items == 12
    assert spec.language == "nb"
    assert spec.with_answer_key is True
    assert spec.flags == []


def test_vague_request_asks_for_topic():
    result = parse_request("Kan du lage noe gøy til barnet mitt?")
    assert isinstance(result, ClarifyQuestion)
    assert result.missing_field == "topic"
    assert result.text.endswith("?")


def test_english_request_maps_to_norwegian_spec():
    spec = parse_request("Please make a quiz about the solar system for grade 4", locale="en-US")
    assert isinstance(spec, RequestSpec)
    assert (spec.type, spec.grade, spec.subject, spec.topic) == ("quiz", 4, "naturfag", "solsystemet")
    assert spec.language == "nb"
    assert spec.items == 10  # default


def test_copyrighted_character_is_substituted():
    spec = parse_request("Lag et ordsøk med Paw Patrol for 1. trinn")
    assert isinstance(spec, RequestSpec)
    assert spec.type == "game"
    assert spec.flags == ["character_substituted"]
    assert "paw" not in f"{spec.topic} {spec.theme}".lower()


def test_missing_grade_asks_for_grade():
    result = parse_request("Lag en quiz om dyr")
    assert isinstance(result, ClarifyQuestion)
    assert result.missing_field == "grade"


def test_nynorsk_request():
    spec = parse_request("Lag ei forteljing om ein rev til 3. klasse på nynorsk")
    assert isinstance(spec, RequestSpec)
    assert (spec.type, spec.grade, spec.language) == ("story", 3, "nn")


def test_age_maps_to_grade():
    spec = parse_request("Lag matteoppgaver om gange til datteren min på 7 år")
    assert isinstance(spec, RequestSpec)
    assert (spec.grade, spec.topic) == (2, "gange")


def test_no_answer_key_requested():
    spec = parse_request("Lag et arbeidsark om bokstaven S for 1. trinn, uten fasit")
    assert isinstance(spec, RequestSpec)
    assert spec.with_answer_key is False


def test_clarifying_question_in_english():
    result = parse_request("Make something about dinosaurs", locale="en-US")
    assert isinstance(result, ClarifyQuestion)
    assert result.missing_field == "grade"
    assert "grade" in result.text.lower()


def test_grade_outside_range_falls_back_to_canned_question():
    result = parse_request("Lag en prøve om brøk for 9. klasse")
    assert isinstance(result, ClarifyQuestion)
    assert result.missing_field == "grade"
    assert result.text == "Hvilket trinn går barnet på (1–7)?"


def test_empty_message_asks_for_topic_without_calling_the_llm():
    result = parse_request("   ", locale="nn-NO")
    assert result == ClarifyQuestion(text="Kva skal oppgåvene handle om?", missing_field="topic")


def _stub_llm(monkeypatch, parsed: ParsedRequest):
    monkeypatch.setattr(parse, "generate_json", lambda *args, **kwargs: parsed)


def test_items_clamped_and_subject_falls_back_to_topic(monkeypatch):
    _stub_llm(monkeypatch, ParsedRequest(grade=3, topic="dyr", items=99))
    spec = parse_request("hva som helst")
    assert isinstance(spec, RequestSpec)
    assert (spec.items, spec.subject, spec.type) == (30, "dyr", "worksheet")


def test_llm_question_about_wrong_field_is_replaced_by_canned_question(monkeypatch):
    _stub_llm(monkeypatch, ParsedRequest(missing_field="grade", clarify_question="Hvilket trinn?"))
    result = parse_request("hva som helst")
    assert result == ClarifyQuestion(text="Hva skal oppgavene handle om?", missing_field="topic")
