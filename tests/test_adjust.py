from datetime import date, timedelta

from app import metrics, plan_store
from .conftest import conn_of
from .helpers import PlanFake
from .test_plan import TODAY, TEST, pc, use
from .test_schedule import cal_data, planned  # noqa: F401


def actual(c, d, **kw):
    f = {"outcome": "different", "note": "reading comp instead", "minutes": "45", "topic": "reading comprehension"}
    f.update(kw)
    return c.post(f"/schedule/day/{d}/actual", data=f)


def test_record_different_day(planned):  # TC-001
    d = TODAY.isoformat()
    r = actual(planned, d)
    assert r.status_code == 303 and r.headers["location"] == f"/schedule?d={d}&adjusted=1"
    row = conn_of(planned).execute("SELECT * FROM study_session WHERE date=?", (d,)).fetchone()
    assert (row["outcome"], row["actual_note"], row["minutes"], row["focus_topic"], row["completed"]) == ("different", "reading comp instead", 45, "reading comprehension", 1)


def test_different_counts_skipped_does_not(planned):  # TC-002
    c = conn_of(planned)
    actual(planned, TODAY.isoformat())
    assert metrics.streak(metrics.completed_dates(c), TODAY) == 1
    actual(planned, TODAY.isoformat(), outcome="skipped")
    assert metrics.streak(metrics.completed_dates(c), TODAY) == 0


def test_statuses_in_calendar_data(planned):  # TC-003
    actual(planned, TODAY.isoformat())
    data, _ = cal_data(planned)
    day = data["days"][TODAY.isoformat()]
    assert day["status"] == "different" and day["actual"]["note"] == "reading comp instead"
    actual(planned, TODAY.isoformat(), outcome="skipped")
    assert cal_data(planned)[0]["days"][TODAY.isoformat()]["status"] == "skipped"


def test_replan_from_tomorrow_preserves_past(planned):  # TC-004
    before = plan_store.days(plan_store.get_active(conn_of(planned)))
    use(planned, PlanFake(resource="Manhattan Prep 5lb Book ch.9"))
    assert planned.post("/plan/replan", data={"from": "tomorrow"}).status_code == 303
    after = plan_store.days(plan_store.get_active(conn_of(planned)))
    t = TODAY.isoformat()
    assert after[t] == before[t]
    nxt = (TODAY + timedelta(days=1)).isoformat()
    assert after[nxt]["blocks"][0]["resource"] == "Manhattan Prep 5lb Book ch.9" and before[nxt]["blocks"][0]["resource"] != after[nxt]["blocks"][0]["resource"]
    assert set(after) == set(before)


def test_replan_prompts_include_deviation(planned):  # TC-005
    actual(planned, TODAY.isoformat(), note="helped a friend move boxes")
    fake = PlanFake()
    use(planned, fake)
    planned.post("/plan/replan", data={"from": "tomorrow"})
    joined = "\n".join(u for _, _, u in fake.calls)
    assert "helped a friend move boxes" in joined and "HISTORY" in joined and "METRICS" in joined
    assert "helped a friend move boxes" in next(u for n, _, u in fake.calls if n == "submit_week")


def test_past_practice_test_lowers_future_need(planned):  # TC-006
    # make a past practice test: shift the stored plan's first practice day into the past by editing the plan
    plan = plan_store.get_active(conn_of(planned))
    sat = next(d for w in plan["weeks"] for d in w["days"] if d["kind"] == "practice_test")
    # replan from after the first practice test
    start = date.fromisoformat(sat["date"]) + timedelta(days=1)
    fake = PlanFake()
    use(planned, fake)
    from app import planner
    planner.generate_plan(conn_of(planned), fake, today=TODAY, replan_from=start)
    assert "at least 1 practice_test_dates" in fake.calls[0][2] and "1 full practice tests are already done" in fake.calls[0][2]
    kinds = [d["kind"] for d in plan_store.days(plan_store.get_active(conn_of(planned))).values()]
    assert kinds.count("practice_test") >= 2


def test_replan_from_today(planned):  # TC-007
    before = plan_store.days(plan_store.get_active(conn_of(planned)))
    use(planned, PlanFake(resource="Replanned Source"))
    planned.post("/plan/replan", data={"from": "today"})
    after = plan_store.days(plan_store.get_active(conn_of(planned)))
    assert after[TODAY.isoformat()]["blocks"][0]["resource"] == "Replanned Source"
    yesterday = (TODAY - timedelta(days=1)).isoformat()
    assert yesterday not in after


def test_future_date_and_bad_minutes_rejected(planned):  # TC-008
    fut = (TODAY + timedelta(days=2)).isoformat()
    assert actual(planned, fut).status_code == 422
    assert actual(planned, TODAY.isoformat(), minutes="9999").status_code == 422
    assert actual(planned, TODAY.isoformat(), topic="astrology").status_code == 422
    assert conn_of(planned).execute("SELECT COUNT(*) FROM study_session").fetchone()[0] == 0
    assert actual(planned, "2001-01-01").status_code == 404
