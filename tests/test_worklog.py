from datetime import date

from app import metrics
from .conftest import conn_of

TODAY = date.today().isoformat()


def quick(c, **kw):
    f = {"date": TODAY, "section": "quant", "topic": "geometry", "source": "OG Quant Practice Set 3", "correct": "11", "total": "15",
         "minutes": "25", "miss_content": "2", "miss_careless": "2", "miss_time": ""}
    f.update(kw)
    return c.post("/log/set", data=f)


def test_quick_set_stores_everything(seeded):  # TC-001, TC-002
    assert quick(seeded).status_code == 303
    c = conn_of(seeded)
    r = c.execute("SELECT * FROM result WHERE source='entry'").fetchone()
    assert (r["type"], r["label"], r["focus_topic"]) == ("practice_set", "OG Quant Practice Set 3", "geometry")
    assert tuple(c.execute("SELECT correct,total,seconds FROM section_result WHERE result_id=?", (r["id"],)).fetchone()) == (11, 15, 1500)
    assert tuple(c.execute("SELECT topic,correct,total FROM topic_result").fetchone()) == ("geometry", 11, 15)
    assert "OG Quant Practice Set 3" in seeded.get("/sets").text


def test_topic_accuracy_sums_topic_rows(seeded):  # TC-003
    quick(seeded); quick(seeded, correct="9", miss_content="3", miss_careless="3")
    t = {x["topic"]: x for x in metrics.topic_accuracy(conn_of(seeded))}
    assert (t["geometry"]["correct"], t["geometry"]["total"]) == (20, 30)


def test_misses_become_error_rows(seeded):  # TC-004
    quick(seeded)
    rows = [tuple(r) for r in conn_of(seeded).execute("SELECT topic,error_type FROM error_entry ORDER BY id")]
    assert rows == [("geometry", "content_gap")] * 2 + [("geometry", "careless")] * 2


def test_misses_cannot_exceed_wrong_answers(seeded):  # TC-005
    r = quick(seeded, miss_content="5")
    assert r.status_code == 422 and "misses" in r.text
    assert conn_of(seeded).execute("SELECT COUNT(*) FROM result WHERE source='entry'").fetchone()[0] == 0
    assert quick(seeded, topic="astrology").status_code == 422


def test_feed_shows_score_percent_and_pace(seeded):  # TC-006
    quick(seeded)
    rid = conn_of(seeded).execute("SELECT id FROM result WHERE source='entry'").fetchone()[0]
    assert "73%" in seeded.get("/sets").text and "Recent work" not in seeded.get("/log").text
    html = seeded.get(f"/sets/{rid}").text
    assert "11/15" in html and "100 seconds per question" in html


def test_delete_entry(seeded):  # TC-007
    quick(seeded)
    c = conn_of(seeded)
    rid = c.execute("SELECT id FROM result WHERE source='entry'").fetchone()[0]
    assert seeded.post(f"/log/result/{rid}/delete").status_code == 303
    assert all(c.execute(f"SELECT COUNT(*) FROM {t} WHERE result_id=?", (rid,)).fetchone()[0] == 0 for t in ("section_result", "topic_result", "error_entry"))
    seed = c.execute("SELECT id FROM result WHERE source='seed'").fetchone()[0]
    assert seeded.post(f"/log/result/{seed}/delete").status_code == 422
    assert seeded.post("/log/result/9999/delete").status_code == 404


def test_migration_backfills_topic_rows(tmp_path):  # TC-009
    import sqlite3
    from app import db
    conn = db.connect(tmp_path / "gre.db")
    conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)")
    for v, sql in db.MIGRATIONS:
        if v >= 7:
            break
        conn.executescript("BEGIN;" + sql + f"INSERT INTO schema_version VALUES ({v}, 'x');COMMIT;")
    conn.execute("INSERT INTO result (date,type,source,focus_topic) VALUES ('2026-10-01','timed_set','entry','algebra')")
    conn.execute("INSERT INTO section_result (result_id,section,correct,total) VALUES (1,'quant',7,10)")
    conn.commit()
    assert db.migrate(conn) == len(db.MIGRATIONS) - 6
    assert tuple(conn.execute("SELECT topic,correct,total FROM topic_result").fetchone()) == ("algebra", 7, 10)
