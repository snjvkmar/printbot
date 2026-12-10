# Status
Last done: P6 (request parsing and clarifying question)
Next: P7 (validation: rules, blocklist, safety); use the strongest model
Files changed last: app/core/parse.py, app/core/schemas.py (added ClarifyQuestion, ParsedRequest), prompts/parse.md, tests/test_parse.py, tests/fixtures/parse-*.json
Open issues (max 10 lines): .claude/settings.json deny rules for .env and out/ not added yet; WeasyPrint needs system libs (pango) on the deploy image; human checkpoint still open: print the sample PDFs in out/; live LLM output not yet tried (needs ANTHROPIC_API_KEY and LLM_MODEL; use LLM_FIXTURES=record to save real fixtures, then run P8 with --live to check parse and generation quality); parse_request is stateless, so the gateway (P10) must join a clarifying answer to the original message and re-parse; parse fixtures are named from the message text plus a short hash, so changing a test message needs a new fixture; math worksheets need a recognised operation in subject/topic, otherwise UnsupportedRequest
Cost log: P0 ..., P1 ..., P2 ..., P3 ..., P4 ..., P5 ..., P6 ...
