from datetime import date

from .conftest import conn_of


def post_result(c, **kw):
    f = {"date": date.today().isoformat(), "type": "timed_set", "quant1_correct": "9", "quant1_total": "12",
         "quant1_unanswered": "0", "quant1_minutes": "18"}
    f.update(kw)
    return c.post("/log/result", data=f)


def test_log_quant_set(client):  # TC-001
    assert post_result(client).status_code == 303
    c = conn_of(client)
    s = c.execute("SELECT * FROM section_result").fetchone()
    assert (s["section"], s["correct"], s["total"], s["seconds"]) == ("quant", 9, 12, 1080)


def test_count_math_rejected(client):  # TC-002
    r = post_result(client, quant1_correct="10", quant1_unanswered="3")
    assert r.status_code == 422 and "quant 1" in r.text
    assert conn_of(client).execute("SELECT COUNT(*) FROM result").fetchone()[0] == 0


def test_focus_topic_stored(client):  # TC-003
    post_result(client, focus_topic="geometry")
    assert conn_of(client).execute("SELECT focus_topic FROM result").fetchone()[0] == "geometry"
    assert post_result(client, focus_topic="astrology").status_code == 422


def test_shorthand_errors(client):  # TC-004
    post_result(client)
    r = client.post("/log/errors", data={"text": "3 geometry careless, 2 data interpretation content"})
    assert r.status_code == 303
    rows = [tuple(x) for x in conn_of(client).execute("SELECT topic,error_type FROM error_entry ORDER BY id")]
    assert rows == [("geometry", "careless")] * 3 + [("data interpretation", "content_gap")] * 2


def test_bad_shorthand_rejected(client):  # TC-005
    r = client.post("/log/errors", data={"text": "3 geometry careless, banana"})
    assert r.status_code == 422 and "banana" in r.text
    assert conn_of(client).execute("SELECT COUNT(*) FROM error_entry").fetchone()[0] == 0


def test_session_upsert(client):  # TC-006
    d = date.today().isoformat()
    client.post("/log/session", data={"date": d, "minutes": "30", "completed": "on"})
    client.post("/log/session", data={"date": d, "minutes": "60", "completed": "on"})
    rows = conn_of(client).execute("SELECT minutes FROM study_session").fetchall()
    assert len(rows) == 1 and rows[0][0] == 60


def test_report_import_prefills_only(client):  # TC-007
    txt = "Verbal Reasoning 156\nQuantitative Reasoning 160\nAnalytical Writing 4.0\nQuant section 1: 9/12\nVerbal section 1: 7/12"
    r = client.post("/log/import", data={"report": txt})
    assert r.status_code == 200 and 'value="160"' in r.text and 'value="9"' in r.text
    assert conn_of(client).execute("SELECT COUNT(*) FROM result").fetchone()[0] == 0
    assert client.post("/log/import", data={"report": "hello"}).status_code == 422


def test_log_defaults(client):  # TC-008
    html = client.get("/log").text
    assert f'value="{date.today().isoformat()}"' in html and "autofocus" in html
