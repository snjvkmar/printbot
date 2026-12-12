import io
from pathlib import Path

from pypdf import PdfReader

from app.core.render import render_pdf
from app.core.schemas import Quiz, Story, WordSearch, Worksheet

OUT = Path(__file__).resolve().parents[1] / "out"


def _sample() -> Worksheet:
    return Worksheet(
        title="Pluss til 20 – Æ Ø Å",
        instructions="Regn ut oppgavene. Skriv svaret på streken.",
        items=[f"{a} + {b} =" for a, b in [(3, 4), (8, 5), (12, 6), (9, 9), (7, 2), (10, 8)]],
        answer_key=["7", "13", "18", "18", "9", "18"],
    )


def test_render_worksheet_pdf():
    pdf = render_pdf(_sample(), "worksheet")
    assert pdf.startswith(b"%PDF")
    reader = PdfReader(io.BytesIO(pdf))
    assert len(reader.pages) in (1, 2)
    OUT.mkdir(exist_ok=True)
    (OUT / "sample_worksheet.pdf").write_bytes(pdf)


def _render(content, template, name) -> PdfReader:
    pdf = render_pdf(content, template)
    assert pdf.startswith(b"%PDF")
    OUT.mkdir(exist_ok=True)
    (OUT / f"sample_{name}.pdf").write_bytes(pdf)
    return PdfReader(io.BytesIO(pdf))


def test_render_quiz_pdf():
    quiz = Quiz(
        title="Dyrequiz",
        instructions="Sett ring rundt det riktige svaret.",
        questions=[
            {"question": "Hva sier katten?", "options": ["Voff", "Mjau", "Mø"], "correct_index": 1},
            {"question": "Hvilket dyr har lang snabel?", "options": ["Elefant", "Ku", "Hest", "Sau"], "correct_index": 0},
            {"question": "Hvor mange bein har en edderkopp?", "options": ["6", "8", "10"], "correct_index": 1},
            {"question": "Hvilket dyr bygger dammer?", "options": ["Bever", "Ulv", "Ørn"], "correct_index": 0},
        ],
    )
    reader = _render(quiz, "quiz", "quiz")
    assert len(reader.pages) == 2  # questions, then Fasit
    assert "Fasit" in reader.pages[-1].extract_text()


def test_render_story_pdf():
    story = Story(
        title="Reven og måneskinnet",
        paragraphs=[
            "Det var en gang en liten rev som bodde i en skog langt mot nord. Hver kveld gikk han ut for å se på månen.",
            "En natt var månen borte. Reven lette i trærne, på fjellet og nede ved elven, men fant bare mørke.",
            "Til slutt så han månen speile seg i vannet, og da visste han at den aldri hadde forlatt ham.",
        ],
        questions=["Hvor bodde reven?", "Hva lette reven etter?", "Hvor fant han månen til slutt?"],
    )
    reader = _render(story, "story", "story")
    assert len(reader.pages) in (1, 2)
    assert "Spørsmål" in "".join(page.extract_text() for page in reader.pages)


def test_render_wordsearch_pdf():
    grid = [
        list("KATTZPLO"),
        list("BMRVSOYE"),
        list("CHÆXFGJQ"),
        list("ØUPLRTVI"),
        list("WNBYKESM"),
        list("XDÅCOZRP"),
        list("LGFTVBHN"),
        list("SRØAKMEU"),
    ]
    puzzle = WordSearch(
        title="Finn dyrene",
        words=["KATT", "HUND"],
        grid=grid,
        solution=[
            {"word": "KATT", "row": 0, "col": 0, "direction": "E"},
            {"word": "HUND", "row": 2, "col": 1, "direction": "S"},
        ],
    )
    reader = _render(puzzle, "wordsearch", "wordsearch")
    assert len(reader.pages) == 2  # puzzle, then Fasit
    assert "Fasit" in reader.pages[-1].extract_text()


def test_english_labels_in_pdf():
    from app.core.schemas import QuizQuestion

    quiz = Quiz(title="Planets", instructions="", questions=[QuizQuestion(question="Which is red?", options=["Mars", "Venus"], correct_index=0)])
    pdf = render_pdf(quiz, "quiz", "en")
    text = " ".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)
    assert "Answer key" in text and "Circle the correct answer." in text and "Date:" in text
    assert "Fasit" in " ".join(p.extract_text() for p in PdfReader(io.BytesIO(render_pdf(quiz, "quiz"))).pages)
