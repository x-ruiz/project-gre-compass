import json
from datetime import date, timedelta

import pytest

from app import coach, plan_store
from .conftest import conn_of
from .helpers import FakeAI, make_plan
from .test_plan import TODAY, TEST, pc, use


def report(plan, today=TODAY, n=7):
    pd = plan_store.days(plan)
    dates = [(today + timedelta(days=i)).isoformat() for i in range(1, n + 1) if today + timedelta(days=i) <= TEST]
    days = []
    for d in dates:
        x = json.loads(json.dumps(pd[d]))
        for b in x["blocks"]:
            b["topic"] = "algebra"
        days.append(x)
    return {"improved": ["Quant 160 -> 162"], "regressed": [], "changes": [{"change": "more algebra", "number": "algebra 55%"}],
            "verdict": "on_track_160_162", "ask": "Send your next mini-check", "next_days": days}


@pytest.fixture
def planned(pc):
    use(pc, FakeAI(make_plan(TODAY, TEST)))
    pc.post("/plan/generate")
    return pc


def run(c, rep):
    use(c, FakeAI(rep))
    return c.post("/coach/weekly")


def test_report_stored(planned):  # TC-001
    assert run(planned, report(plan_store.get_active(conn_of(planned)))).status_code == 303
    assert conn_of(planned).execute("SELECT COUNT(*) FROM coach_report").fetchone()[0] == 1
    assert "On track for 160" in planned.get("/coach").text


def test_change_without_number_rejected(planned):  # TC-002
    rep = report(plan_store.get_active(conn_of(planned)))
    rep["changes"] = [{"change": "do more", "number": "a lot"}]
    assert run(planned, rep).status_code == 502
    assert conn_of(planned).execute("SELECT COUNT(*) FROM coach_report").fetchone()[0] == 0


def test_accept_applies_days(planned):  # TC-003
    run(planned, report(plan_store.get_active(conn_of(planned))))
    rid = conn_of(planned).execute("SELECT id FROM coach_report").fetchone()[0]
    assert planned.post(f"/coach/{rid}/accept").status_code == 303
    nd = (TODAY + timedelta(days=1)).isoformat()
    assert plan_store.days(plan_store.get_active(conn_of(planned)))[nd]["blocks"][0]["topic"] == "algebra"


def test_accept_twice_idempotent(planned):  # TC-004
    run(planned, report(plan_store.get_active(conn_of(planned))))
    rid = conn_of(planned).execute("SELECT id FROM coach_report").fetchone()[0]
    planned.post(f"/coach/{rid}/accept")
    before = conn_of(planned).execute("SELECT COUNT(*) FROM plan").fetchone()[0]
    assert planned.post(f"/coach/{rid}/accept").status_code == 303
    assert conn_of(planned).execute("SELECT COUNT(*) FROM plan").fetchone()[0] == before


def test_stale_banner(planned):  # TC-005
    old = (TODAY - timedelta(days=6)).isoformat()
    conn_of(planned).execute("INSERT INTO result (date,type,source) VALUES (?,?,?)", (old, "timed_set", "entry")); conn_of(planned).commit()
    assert "Send me your latest numbers" in planned.get("/coach").text or "No scores logged in 6 days" in planned.get("/").text


def test_banner_hidden_after_result(planned):  # TC-006
    conn_of(planned).execute("INSERT INTO result (date,type,source) VALUES (?,?,?)", (TODAY.isoformat(), "timed_set", "entry")); conn_of(planned).commit()
    assert "No scores logged" not in planned.get("/").text


def test_verdict_values(planned):  # TC-007
    rep = report(plan_store.get_active(conn_of(planned)))
    rep["verdict"] = "great"
    assert any("verdict" in v for v in coach.validate_report(rep, [d["date"] for d in rep["next_days"]], TEST))


def test_superseded_accept_conflicts(planned):  # TC-008
    run(planned, report(plan_store.get_active(conn_of(planned))))
    rid = conn_of(planned).execute("SELECT id FROM coach_report").fetchone()[0]
    use(planned, FakeAI(make_plan(TODAY, TEST)))
    planned.post("/plan/generate")
    assert planned.post(f"/coach/{rid}/accept").status_code == 409
