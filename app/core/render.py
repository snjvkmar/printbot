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


def template_for(content: Content) -> str:
    """Name of the template that renders this content type."""
    if isinstance(content, Quiz):
        return "quiz"
    if isinstance(content, Story):
        return "story"
    if isinstance(content, WordSearch):
        return "wordsearch"
    return "worksheet"


def render_pdf(content: Content, template_name: str) -> bytes:
    """Render `content` with templates/<template_name>.html and return PDF bytes."""
    template = _env.get_template(f"{template_name}.html")
    html = template.render(content=content, fonts_dir=FONTS_DIR.as_uri())
    return HTML(string=html, base_url=str(ROOT)).write_pdf()
