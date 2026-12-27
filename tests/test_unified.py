import json
from datetime import date, timedelta

from app import ai, entry, metrics
from .conftest import conn_of
from .helpers import FakeAI

TODAY = date.today().isoformat()
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
MISS = {"question_ref": "PS 3 #4", "topic": "algebra", "cause": "method_choice", "what_happened": "expanded both brackets",
        "deep_cause": "carried complex algebra instead of simplifying first", "pattern": "simplify-late", "trigger": "related brackets", "rule": "Factor before expanding"}
SET = {"source": "OG PS 3", "date": "", "section": "quant", "kind": "practice_set", "total": 15, "correct": 13, "unanswered": 0, "minutes": 24,
       "topics": [{"topic": "algebra", "correct": 6, "total": 8}, {"topic": "geometry", "correct": 7, "total": 7}], "misses": [MISS, {**MISS, "question_ref": "PS 3 #9", "cause": "slip", "topic": "geometry"}]}
TIP = {"question_ref": "PS 3 #2", "topic": "algebra", "what_you_did": "solved fully", "faster_way": "plug in choices", "seconds_saved": 40}
SHEET = {"top_rules": ["Factor first"], "before_each_question": ["Underline the ask"], "by_pattern": [], "faster_methods": [], "formulas": [], "pacing": []}
OUT = {"sets": [SET], "insights": ["slow on algebra"], "tips": [TIP], "lessons_found": ["Plug in numbers first"], "sheet": SHEET}


def go(c, fake, **data):
    c.app.state.ai_client = lambda: fake
    return c.post("/log/smart", files=[("files", ("a.png", PNG, "image/png"))], data=data)


def form_from(html_set=0, n=2):
    f = {"artifact_id": "1", "n_sets": "1", "s0_keep": "1", "s0_source": "OG PS 3", "s0_date": TODAY, "s0_section": "quant", "s0_kind": "practice_set",
         "s0_total": "15", "s0_correct": "13", "s0_unanswered": "0", "s0_minutes": "24", "s0_topics": "algebra 6/8\ngeometry 7/7", "s0_errors": "", "s0_nm": str(n)}
    for j, m in enumerate([MISS, {**MISS, "question_ref": "PS 3 #9", "cause": "slip", "topic": "geometry"}][:n]):
        f.update({f"s0_m{j}_keep": "1", f"s0_m{j}_ref": m["question_ref"], f"s0_m{j}_topic": m["topic"], f"s0_m{j}_cause": m["cause"], f"s0_m{j}_what": m["what_happened"],
                  f"s0_m{j}_deep": m["deep_cause"], f"s0_m{j}_rule": m["rule"], f"s0_m{j}_pattern": m["pattern"], f"s0_m{j}_trigger": m["trigger"]})
    return f


def test_single_call_draft_with_misses(seeded):  # TC-001
    fake = FakeAI(OUT)
    r = go(seeded, fake, lessons="Read the unit")
    assert len(fake.calls) == 1 and r.status_code == 200
    assert "PS 3 #4" in r.text and "1 faster-method tip" in r.text and "2 lessons" in r.text
    assert "Deep reason" not in r.text and "s0_m0_deep" in r.text  # reasons are carried, not edited
    assert "Read the unit" in fake.calls[0][1]


def test_save_stores_everything(seeded):  # TC-002, TC-003, TC-004
    go(seeded, FakeAI(OUT), lessons="Read the unit")
    r = seeded.post("/log/smart/save", data=form_from())
    assert r.status_code == 303
    c = conn_of(seeded)
    assert sorted(x[0] for x in c.execute("SELECT cause FROM error_entry")) == ["method_choice", "slip"]
    assert c.execute("SELECT COUNT(*) FROM topic_result").fetchone()[0] == 2
    assert c.execute("SELECT COUNT(*) FROM guide_entry WHERE kind='mistake' AND result_id IS NOT NULL").fetchone()[0] == 2
    assert sorted(x[0] for x in c.execute("SELECT lesson FROM guide_entry WHERE kind='lesson'")) == ["Plug in numbers first", "Read the unit"]
    assert c.execute("SELECT COUNT(*) FROM guide_tip").fetchone()[0] == 1 and c.execute("SELECT COUNT(*) FROM guide_sheet").fetchone()[0] == 1
    assert c.execute("SELECT result_id FROM artifact").fetchone()[0] is not None


