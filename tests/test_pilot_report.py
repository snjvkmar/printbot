import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.db.models import DELIVERED, REJECTED, Base, Feedback, Request, User, make_engine, make_session_factory

spec = importlib.util.spec_from_file_location("pilot_report", Path(__file__).parents[1] / "scripts" / "pilot_report.py")
pilot_report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot_report)

NOW = datetime(2026, 12, 31, tzinfo=timezone.utc)


def day(n):
    return datetime(2026, 12, 1, tzinfo=timezone.utc) + timedelta(days=n)


def test_report_numbers(tmp_path):
    engine = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with make_session_factory(engine)() as s:
        a, b, c = (User(channel="webchat", channel_user_hash=h * 64) for h in "abc")
        s.add_all([a, b, c])
        s.flush()

        def req(rid, user, created, status, secs=None, cost=0, kind="worksheet"):
            delivered = created + timedelta(seconds=secs) if secs else None
            s.add(Request(id=rid * 32, user_id=user.id, spec_json=json.dumps({"type": kind, "subject": "matte"}),
                          status=status, cost_cents=cost, created_at=created, delivered_at=delivered))

        req("1", a, day(0), DELIVERED, 30, 2)
        req("2", a, day(8), DELIVERED, 90, 4, kind="quiz")   # day 8 = week two
        req("3", b, day(1), REJECTED)
        req("4", c, day(24), DELIVERED, 60, 3)               # first request < 14 days ago: not in the cohort
        s.flush()
        s.add_all([Feedback(request_id="1" * 32, printed=1, rating=None),
                   Feedback(request_id="2" * 32, printed=0, rating=None),
                   Feedback(request_id="1" * 32, rating=5), Feedback(request_id="2" * 32, rating=3)])
        s.commit()
        report = pilot_report.build_report(s, now=NOW)

    summary = report["summary"]
    assert summary["users"] == 3 and summary["requests"] == 4 and summary["delivered"] == 3
    assert summary["week2_cohort_users"] == 2 and summary["week2_repeat_rate"] == "50%"
    assert summary["printed_yes_pct"] == "50%" and summary["avg_rating"] == "4.00"
    assert summary["avg_delivery_seconds"] == "60.0" and summary["avg_cost_cents_per_pdf"] == "3.00"
    assert summary["rejected_pct"] == "25%"
    assert report["top_types"][0] == ("worksheet", "matte", 3)
    assert ("aaaaaaaa", "2026-W49", 1) in report["per_user_week"]
    out = tmp_path / "x.csv"
    pilot_report.write_csv(out, ["a"], [(1,)])
    assert out.read_text().splitlines() == ["a", "1"]
