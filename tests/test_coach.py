from datetime import date, timedelta

import pytest

from app import coach
from .conftest import conn_of
from .helpers import FakeAI

TODAY = date.today()


def report():
    return {"improved": ["Quant 160 -> 162"], "regressed": [], "changes": [{"change": "more algebra", "number": "algebra 55%"}],
            "verdict": "on_track_160_162", "ask": "Send your next mini-check"}


def use(c, fake):
    c.app.state.ai_client = lambda: fake


def run(c, rep):
    use(c, FakeAI(rep))
    return c.post("/coach/weekly")


def test_report_stored(seeded):  # Spec 27 TC-003
    assert run(seeded, report()).status_code == 303
    assert conn_of(seeded).execute("SELECT COUNT(*) FROM coach_report").fetchone()[0] == 1
    html = seeded.get("/coach").text
    assert "On track for 160" in html and "Next days" not in html and "Accept" not in html


def test_change_without_number_rejected(seeded):
    rep = report()
    rep["changes"] = [{"change": "do more", "number": "a lot"}]
    assert run(seeded, rep).status_code == 502
    assert conn_of(seeded).execute("SELECT COUNT(*) FROM coach_report").fetchone()[0] == 0


def test_verdict_values():
    rep = report()
    rep["verdict"] = "great"
    assert any("verdict" in v for v in coach.validate_report(rep))


def test_runs_without_a_plan_and_snapshot_has_causes(seeded):  # Spec 27 TC-003
    snap = coach.snapshot(conn_of(seeded), TODAY)
    assert "miss_causes_30d" in snap and "dates_to_plan" not in snap


def test_needs_a_profile(client):
    use(client, FakeAI(report()))
    assert client.post("/coach/weekly").status_code == 409


def test_stale_banner(seeded):
    old = (TODAY - timedelta(days=6)).isoformat()
    conn_of(seeded).execute("INSERT INTO result (date,type,source) VALUES (?,?,?)", (old, "timed_set", "entry")); conn_of(seeded).commit()
    assert "Send me your latest numbers" in seeded.get("/coach").text or "No scores logged in 6 days" in seeded.get("/").text


def test_banner_hidden_after_result(seeded):
    conn_of(seeded).execute("INSERT INTO result (date,type,source) VALUES (?,?,?)", (TODAY.isoformat(), "timed_set", "entry")); conn_of(seeded).commit()
    assert "No scores logged" not in seeded.get("/").text


def test_logged_work_counts_as_a_studied_day(seeded):  # Spec 27 TC-004
    conn_of(seeded).execute("INSERT INTO result (date,type,source) VALUES (?,?,?)", (TODAY.isoformat(), "practice_set", "entry")); conn_of(seeded).commit()
    html = seeded.get("/").text
    assert "days studied" in html and "Schedule" not in html and seeded.get("/schedule").status_code == 404


def test_old_plan_tables_are_kept(seeded):  # Spec 27 TC-005
    names = {r[0] for r in conn_of(seeded).execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"plan", "study_session", "coach_report"} <= names and seeded.get("/").status_code == 200