def test_shallow_reason_blocks(seeded):  # TC-005
    bad = {**OUT, "sets": [{**SET, "misses": [{**MISS, "deep_cause": "careless"}]}]}
    r = go(seeded, FakeAI(bad))
    assert r.status_code == 502 and conn_of(seeded).execute("SELECT COUNT(*) FROM artifact").fetchone()[0] == 0


def test_unticked_miss_not_saved(seeded):  # TC-006
    go(seeded, FakeAI(OUT))
    f = form_from()
    del f["s0_m1_keep"]
    seeded.post("/log/smart/save", data=f)
    assert conn_of(seeded).execute("SELECT COUNT(*) FROM error_entry").fetchone()[0] == 1


def test_delete_result_cascades(seeded):  # TC-007
    go(seeded, FakeAI(OUT))
    seeded.post("/log/smart/save", data=form_from())
    c = conn_of(seeded)
    rid = c.execute("SELECT id FROM result WHERE source='entry'").fetchone()[0]
    entry.delete_result(c, rid)
    assert all(c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] == 0 for t in ("error_entry", "guide_entry", "guide_tip"))


def test_sparse_reply_ok(seeded):  # TC-008
    sparse = {"sets": [{k: v for k, v in SET.items() if k != "misses"}], "insights": []}
    r = go(seeded, FakeAI(sparse))
    assert r.status_code == 200
    f = form_from(n=0)
    assert seeded.post("/log/smart/save", data=f).status_code == 303


def test_cause_metrics_and_legacy(seeded):  # Spec 21
    c = conn_of(seeded)
    d = date.today().isoformat()
    c.execute("INSERT INTO error_entry (date,topic,error_type,cause) VALUES (?,?,?,?)", (d, "algebra", "content_gap", "trap"))
    c.execute("INSERT INTO error_entry (date,topic,error_type) VALUES (?,?,?)", (d, "algebra", "careless"))
    c.commit()
    share = {x["cause"]: x["n"] for x in metrics.cause_share(c, date.today())}
    assert share == {"trap": 1, "slip": 1}
    assert metrics.weekly_causes(c)[-1]["total"] == 2


def test_strengths_and_accuracy(seeded):  # Spec 21 / 22
    c = conn_of(seeded)
    d = date.today().isoformat()
    cur = c.execute("INSERT INTO result (date,type,source,label) VALUES (?,?,?,?)", (d, "practice_set", "entry", "x"))
    rid = cur.lastrowid
    c.execute("INSERT INTO section_result (result_id,section,n,correct,total,unanswered,seconds) VALUES (?,?,?,?,?,?,?)", (rid, "quant", 1, 17, 20, 0, None))
    c.execute("INSERT INTO topic_result (result_id,topic,correct,total) VALUES (?,?,?,?)", (rid, "geometry", 17, 20))
    c.commit()
    assert any("Geometry" in s for s in metrics.strengths(c, date.today()))
    assert metrics.accuracy_trend(c, date.today())["pct"] == 85


def test_no_estimated_scores(seeded):  # TC-001/TC-003 Spec 22
    c = conn_of(seeded)
    cur = c.execute("INSERT INTO result (date,type,source,label) VALUES (?,?,?,?)", (date.today().isoformat(), "practice_set", "entry", "x"))
    c.execute("INSERT INTO section_result (result_id,section,n,correct,total,unanswered,seconds) VALUES (?,?,?,?,?,?,?)", (cur.lastrowid, "quant", 1, 15, 15, 0, None))
    c.commit()
    assert all(not p["est"] for p in metrics.score_series(c, "quant")) and len(metrics.score_series(c, "quant")) <= 1
    html = seeded.get("/").text
    assert "Why I miss questions" in html and "Accuracy, last 14 days" in html and "100%" in html


def test_guide_out_of_coach(seeded):  # Spec 23
    assert "Study guide" not in seeded.get("/coach").text and 'href="/guide"' in seeded.get("/").text
    from app import ai
    def boom():
        raise ai.MissingKey("no key")
    seeded.app.state.ai_client = boom
    r = seeded.post("/coach/guide", data={"lessons": "x"})
    assert r.status_code == 503 and "Test-day sheet" in r.text


FIX = {**MISS, "cause": "misread", "what_happened": "mis-copied the constraint", "deep_cause": "skipped re-reading the stem before committing to a method",
       "pattern": "stem-recheck", "rule": "Re-read the stem after setting up"}


def saved(seeded):
    go(seeded, FakeAI(OUT))
    seeded.post("/log/smart/save", data=form_from())
    return conn_of(seeded), conn_of(seeded).execute("SELECT id FROM guide_entry WHERE kind='mistake' ORDER BY id").fetchone()[0]


