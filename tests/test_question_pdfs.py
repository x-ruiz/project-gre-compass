from pathlib import Path

from app import metrics
from .conftest import conn_of
from .helpers import FakeAI
from .test_unified import OUT, PNG, form_from, go

PDF = b"%PDF-1.4\n1 0 obj<</Type/Page>>endobj\n%%EOF"


def up(c, fake, qfiles=(), **data):
    c.app.state.ai_client = lambda: fake
    files = [("files", ("a.png", PNG, "image/png")), *[("question_files", (f"q{i}.pdf", q, "application/pdf")) for i, q in enumerate(qfiles)]]
    return c.post("/log/smart", files=files, data=data)


def test_question_pdf_sent_in_one_call_and_named(seeded):  # TC-001, TC-002
    fake = FakeAI(OUT)
    r = up(seeded, fake, [PDF])
    assert r.status_code == 200 and len(fake.calls) == 1
    assert "QUESTION PDFs" in fake.calls[0][1] and "first 1 attached" in fake.calls[0][1]


def test_saved_sets_list_question_pdf(seeded):  # TC-003
    up(seeded, FakeAI(OUT), [PDF])
    seeded.post("/log/smart/save", data=form_from())
    c = conn_of(seeded)
    q = c.execute("SELECT question_path FROM artifact WHERE result_id IS NOT NULL").fetchone()[0]
    assert q and q.endswith(".pdf") and (Path(seeded.app.state.data_dir) / "uploads" / q).is_file()
    rid = c.execute("SELECT id FROM result WHERE source='entry'").fetchone()[0]
    assert "Questions" in seeded.get(f"/sets/{rid}").text


def test_add_later_without_model(seeded):  # TC-004
    seeded.post("/log/result", data={"date": "2026-01-02", "type": "practice_set", "quant1_correct": "5", "quant1_total": "8"})
    rid = conn_of(seeded).execute("SELECT id FROM result WHERE source='entry'").fetchone()[0]
    r = seeded.post(f"/log/result/{rid}/questions", files=[("question_files", ("q.pdf", PDF, "application/pdf"))])
    assert r.status_code == 303
    assert conn_of(seeded).execute("SELECT question_path FROM artifact WHERE result_id=?", (rid,)).fetchone()[0].endswith(".pdf")


def test_non_pdf_question_file_rejected(seeded):  # TC-005
    fake = FakeAI(OUT)
    seeded.app.state.ai_client = lambda: fake
    r = seeded.post("/log/smart", files=[("question_files", ("q.png", PNG, "image/png"))])
    assert r.status_code == 422 and not fake.calls
    assert conn_of(seeded).execute("SELECT COUNT(*) FROM artifact").fetchone()[0] == 0


def test_delete_set_removes_files(seeded):  # TC-006
    up(seeded, FakeAI(OUT), [PDF])
    seeded.post("/log/smart/save", data=form_from())
    c = conn_of(seeded)
    rid = c.execute("SELECT result_id FROM artifact WHERE result_id IS NOT NULL").fetchone()[0]
    uploads = Path(seeded.app.state.data_dir) / "uploads"
    assert list(uploads.iterdir())
    assert seeded.post(f"/log/result/{rid}/delete").status_code == 303
    assert not list(uploads.iterdir())


# ---- Spec 29 ----

def mk(c, label, correct, total, misses, kind="practice_set", secs=None):
    from app import entry
    clean = {"date": "2026-01-05", "type": kind, "label": label, "focus_topic": None, "scaled_quant": None, "scaled_verbal": None, "scaled_writing": None,
             "sections": [{"section": "quant", "n": 1, "correct": correct, "total": total, "unanswered": 0, "seconds": secs}],
             "errors": misses}
    return entry.save_result(c, clean)


def late(n, total=15):
    return ("algebra", "careless", "slip", n, total)


def test_numbers_stored(seeded):  # TC-001
    go(seeded, FakeAI({**OUT, "sets": [{**OUT["sets"][0], "misses": [{**OUT["sets"][0]["misses"][0], "question_number": 4}]}]}))
    f = form_from(n=1); f["s0_m0_qn"] = "4"
    seeded.post("/log/smart/save", data=f)
    assert conn_of(seeded).execute("SELECT q_number, q_total FROM error_entry").fetchone()[:] == (4, 15)


def test_position_buckets_and_exclusion(seeded):  # TC-002, TC-003
    c = conn_of(seeded)
    mk(c, "a", 9, 15, [late(n) for n in (11, 12, 13, 14, 15)])
    mk(c, "b", 14, 15, [("algebra", "careless", "slip", None, None)])  # unnumbered: excluded
    p = metrics.position_stats(c)
    assert p["sets"] == 1 and p["misses"] == 5
    f, m, l = p["buckets"]
    assert l["misses"] == 5 and f["misses"] == 0 and l["questions"] == 5 and l["rate"] == 100 and f["rate"] == 0


def test_timed_pace_and_b2b(seeded):  # TC-004, TC-005
    c = conn_of(seeded)
    mk(c, "t", 6, 12, [late(3, 12), late(4, 12), late(9, 12)], kind="timed_set", secs=12 * 120)
    mk(c, "u", 11, 12, [], kind="practice_set", secs=12 * 60)
    tm = {x["label"]: x for x in metrics.timed_split(c)}
    assert tm["Timed"]["pct"] == 50 and tm["Untimed"]["pct"] == 92
    pace = {x["label"]: x for x in metrics.pace_split(c)}
    assert pace["Over budget"]["pct"] == 50 and pace["Within budget"]["pct"] == 92
    assert metrics.back_to_back(c) == {"misses": 3, "adjacent": 2, "pct": 67}


def test_no_finding_below_minimum(seeded):  # TC-006
    c = conn_of(seeded)
    mk(c, "a", 12, 15, [late(13), late(14), late(15)])
    assert metrics.insights(c)["notes"] == []


def test_insights_page_renders(seeded):  # TC-007
    assert seeded.get("/insights").status_code == 200
    c = conn_of(seeded)
    mk(c, "a", 7, 15, [late(n) for n in (1, 11, 12, 13, 14, 15, 9, 10)])
    r = seeded.get("/insights")
    assert r.status_code == 200 and "last third" in r.text
