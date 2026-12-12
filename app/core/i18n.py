"""Bot reply texts in Norwegian bokmål (nb) and English (en), plus a small language detector.

Replies follow the language the parent writes in. Printed content has its own language
(RequestSpec.language); this module is only for chat replies."""
from __future__ import annotations

import re

LANGS = ("nb", "en")

MESSAGES: dict[str, dict[str, str]] = {
    "consent": {
        "nb": (
            "Hei! Jeg er en robot som lager utskriftsklare ark, quizer, spill og historier til barn på 1.–4. trinn. "
            "Behandlingsansvarlig er {controller} ({email}). "
            "Jeg lagrer meldingene dine, hva du ber om og tilbakemeldingene dine. "
            "Skriv aldri navn på barnet, for det trenger jeg ikke. "
            "Dataene brukes bare til å lage arkene og forbedre tjenesten. "
            "Du kan når som helst skrive «slett data», så sletter jeg alt jeg har om deg. "
            "Svar «ja» hvis du godtar dette."
        ),
        "en": (
            "Hi! I'm a bot that makes print-ready worksheets, quizzes, games and stories for children in grades 1–4. "
            "The data controller is {controller} ({email}). "
            "I store your messages, what you ask for and your feedback. "
            "Please never write a child's name, I don't need it. "
            "The data is only used to make the sheets and improve the service. "
            "You can write \"delete data\" at any time and I will delete everything I have about you. "
            "Reply \"yes\" if you agree."
        ),
    },
    "welcome": {
        "nb": "Takk! Hva vil du at jeg skal lage? For eksempel «Lag et matteark med pluss for 2. trinn».",
        "en": "Thanks! What would you like me to make? For example: \"Make an addition worksheet for grade 2\".",
    },
    "working": {
        "nb": "Takk, jeg lager det nå. Det tar et lite øyeblikk.",
        "en": "Thanks, I'm making it now. It takes a moment.",
    },
    "delivered_caption": {
        "nb": "Her er arket ditt! Skriv ut på A4.",
        "en": "Here is your sheet! Print it on A4.",
    },
    "apology": {
        "nb": "Beklager, noe gikk galt, og jeg klarte ikke å lage arket. Prøv gjerne igjen om litt.",
        "en": "Sorry, something went wrong and I couldn't make the sheet. Please try again in a little while.",
    },
    "unsupported": {
        "nb": "Beklager, den typen matteoppgaver kan jeg ikke lage ennå. Prøv pluss, minus, gange eller dele.",
        "en": "Sorry, I can't make that kind of math problems yet. Try addition, subtraction, multiplication or division.",
    },
    "not_allowed": {
        "nb": "Tjenesten er foreløpig bare åpen for pilotbrukere. Takk for interessen!",
        "en": "The service is only open to pilot users for now. Thanks for your interest!",
    },
    "user_limit": {
        "nb": "Du har brukt dagens {n} ark. Prøv igjen i morgen!",
        "en": "You have used today's {n} sheets. Please try again tomorrow!",
    },
    "spend_cap": {
        "nb": "Tjenesten hviler til i morgen. Prøv igjen da!",
        "en": "The service is resting until tomorrow. Please try again then!",
    },
    "feedback_question": {
        "nb": "Skrev du ut arket? Svar «ja» eller «nei», eller send et tall fra 1 til 5 for hvor fornøyd du er.",
        "en": "Did you print the sheet? Reply \"yes\" or \"no\", or send a number from 1 to 5 for how happy you are.",
    },
    "feedback_thanks": {"nb": "Takk for tilbakemeldingen!", "en": "Thanks for your feedback!"},
    "deleted": {
        "nb": "Ferdig! Jeg har slettet alt jeg hadde om deg. Skriv til meg igjen hvis du vil lage flere ark.",
        "en": "Done! I've deleted everything I had about you. Message me again if you want to make more sheets.",
    },
    "rejected": {
        "nb": "Beklager, jeg kunne ikke lage dette arket: {reason} Prøv gjerne å formulere ønsket på en annen måte.",
        "en": "Sorry, I couldn't make this sheet: {reason} Please try asking in a different way.",
    },
    "text_only": {
        "nb": "Jeg forstår bare tekstmeldinger foreløpig. Skriv hva du vil at jeg skal lage.",
        "en": "I only understand text messages for now. Write what you want me to make.",
    },
}


def t(key: str, lang: str = "nb", **fmt: object) -> str:
    text = MESSAGES[key][lang if lang in LANGS else "nb"]
    return text.format(**fmt) if fmt else text


def t_both(key: str) -> str:
    """Norwegian and English together, for channels where the user's language is not known."""
    return f"{t(key, 'nb')}\n{t(key, 'en')}"


# Words that clearly belong to one language. Ambiguous words (a, i, to, for, data, quiz) are left out.
_EN = set(
    "the and with about please make create can you my me grade hello hi hey thanks thank yes no worksheet "
    "this that what how want need would like child kid kids daughter son year years old some delete "
    "addition subtraction multiplication division story game words pages sheet print".split()
)
_NB = set(
    "og jeg et en ei lag lage til om med på trinn klasse klassen oppgaver oppgave arbeidsark ark hei hallo ja nei "
    "takk slett kan du deg min mitt mine barnet datteren sønnen gutt jente år spørsmål historie forteljing eg ikkje "
    "ein kva noko fasit uten gøy matte norsk vennligst snill ønsker vil har som addisjon gange".split()
)
_WORD = re.compile(r"[a-zæøåA-ZÆØÅ]+")


def detect_language(text: str) -> str | None:
    """'en' or 'nb' when the message clearly is one of them, otherwise None (for example 'ok' or '3')."""
    words = [w.lower() for w in _WORD.findall(text)]
    en = sum(w in _EN for w in words)
    nb = sum(w in _NB for w in words) + (1 if re.search(r"[æøåÆØÅ]", text) else 0)
    if en > nb:
        return "en"
    if nb > en:
        return "nb"
    return None
