from datetime import date, timedelta

import pytest

from app import metrics
from .conftest import conn_of
from .helpers import FakeAI, make_plan
from .test_plan import TODAY, TEST, pc, use


@pytest.fixture
def planned(pc):
    use(pc, FakeAI(make_plan(TODAY, TEST)))
    pc.post("/plan/generate")
    return pc


def test_schedule_renders_weeks(planned):  # TC-001
    html = planned.get("/schedule").text
    assert "Week of" in html and TEST.isoformat() in html and "ETS Official Guide ch.3" in html


def test_today_card(planned):  # TC-002
    html = planned.get("/").text
    assert "Today&#39;s session" in html or "Today's session" in html


def test_empty_state(pc):  # TC-003
    assert "Generate my plan" in pc.get("/schedule").text


def test_done_idempotent(planned):  # TC-004
    d = TODAY.isoformat()
    planned.post(f"/schedule/day/{d}/done"); planned.post(f"/schedule/day/{d}/done")
    assert conn_of(planned).execute("SELECT COUNT(*) FROM study_session WHERE date=?", (d,)).fetchone()[0] == 1
    assert planned.post("/schedule/day/2001-01-01/done").status_code == 404


def test_undo(planned):  # TC-005
    d = TODAY.isoformat()
    planned.post(f"/schedule/day/{d}/done"); planned.post(f"/schedule/day/{d}/undo")
    assert conn_of(planned).execute("SELECT COUNT(*) FROM study_session").fetchone()[0] == 0


def test_planned_vs_done(planned):  # TC-006
    planned.post(f"/schedule/day/{TODAY.isoformat()}/done")
    w = metrics.weekly_consistency(conn_of(planned), TODAY)
    assert w["done"] == 1 and 1 <= w["planned"] <= 7
