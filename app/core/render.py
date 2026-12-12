"""Render validated content models to print-ready A4 PDFs."""
from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from weasyprint import HTML

from app.core.schemas import Content, Quiz, Story, WordSearch

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES_DIR = ROOT / "templates"
FONTS_DIR = ROOT / "assets" / "fonts"

_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(["html"]),
)


LABELS = {
    "nb": {"name": "Navn", "date": "Dato", "answer_key": "Fasit", "questions": "Spørsmål",
           "pick_answer": "Sett ring rundt det riktige svaret.", "find_words": "Finn ordene i rutenettet og sett ring rundt dem."},
    "nn": {"name": "Namn", "date": "Dato", "answer_key": "Fasit", "questions": "Spørsmål",
           "pick_answer": "Set ring rundt det rette svaret.", "find_words": "Finn orda i rutenettet og set ring rundt dei."},
    "en": {"name": "Name", "date": "Date", "answer_key": "Answer key", "questions": "Questions",
           "pick_answer": "Circle the correct answer.", "find_words": "Find the words in the grid and circle them."},
}


def template_for(content: Content) -> str:
    """Name of the template that renders this content type."""
    if isinstance(content, Quiz):
        return "quiz"
    if isinstance(content, Story):
        return "story"
    if isinstance(content, WordSearch):
        return "wordsearch"
    return "worksheet"


def render_pdf(content: Content, template_name: str, language: str = "nb") -> bytes:
    """Render `content` with templates/<template_name>.html and return PDF bytes.
    `language` (nb, nn or en) picks the fixed labels such as Name, Date and Answer key."""
    template = _env.get_template(f"{template_name}.html")
    html = template.render(content=content, fonts_dir=FONTS_DIR.as_uri(), lang=language, L=LABELS.get(language, LABELS["nb"]))
    return HTML(string=html, base_url=str(ROOT)).write_pdf()
