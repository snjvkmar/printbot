"""Run parent requests through parse -> generate -> validate -> render and print a summary.

Default is replay mode (saved fixtures, no API calls).
  --live    call the real API (needs ANTHROPIC_API_KEY and LLM_MODEL)
  --record  call the real API and save the responses as replay fixtures
  --limit N only the first N requests
Usage: python scripts/run_testset.py [--live | --record] [--limit N] [--testset PATH]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DEFAULT_TESTSET = ROOT / "data" / "testset.jsonl"
OUT_DIR = ROOT / "out" / "testset"


def run_one(case: dict) -> tuple[bool, str]:
    """Returns (ok, note). Writes out/testset/<id>.pdf when content was produced."""
    from app.core.generate import ContentRejected, UnsupportedRequest, generate_content
    from app.core.llm import LLMError
    from app.core.parse import parse_request
    from app.core.render import render_pdf, template_for
    from app.core.schemas import ClarifyQuestion

    try:
        result = parse_request(case["text"], case.get("locale", "nb-NO"))
        if isinstance(result, ClarifyQuestion):
            return True, f"asked about {result.missing_field}: {result.text}"
        content = generate_content(result)
        pdf = render_pdf(content, template_for(content), result.language)
    except ContentRejected as exc:
        return False, "rejected: " + "; ".join(exc.issues)
    except (UnsupportedRequest, LLMError) as exc:
        return False, f"{type(exc).__name__}: {exc}"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"{case['id']}.pdf").write_bytes(pdf)
    note = f"{result.type} g{result.grade} {result.topic}"
    if result.flags:
        note += f" [{', '.join(result.flags)}]"
    return True, note


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="call the real API")
    mode.add_argument("--record", action="store_true", help="call the real API and save fixtures")
    parser.add_argument("--limit", type=int, default=None, help="only the first N requests")
    parser.add_argument("--testset", type=Path, default=DEFAULT_TESTSET)
    args = parser.parse_args()

    if args.live:
        os.environ.pop("LLM_FIXTURES", None)
    elif args.record:
        os.environ["LLM_FIXTURES"] = "record"
    else:
        os.environ["LLM_FIXTURES"] = "replay"

    lines = [ln for ln in args.testset.read_text(encoding="utf-8").splitlines() if ln.strip()]
    cases = [json.loads(ln) for ln in lines][: args.limit]

    rows = []
    for case in cases:
        start = time.perf_counter()
        ok, note = run_one(case)
        rows.append((case["id"], "yes" if ok else "NO", note, time.perf_counter() - start))

    width = max([len(r[2]) for r in rows] + [6])
    print(f"{'id':<5} {'ok':<4} {'issues':<{width}} seconds")
    for case_id, ok, note, seconds in rows:
        print(f"{case_id:<5} {ok:<4} {note:<{width}} {seconds:7.2f}")
    failed = sum(1 for r in rows if r[1] == "NO")
    print(f"\n{len(rows)} requests, {failed} failed. PDFs in {OUT_DIR}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
