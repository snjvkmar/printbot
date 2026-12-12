import re

import pytest

from app.core.i18n import LANGS, MESSAGES, detect_language, t, t_both


def test_every_message_exists_in_both_languages_with_same_placeholders():
    for key, texts in MESSAGES.items():
        assert set(texts) == set(LANGS), key
        fields = {lang: set(re.findall(r"{(\w+)}", text)) for lang, text in texts.items()}
        assert fields["nb"] == fields["en"], key


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Please make a quiz about the solar system for grade 4", "en"),
        ("Make an addition worksheet for grade 2", "en"),
        ("hello", "en"),
        ("yes", "en"),
        ("Lag et matteark med pluss for 2. trinn, 12 oppgaver", "nb"),
        ("hei", "nb"),
        ("ja", "nb"),
        ("Kan du lage noe gøy til barnet mitt?", "nb"),
        ("ok", None),
        ("3", None),
        ("2. trinn", "nb"),
    ],
)
def test_detect_language(text, expected):
    assert detect_language(text) == expected


def test_t_and_t_both():
    assert t("user_limit", "en", n=3) == "You have used today's 3 sheets. Please try again tomorrow!"
    assert t("welcome", "xx") == t("welcome", "nb")  # unknown language falls back to Norwegian
    assert t("apology", "nb") in t_both("apology") and t("apology", "en") in t_both("apology")
