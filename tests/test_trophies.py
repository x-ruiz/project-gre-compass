from datetime import date, timedelta

from app import trophies
from .conftest import conn_of
from .test_dashboard import add_result, TODAY


def unlocked(c):
    return {r[0] for r in c.execute("SELECT trophy_id FROM trophy_unlock")}


def test_zero_unanswered_unlocks(seeded):  # TC-001
    r = seeded.post("/log/result", data={"date": TODAY.isoformat(), "type": "timed_set", "quant1_correct": "10",
                                         "quant1_total": "12", "quant1_unanswered": "0", "quant1_minutes": "19"})
    assert r.status_code == 303 and "zero_unanswered" in unlocked(conn_of(seeded))


def test_evaluate_idempotent(seeded):  # TC-002
    c = conn_of(seeded)
    add_result(c, TODAY, sections=[("quant", 1, 10, 12, 0, 1100)])
    trophies.evaluate(c, TODAY); trophies.evaluate(c, TODAY)
    assert c.execute("SELECT COUNT(*) FROM trophy_unlock WHERE trophy_id='zero_unanswered'").fetchone()[0] == 1


def test_next_trophy_is_streak(seeded):  # TC-003
    c = conn_of(seeded)
    for i in range(3):
        c.execute("INSERT INTO study_session (date) VALUES (?)", ((TODAY - timedelta(days=i)).isoformat(),))
    c.commit()
    nxt = trophies.next_within_reach(trophies.case(c, TODAY))
    assert nxt["id"] in ("streak_7", "first_week") and nxt["progress"] > 0.3


def test_xp_from_data(seeded):  # TC-004
    c = conn_of(seeded)
    for i in range(2):
        c.execute("INSERT INTO study_session (date) VALUES (?)", ((TODAY - timedelta(days=i)).isoformat(),))
    add_result(c, TODAY, sections=[("verbal", 1, 14, 20, 0, None), ("verbal", 2, 14, 20, 0, None)])
    assert trophies.xp(c)["xp"] == 100 + 80


def test_level_curve(seeded):  # TC-005
    c = conn_of(seeded)
    c.execute("INSERT INTO study_session (date) VALUES ('2026-01-01'),('2026-01-02'),('2026-01-03'),('2026-01-04'),('2026-01-05'),('2026-01-06')")
    c.commit()
    x = trophies.xp(c)
    assert x["xp"] == 300 and x["level"] == 3 and x["frac"] == 0


def test_celebration_once(seeded):  # TC-006
    seeded.post("/log/result", data={"date": TODAY.isoformat(), "type": "timed_set", "quant1_correct": "10",
                                     "quant1_total": "12", "quant1_unanswered": "0", "quant1_minutes": "19"})
    assert "Finisher" in seeded.get("/log").text and 'class="celebrate"' in seeded.get("/log").text
    seeded.post("/trophies/seen")
    assert 'class="celebrate"' not in seeded.get("/log").text


def test_case_page(seeded):  # TC-007
    html = seeded.get("/trophies").text
    assert "Trophy case" in html and "Finisher" in html and "First Q163" in html


def test_q_trophies(seeded):  # TC-008
    c = conn_of(seeded)
    add_result(c, TODAY, "practice_test", q=163)
    trophies.evaluate(c, TODAY)
    assert {"q162", "q163"} <= unlocked(c) and "q165" not in unlocked(c)
    q165 = next(t for t in trophies.case(c, TODAY) if t["id"] == "q165")
    assert round(q165["progress"], 2) == 0.99
