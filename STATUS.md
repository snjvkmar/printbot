# Status
Last done: P5 (LLM client and content generation)
Next: P6 (request parsing and clarifying question)
Files changed last: app/core/llm.py, app/core/generate.py, app/core/schemas.py (added WordList), prompts/{quiz,story,worksheet,wordlist}.md, tests/conftest.py, tests/fixtures/*.json, tests/test_llm.py, tests/test_generate.py, tests/test_schemas.py
Open issues (max 10 lines): .claude/settings.json deny rules for .env and out/ not added yet; WeasyPrint needs system libs (pango) on the deploy image; human checkpoint still open: print the sample PDFs in out/; live LLM output not yet tried (needs ANTHROPIC_API_KEY and LLM_MODEL; use LLM_FIXTURES=record to save real fixtures); math worksheets need a recognised operation in subject/topic, otherwise UnsupportedRequest (P6 should ask a clarifying question); fixtures are keyed by readable spec name, not prompt hash, so prompt edits do not break replay
Cost log: P0 ..., P1 ..., P2 ..., P3 ..., P4 ..., P5 ...
