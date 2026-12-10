import pytest
from pydantic import ValidationError

from app.core.schemas import (
    InboundMessage,
    OutboundMessage,
    Quiz,
    RequestSpec,
    Story,
    WordList,
    WordSearch,
    Worksheet,
)


def test_request_spec_valid_defaults():
    spec = RequestSpec(type="worksheet", grade=2, subject="math", topic="addition to 20")
    assert spec.language == "nb"
    assert spec.items == 10
    assert spec.with_answer_key is True
    assert spec.flags == []


def test_request_spec_invalid_grade_and_type():
    with pytest.raises(ValidationError):
        RequestSpec(type="worksheet", grade=9, subject="math", topic="x")
    with pytest.raises(ValidationError):
        RequestSpec(type="poster", grade=2, subject="math", topic="x")


def test_worksheet_valid():
    ws = Worksheet(title="Pluss", items=["1 + 1 =", "2 + 2 ="], answer_key=["2", "4"])
    assert len(ws.items) == 2


def test_worksheet_answer_key_length_mismatch():
    with pytest.raises(ValidationError):
        Worksheet(title="Pluss", items=["1 + 1 ="], answer_key=["2", "3"])


def test_quiz_valid():
    quiz = Quiz(
        title="Dyr",
        questions=[{"question": "Hva sier katten?", "options": ["Mjau", "Voff"], "correct_index": 0}],
    )
    assert quiz.questions[0].correct_index == 0


def test_quiz_correct_index_out_of_range():
    with pytest.raises(ValidationError):
        Quiz(
            title="Dyr",
            questions=[{"question": "?", "options": ["a", "b"], "correct_index": 2}],
        )


def test_story_valid():
    story = Story(title="Reven", paragraphs=["Det var en gang en rev."], questions=["Hvem var reven?"])
    assert story.paragraphs


def test_story_requires_paragraphs():
    with pytest.raises(ValidationError):
        Story(title="Reven", paragraphs=[])


def test_wordsearch_valid():
    ws = WordSearch(
        title="Ord",
        words=["KAT"],
        grid=[["K", "A", "T"], ["X", "Y", "Z"]],
        solution=[{"word": "KAT", "row": 0, "col": 0, "direction": "E"}],
    )
    assert ws.solution[0].direction == "E"


def test_wordsearch_ragged_grid_rejected():
    with pytest.raises(ValidationError):
        WordSearch(title="Ord", words=["KAT"], grid=[["K", "A", "T"], ["X", "Y"]])


def test_inbound_message_valid():
    msg = InboundMessage(user_id="u_1", channel="whatsapp", text="Lag matteark")
    assert msg.locale == "nb-NO"
    assert msg.attachments == []


def test_inbound_message_invalid_channel():
    with pytest.raises(ValidationError):
        InboundMessage(user_id="u_1", channel="carrier-pigeon", text="hei")


def test_outbound_message_valid():
    msg = OutboundMessage(
        user_id="u_1",
        channel="webchat",
        text="Her er arket ditt",
        attachments=[{"filename": "ark.pdf", "path": "out/ark.pdf"}],
    )
    assert msg.attachments[0].content_type == "application/pdf"


def test_outbound_message_rejects_unknown_field():
    with pytest.raises(ValidationError):
        OutboundMessage(user_id="u_1", channel="webchat", child_name="Ola")


def test_wordlist_valid():
    assert WordList(title="Finn dyrene", words=["katt", "hund", "fisk"]).title == "Finn dyrene"


def test_wordlist_too_short_rejected():
    with pytest.raises(ValidationError):
        WordList(title="Finn dyrene", words=["katt"])
