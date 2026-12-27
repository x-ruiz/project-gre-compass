import json
from datetime import date

from app import coach, smart
from .conftest import conn_of
from .helpers import FakeAI

TODAY = date.today().isoformat()
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
SET = {"source": "OG Quant PS 3", "date": "", "section": "quant", "kind": "practice_set", "total": 15, "correct": 11, "unanswered": 0,
       "minutes": 24, "topics": [{"topic": "geometry", "correct": 5, "total": 7}, {"topic": "algebra", "correct": 6, "total": 8}],
       "errors": [{"topic": "geometry", "error_type": "careless"}, {"topic": "algebra", "error_type": "content_gap"}]}
OUT = {"sets": [SET], "insights": ["ran out of time on the last three"]}


def use(c, fake):
    c.app.state.ai_client = lambda: fake


def upload(c, files=((("files", ("a.png", PNG, "image/png")),)), text=""):
    return c.post("/log/smart", files=list(files), data={"text": text})


def test_upload_stores_evidence_and_shows_draft(seeded):  # TC-001
    fake = FakeAI(OUT)
    use(seeded, fake)
    r = upload(seeded)
    assert r.status_code == 200 and "Check what was found" in r.text and "OG Quant PS 3" in r.text
    assert len(fake.images) == 1 and fake.images[0][0] == "image/png"
    c = conn_of(seeded)
    art = c.execute("SELECT * FROM artifact").fetchone()
    assert art["result_id"] is None and (seeded.app.state.data_dir / "uploads" / art["path"]).is_file()


def test_non_image_rejected(seeded):  # TC-002
    use(seeded, FakeAI(OUT))
    r = upload(seeded, files=[("files", ("x.png", b"not an image at all", "image/png"))])
    assert r.status_code == 422 and "PNG" in r.text
    assert conn_of(seeded).execute("SELECT COUNT(*) FROM artifact").fetchone()[0] == 0


def test_review_lists_every_set(seeded):  # TC-003
    two = {"sets": [SET, {**SET, "source": "OG Verbal PS 1", "section": "verbal"}], "insights": []}
    use(seeded, FakeAI(two))
    html = upload(seeded).text
    assert "OG Verbal PS 1" in html and html.count("Save this set") == 2


def save_form(aid, **kw):
    f = {"artifact_id": str(aid), "n_sets": "1", "s0_keep": "1", "s0_source": "OG Quant PS 3", "s0_date": TODAY, "s0_section": "quant",
         "s0_kind": "practice_set", "s0_total": "15", "s0_correct": "11", "s0_unanswered": "0", "s0_minutes": "24",
         "s0_topics": "geometry 5/7\nalgebra 6/8", "s0_errors": "1 geometry careless\n1 algebra content", "insights": "ran out of time on the last three"}
    f.update(kw)
    return f


def test_edited_value_is_what_gets_saved(seeded):  # TC-004
    use(seeded, FakeAI(OUT)); upload(seeded)
    aid = conn_of(seeded).execute("SELECT id FROM artifact").fetchone()[0]
    assert seeded.post("/log/smart/save", data=save_form(aid, s0_correct="12")).status_code == 303
    assert conn_of(seeded).execute("SELECT correct FROM section_result WHERE section='quant' AND result_id IN (SELECT id FROM result WHERE source='entry')").fetchone()[0] == 12


def test_confirm_saves_topics_and_errors_and_links_evidence(seeded):  # TC-005, TC-006
    use(seeded, FakeAI(OUT)); upload(seeded)
    c = conn_of(seeded)
    aid = c.execute("SELECT id FROM artifact").fetchone()[0]
    seeded.post("/log/smart/save", data=save_form(aid))
    assert sorted(tuple(r) for r in c.execute("SELECT topic,correct,total FROM topic_result")) == [("algebra", 6, 8), ("geometry", 5, 7)]
    assert sorted(tuple(r) for r in c.execute("SELECT topic,error_type FROM error_entry")) == [("algebra", "content_gap"), ("geometry", "careless")]
    art = c.execute("SELECT * FROM artifact").fetchone()
    assert art["result_id"] is not None
    html = seeded.get(f"/sets/{art['result_id']}").text
    assert f"/uploads/{art['path']}" in html
    assert seeded.get(f"/uploads/{art['path']}").status_code == 200


def test_insights_reach_coach_snapshot(seeded):  # TC-007
    use(seeded, FakeAI(OUT)); upload(seeded)
    c = conn_of(seeded)
    seeded.post("/log/smart/save", data=save_form(c.execute("SELECT id FROM artifact").fetchone()[0]))
    assert smart.recent_insights(c)[0]["insights"] == ["ran out of time on the last three"]
    snap = coach.snapshot(c, date.today())
    assert "ran out of time on the last three" in json.dumps(snap["recent_notes"])


def test_no_key_and_nothing_found(seeded, monkeypatch):  # TC-008
    from app import ai
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    seeded.app.state.ai_client = ai.default_client
    assert upload(seeded).status_code == 503
    use(seeded, FakeAI({"sets": [], "insights": []}))
    assert upload(seeded).status_code == 422
    assert conn_of(seeded).execute("SELECT COUNT(*) FROM artifact").fetchone()[0] == 0


def test_unsafe_upload_names_404(seeded):  # TC-009
    for n in ("../gre.db", "x.png", "a" * 32 + ".exe", "%2e%2e%2fgre.db"):
        assert seeded.get(f"/uploads/{n}").status_code == 404


def test_placeholder_topics_are_skipped_not_an_error(seeded):  # Spec 17 TC-003
    use(seeded, FakeAI(OUT)); upload(seeded)
    c = conn_of(seeded)
    aid = c.execute("SELECT id FROM artifact").fetchone()[0]
    r = seeded.post("/log/smart/save", data=save_form(aid, s0_topics="other 15/15", s0_errors=""))
    assert r.status_code == 303
    assert c.execute("SELECT COUNT(*) FROM topic_result").fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM result WHERE source='entry'").fetchone()[0] == 1


def test_schema_has_no_catch_all_topic():  # Spec 17 TC-001
    topics = smart.IMPORT_TOOL["input_schema"]["properties"]["sets"]["items"]["properties"]["topics"]["items"]["properties"]["topic"]["enum"]
    assert "other" not in topics and "geometry" in topics
    assert "never invent a catch-all topic" in smart.SYSTEM


def test_extraction_prompt_carries_earlier_analysis(seeded):  # Spec 17 TC-002
    c = conn_of(seeded)
    seeded.post("/log/set", data={"date": TODAY, "section": "quant", "topic": "geometry", "source": "OG Quant PS 1", "correct": "8", "total": "10"})
    fake = FakeAI(OUT)
    use(seeded, fake)
    upload(seeded)
    prompt = fake.calls[0][1]
    assert "LEARNER CONTEXT" in prompt and "OG Quant PS 1" in prompt and "geometry" in prompt


def test_garbage_topic_is_still_an_error(seeded):  # Spec 17 TC-004
    use(seeded, FakeAI(OUT)); upload(seeded)
    aid = conn_of(seeded).execute("SELECT id FROM artifact").fetchone()[0]
    r = seeded.post("/log/smart/save", data=save_form(aid, s0_topics="astrology 1/2"))
    assert r.status_code == 422 and "could not read" in r.text
