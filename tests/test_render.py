import io
from pathlib import Path

from pypdf import PdfReader

from app.core.render import render_pdf
from app.core.schemas import Worksheet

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
