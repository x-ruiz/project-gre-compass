from datetime import date, timedelta

from app import metrics, charts
from .conftest import conn_of

TODAY = date.today()


def add_result(c, d, typ="timed_set", q=None, sections=(), topic=None, source="entry"):
    cur = c.execute("INSERT INTO result (date,type,source,scaled_quant,focus_topic) VALUES (?,?,?,?,?)",
                    (d.isoformat(), typ, source, q, topic))
    for sec, n, cor, tot, un, secs in sections:
        c.execute("INSERT INTO section_result (result_id,section,n,correct,total,unanswered,seconds) VALUES (?,?,?,?,?,?,?)",
                  (cur.lastrowid, sec, n, cor, tot, un, secs))
    if topic and sections:
        c.execute("INSERT INTO topic_result (result_id,topic,correct,total) VALUES (?,?,?,?)",
                  (cur.lastrowid, topic, sum(x[2] for x in sections), sum(x[3] for x in sections)))
    c.commit()


def test_baseline_only(seeded):  # TC-001
    s = metrics.best_scores(conn_of(seeded), TODAY)
    assert s["quant"]["best"] == 160 and s["verbal"]["best"] == 156
    assert s["quant"]["vs_baseline"] == "flat"


def test_new_practice_test_arrow_up(seeded):  # TC-002
    add_result(conn_of(seeded), TODAY, "practice_test", q=162)
    s = metrics.best_scores(conn_of(seeded), TODAY)
    assert s["quant"]["best"] == 162 and s["quant"]["vs_baseline"] == "up" and s["quant"]["delta_baseline"] == 2


def test_trajectory_points(seeded):  # TC-003
    t = metrics.trajectory(conn_of(seeded), conn_of(seeded).execute("SELECT * FROM profile").fetchone())
    assert tuple(t["start"]) == ("2026-09-01", 160) and t["band"] == (163, 165) and t["end_date"] == "2027-02-06"
    assert "<svg" in charts.trajectory_svg(t)


def test_topic_accuracy_weakest(seeded):  # TC-004
    c = conn_of(seeded)
    add_result(c, TODAY, sections=[("quant", 1, 8, 10, 0, 900)], topic="geometry")
    add_result(c, TODAY, sections=[("quant", 1, 5, 10, 0, 900)], topic="algebra")
    t = {x["topic"]: x for x in metrics.topic_accuracy(c)}
    assert t["geometry"]["acc"] == 0.8 and t["algebra"].get("weakest")


def test_weekly_errors(seeded):  # TC-005
    c = conn_of(seeded)
    for et, n in (("careless", 3), ("content_gap", 1)):
        for _ in range(n):
            c.execute("INSERT INTO error_entry (date,topic,error_type) VALUES (?,?,?)", (TODAY.isoformat(), "geometry", et))
    c.commit()
    w = metrics.weekly_errors(c)[0]
    assert w["careless"] == 3 and w["content_gap"] == 1 and w["careless_pct"] == 75


def test_pacing_baseline_unanswered(seeded):  # TC-006
    p = metrics.pacing(conn_of(seeded))
    assert [x["unanswered"] for x in p] == [0, 2]


def test_streak(seeded):  # TC-007
    c = conn_of(seeded)
    for i in range(3):
        c.execute("INSERT INTO study_session (date) VALUES (?)", ((TODAY - timedelta(days=i)).isoformat(),))
    c.commit()
    assert metrics.streak(metrics.completed_dates(c), TODAY) == 3


def test_days_remaining(seeded):  # TC-008
    c = conn_of(seeded)
    p = dict(c.execute("SELECT * FROM profile").fetchone())
    p["test_date"] = (TODAY + timedelta(days=30)).isoformat()
    assert metrics.days_remaining(p, TODAY) == 30


def test_fresh_dashboard_renders(seeded):  # TC-009
    r = seeded.get("/")
    assert r.status_code == 200 and "Am I improving?" in r.text and "No topic data yet" in r.text
