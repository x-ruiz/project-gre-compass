from datetime import date, timedelta

import pytest

from app import metrics
from .conftest import conn_of
from .helpers import FakeAI, PlanFake, make_plan
from .test_plan import TODAY, TEST, pc, use


@pytest.fixture
def planned(pc):
    use(pc, PlanFake())
    pc.post("/plan/generate")
    return pc


def cal_data(client, path="/schedule"):
    import json, re
    html = client.get(path).text
    m = re.search(r'<script type="application/json" id="plan-data">(.*?)</script>', html, re.S)
    return json.loads(m.group(1)), html


def test_calendar_data_lists_every_day(planned):  # Spec 10 TC-001
    data, html = cal_data(planned)
    assert TODAY.isoformat() in data["days"] and TEST.isoformat() in data["days"]
    assert len(data["days"]) == (TEST - TODAY).days + 1
    assert data["days"][TEST.isoformat()]["kind"] == "rest" and 'id="grid"' in html


def test_today_marked_and_hero(planned):  # Spec 10 TC-002
    data, html = cal_data(planned)
    assert data["today"] == TODAY.isoformat() and data["days"][data["today"]]["status"] == "today"
    assert 'id="hero"' in html


def test_blocks_carry_action_fields(planned):  # Spec 10 TC-003
    data, _ = cal_data(planned)
    study = next(d for d in data["days"].values() if d["kind"] == "study")
    b = study["blocks"][0]
    assert {"topic", "resource", "count", "timed", "done_when"} <= set(b)
    assert study["theme"] and study["check_band"]


def test_selected_day_param(planned):  # Spec 10 TC-004
    d = (TODAY + timedelta(days=3)).isoformat()
    assert cal_data(planned, f"/schedule?d={d}")[0]["selected"] == d


def test_done_redirect_keeps_day(planned):  # Spec 10 TC-005
    d = TODAY.isoformat()
    r = planned.post(f"/schedule/day/{d}/done")
    assert r.headers["location"] == f"/schedule?d={d}"
    assert cal_data(planned)[0]["days"][d]["status"] == "done"
    assert planned.post(f"/schedule/day/{d}/undo").headers["location"] == f"/schedule?d={d}"


def test_milestones_in_data(planned):  # Spec 10 TC-006
    data, _ = cal_data(planned)
    assert TEST.isoformat() in data["milestones"]


def test_plan_notes_collapsed(planned):  # Spec 10 TC-007
    tag = planned.get("/schedule").text.split('<details class="notes')[1].split(">")[0]
    assert "open" not in tag


def test_plan_text_is_escaped_in_data(planned):  # Spec 10 invariant
    c = conn_of(planned)
    import json
    row = c.execute("SELECT id, body FROM plan WHERE active=1").fetchone()
    body = json.loads(row["body"])
    body["weeks"][0]["days"][0]["blocks"][0]["topic"] = "</script><b>x</b>"
    c.execute("UPDATE plan SET body=? WHERE id=?", (json.dumps(body), row["id"])); c.commit()
    html = planned.get("/schedule").text
    assert "</script><b>x</b>" not in html
    assert "<script type=\"application/json\" id=\"plan-data\">" in html


def test_today_card(planned):  # TC-002
    html = planned.get("/").text
    assert "Today&#39;s session" in html or "Today's session" in html


def test_empty_state(pc):  # Spec 06 TC-003
    assert "Generate my plan" in pc.get("/schedule").text and "No plan yet" in pc.get("/schedule").text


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
