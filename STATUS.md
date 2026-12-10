# Status
Last done: P7 (validation)
Next: P8 (test-set runner)
Files changed last: app/core/validate.py, app/core/generate.py (validate + one regeneration, ContentRejected, LLM_REVIEW), app/core/llm.py (model_env), app/core/schemas.py (ValidationResult, LLMReview), data/blocklist.txt, prompts/review.md, prompts/worksheet.md, tests/test_validate.py, tests/test_generate.py, tests/test_llm.py
Open issues (max 10 lines): .claude/settings.json deny rules for .env and out/ not added yet; WeasyPrint needs system libs (pango) on the deploy image; human checkpoint still open: print the sample PDFs in out/; live LLM output not yet tried (needs ANTHROPIC_API_KEY and LLM_MODEL, optional LLM_MODEL_CHEAP for the review; use LLM_FIXTURES=record to save real fixtures); LLM review is off unless LLM_REVIEW=on; parse_request is stateless, so the gateway must join a clarifying answer to the original message; math worksheets need a recognised operation or UnsupportedRequest; blocklist is word-boundary matching, so common names like Mario are flagged
Cost log: P0 ..., P1 ..., P2 ..., P3 ..., P4 ..., P5 ..., P6 ..., P7 ...
