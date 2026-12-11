"""Pilot report from the database: prints tables and writes CSV files.

Usage: python scripts/pilot_report.py [--out out/report]   (uses DATABASE_URL; read-only)
Files: summary.csv, requests_per_user_week.csv, top_request_types.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.db.models import DELIVERED, REJECTED, Feedback, Request, User, make_engine, make_session_factory  # noqa: E402


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _pct(part: int, whole: int) -> str:
    return f"{100 * part / whole:.0f}%" if whole else "n/a"


def _avg(values: list[float], fmt: str = "{:.1f}") -> str:
    return fmt.format(sum(values) / len(values)) if values else "n/a"


def build_report(session, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    users = {u.id: u for u in session.scalars(select(User))}
    requests = list(session.scalars(select(Request).order_by(Request.created_at)))
    feedback = list(session.scalars(select(Feedback)))

    per_week: Counter = Counter()
    by_user: dict[int, list[datetime]] = defaultdict(list)
    for r in requests:
        created = _utc(r.created_at)
        by_user[r.user_id].append(created)
        iso = created.isocalendar()
        per_week[(users[r.user_id].channel_user_hash[:8], f"{iso.year}-W{iso.week:02d}")] += 1

    # Week two = days 7-13 after a user's first request. Only users observed for 14+ days count.
    cohort = {uid: ts for uid, ts in by_user.items() if now - ts[0] >= timedelta(days=14)}
    repeaters = sum(1 for ts in cohort.values() if any(timedelta(days=7) <= t - ts[0] < timedelta(days=14) for t in ts))

    delivered = [r for r in requests if r.status == DELIVERED and r.delivered_at]
    seconds = [(_utc(r.delivered_at) - _utc(r.created_at)).total_seconds() for r in delivered]
    printed = [f.printed for f in feedback if f.printed is not None]
    ratings = [f.rating for f in feedback if f.rating is not None]
    types: Counter = Counter()
    for r in requests:
        spec = json.loads(r.spec_json)
        types[(spec.get("type", "?"), spec.get("subject", "?"))] += 1

    summary = {
        "users": len(by_user),
        "requests": len(requests),
        "delivered": len(delivered),
        "week2_cohort_users": len(cohort),
        "week2_repeat_rate": _pct(repeaters, len(cohort)),
        "printed_yes_pct": _pct(sum(printed), len(printed)),
        "printed_answers": len(printed),
        "avg_rating": _avg(ratings, "{:.2f}"),
        "ratings": len(ratings),
        "avg_delivery_seconds": _avg(seconds),
        "avg_cost_cents_per_pdf": _avg([r.cost_cents for r in delivered], "{:.2f}"),
        "rejected_pct": _pct(sum(r.status == REJECTED for r in requests), len(requests)),
        "edited_pct": "n/a (edits are not tracked)",
    }
    return {
        "summary": summary,
        "per_user_week": sorted((u, w, n) for (u, w), n in per_week.items()),
        "top_types": [(t, s, n) for (t, s), n in types.most_common(10)],
    }


def write_csv(path: Path, header: list[str], rows) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=Path("out/report"))
    args = parser.parse_args()

    with make_session_factory(make_engine())() as session:
        report = build_report(session)

    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "summary.csv", ["metric", "value"], report["summary"].items())
    write_csv(args.out / "requests_per_user_week.csv", ["user", "week", "requests"], report["per_user_week"])
    write_csv(args.out / "top_request_types.csv", ["type", "subject", "requests"], report["top_types"])

    for key, value in report["summary"].items():
        print(f"{key:<26} {value}")
    print("\nrequests per user per week")
    for user, week, n in report["per_user_week"]:
        print(f"  {user}  {week}  {n}")
    print("\ntop request types")
    for t, s, n in report["top_types"]:
        print(f"  {n:>4}  {t} / {s}")
    print(f"\nCSV files in {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