def test_reassess_updates_entry_and_error(seeded):  # Spec 24 TC-001, TC-003, TC-004
    c, eid = saved(seeded)
    seeded.app.state.ai_client = lambda: FakeAI(FIX)
    r = seeded.post(f"/guide/entry/{eid}/reassess", data={"note": "I did plug in; I mis-copied the constraint"})
    assert r.status_code == 303
    e = c.execute("SELECT * FROM guide_entry WHERE id=?", (eid,)).fetchone()
    assert e["pattern"] == "stem-recheck" and "mis-copied" in e["user_note"]
    assert c.execute("SELECT cause FROM error_entry WHERE guide_entry_id=?", (eid,)).fetchone()[0] == "misread"
    fake = FakeAI(OUT)
    go(seeded, fake)
    assert "mis-copied the constraint" in fake.calls[0][1]


def test_reassess_learner_cause_wins(seeded):  # TC-002
    c, eid = saved(seeded)
    seeded.app.state.ai_client = lambda: FakeAI(FIX)
    seeded.post(f"/guide/entry/{eid}/reassess", data={"note": "I did not know the formula", "cause": "concept_gap"})
    assert c.execute("SELECT cause FROM error_entry WHERE guide_entry_id=?", (eid,)).fetchone()[0] == "concept_gap"


def test_reassess_failures_change_nothing(seeded):  # TC-005, TC-006
    c, eid = saved(seeded)
    fake = FakeAI({**FIX, "deep_cause": "careless"})
    seeded.app.state.ai_client = lambda: fake
    r = seeded.post(f"/guide/entry/{eid}/reassess", data={"note": "x"})
    assert r.status_code == 502 and c.execute("SELECT pattern FROM guide_entry WHERE id=?", (eid,)).fetchone()[0] == "simplify-late"
    empty = FakeAI(FIX)
    seeded.app.state.ai_client = lambda: empty
    assert seeded.post(f"/guide/entry/{eid}/reassess", data={"note": "  "}).status_code == 422 and not empty.calls


def test_topics_that_cannot_fit_are_cleared(seeded):  # Spec 30 TC-001, TC-002
    bad = {**OUT, "sets": [{**SET, "topics": [{"topic": "algebra", "correct": 9, "total": 12}, {"topic": "geometry", "correct": 7, "total": 7}]}]}
    r = go(seeded, FakeAI(bad))
    assert r.status_code == 200 and "did not add up" in r.text
    r = go(seeded, FakeAI(OUT))
    assert 'value="algebra"' in r.text or "selected" in r.text


def test_review_topic_rows_and_save(seeded):  # Spec 30 TC-004
    go(seeded, FakeAI(OUT))
    f = form_from()
    f.pop("s0_topics")
    f.update({"s0_nt": "3", "s0_t0_topic": "algebra", "s0_t0_correct": "6", "s0_t0_total": "8", "s0_t1_topic": "geometry", "s0_t1_correct": "7", "s0_t1_total": "7",
              "s0_t2_topic": "", "s0_t2_correct": "", "s0_t2_total": ""})
    assert seeded.post("/log/smart/save", data=f).status_code == 303
    c = conn_of(seeded)
    assert c.execute("SELECT COUNT(*) FROM topic_result").fetchone()[0] == 2
    assert c.execute("SELECT deep_cause FROM guide_entry WHERE kind='mistake' ORDER BY id").fetchone()[0].startswith("carried complex algebra")


def test_insights_by_set(seeded):  # Spec 30 TC-005, TC-006, TC-007, TC-008
    assert "Analyze" in seeded.get("/log").text and "2 · The questions" in seeded.get("/log").text
    go(seeded, FakeAI(OUT))
    f = form_from(); f["s0_m0_qn"] = "4"; f["s0_m1_qn"] = "9"
    seeded.post("/log/smart/save", data=f)
    r = seeded.get("/insights?view=sets")
    assert r.status_code == 200 and "OG PS 3" in r.text and "Why each miss happened" in r.text and "carried complex algebra" in r.text
    d = metrics.set_detail(conn_of(seeded), conn_of(seeded).execute("SELECT id FROM result WHERE source='entry'").fetchone()[0])
    assert [c["n"] for c in d["strip"] if c["miss"]] == [4, 9] and len(d["strip"]) == 15
    assert "Misses by position" in seeded.get("/insights").text
    assert seeded.get("/insights?view=sets&set=9999").status_code == 200
