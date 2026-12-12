# Printables agent
Purpose: parents message a request (worksheet, quiz, game, story); the agent returns a print-ready A4 PDF in Norwegian (bokmal by default). Pilot: 30-40 parents, grades 1-4.

## Architecture
Channel adapters (app/channels) -> gateway (app/gateway.py) -> core pipeline (app/core): parse -> generate -> validate -> render. Adapters never contain business logic. Core never knows the channel.

## Rules
- Python 3.12, FastAPI, Pydantic v2, Jinja2 + WeasyPrint, SQLAlchemy 2, pytest.
- Data shapes live only in app/core/schemas.py. Do not duplicate them.
- Anything with a right answer (math, word search, answer keys) is computed in code, never by the LLM.
- LLM calls go through app/core/llm.py only. Tests use replay fixtures, never the live API.
- No children's names stored. Pseudonymous user ids only.
- Replies and printed content follow the parent's language: Norwegian bokmal by default, English when they write in English (texts in app/core/i18n.py). Code, comments and commits in English.
- Make the smallest change that satisfies the task. Do not refactor unrelated files.
- Run only the tests relevant to the task. Do not run the full suite unless asked.
- Keep replies short: 5 lines or fewer unless asked.

## Workflow
Read STATUS.md at session start. Finish with /wrapup.
