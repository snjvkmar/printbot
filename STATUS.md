# Status
Last done: P8 (test-set runner)
Next: P9 (database)
Files changed last: scripts/run_testset.py, data/testset.jsonl, app/core/render.py (template_for), tests/fixtures (4 generation + 2 parse fixtures)
Open issues (max 10 lines): .claude/settings.json deny rules for .env and out/ not added yet; WeasyPrint needs system libs (pango) on the deploy image; human checkpoint still open: print the PDFs in out/testset/; live LLM output not yet tried (run python scripts/run_testset.py --record with ANTHROPIC_API_KEY and LLM_MODEL to replace the hand-written fixtures with real ones); LLM review is off unless LLM_REVIEW=on; parse_request is stateless, so the gateway must join a clarifying answer to the original message; math worksheets need a recognised operation or UnsupportedRequest; blocklist is word-boundary matching, so common names like Mario are flagged
Cost log: P0 ..., P1 ..., P2 ..., P3 ..., P4 ..., P5 ..., P6 ..., P7 ..., P8 ...
