from datetime import date

from app import metrics
from .conftest import conn_of
from .test_unified import MISS, OUT, TODAY, SET, FakeAI, form_from, go


def two_section_form(n_sets=2, **extra):
    f = {"artifact_id": "1", "n_sets": str(n_sets), "insights": ""}
    for i, (sec, corr, tot) in enumerate([("quant", 11, 12), ("verbal", 10, 15)][:n_sets]):
        f.update({f"s{i}_keep": "1", f"s{i}_source": f"POWERPREP Test 1, Section {i + 3}", f"s{i}_date": TODAY, f"s{i}_section": sec, f"s{i}_kind": "practice_test",
                  f"s{i}_total": str(tot), f"s{i}_correct": str(corr), f"s{i}_unanswered": "0", f"s{i}_minutes": "", f"s{i}_topics": "", f"s{i}_errors": "",
                  f"s{i}_nm": "1", f"s{i}_m0_keep": "1", f"s{i}_m0_ref": f"Q{i}", f"s{i}_m0_qn": "2", f"s{i}_m0_topic": "algebra" if sec == "quant" else "geometry",
                  f"s{i}_m0_cause": "slip", f"s{i}_m0_what": "x", f"s{i}_m0_deep": "y", f"s{i}_m0_rule": "z", f"s{i}_m0_pattern": "p", f"s{i}_m0_trigger": "t"})
    f.update(extra)
    return f


def draft(c):
    out = {**OUT, "sets": [{**SET, "kind": "practice_test"}], "full_test": {"name": "POWERPREP Test 1", "date": "", "scaled_quant": 0, "scaled_verbal": 0}}
    go(c, FakeAI(out))


def test_sections_merge_into_one_result(seeded):  # TC-001
    draft(seeded)
    r = seeded.post("/log/smart/save", data=two_section_form(ft_name="POWERPREP Test 1"), follow_redirects=False)
    assert r.status_code == 303
    c = conn_of(seeded)
    rows = c.execute("SELECT * FROM result WHERE source='entry'").fetchall()
    assert len(rows) == 1 and rows[0]["label"] == "POWERPREP Test 1" and rows[0]["type"] == "practice_test"
    secs = [(s["section"], s["n"], s["total"]) for s in c.execute("SELECT * FROM section_result WHERE result_id=? ORDER BY id", (rows[0]["id"],))]
    assert secs == [("quant", 1, 12), ("verbal", 1, 15)]
    nums = [(e["q_number"], e["q_total"]) for e in c.execute("SELECT * FROM error_entry WHERE result_id=? ORDER BY id", (rows[0]["id"],))]
    assert nums == [(2, 27), (14, 27)]  # second section's question 2 follows the 12 questions before it


def test_scaled_scores_drive_latest_and_trend(seeded):  # TC-002
    draft(seeded)
    seeded.post("/log/smart/save", data=two_section_form(ft_name="POWERPREP Test 1", ft_quant="165", ft_verbal="161", ft_writing="4.5"))
    c = conn_of(seeded)
    b = metrics.best_scores(c, date.today())
    assert b["quant"]["best"] == 165 and b["verbal"]["best"] == 161
    assert [p["score"] for p in metrics.score_series(c, "quant")][-1] == 165
    assert "Q 165" in seeded.get("/").text


def test_bad_scaled_score_blocks_save(seeded):  # TC-002
    draft(seeded)
    r = seeded.post("/log/smart/save", data=two_section_form(ft_quant="99"))
    assert r.status_code == 422 and "full test" in r.text
    assert conn_of(seeded).execute("SELECT COUNT(*) FROM result WHERE source='entry'").fetchone()[0] == 0


def test_add_scores_later(seeded):  # TC-003
    draft(seeded)
    seeded.post("/log/smart/save", data=two_section_form())
    c = conn_of(seeded)
    rid = c.execute("SELECT id FROM result WHERE source='entry'").fetchone()[0]
    assert "Official scaled scores" in seeded.get(f"/sets/{rid}").text
    assert seeded.post(f"/sets/{rid}/scores", data={"quant": "99"}).status_code == 422
    assert seeded.post(f"/sets/{rid}/scores", data={"quant": "160", "verbal": "158"}, follow_redirects=False).status_code == 303
    assert tuple(c.execute("SELECT scaled_quant, scaled_verbal FROM result WHERE id=?", (rid,)).fetchone()) == (160, 158)
    assert "Q 160" in seeded.get("/sets").text


def test_practice_set_untouched_beside_test(seeded):  # TC-004
    draft(seeded)
    f = two_section_form(2)
    f.update({"n_sets": "3", "s2_keep": "1", "s2_source": "OG Set", "s2_date": TODAY, "s2_section": "quant", "s2_kind": "practice_set", "s2_total": "10", "s2_correct": "8",
              "s2_unanswered": "0", "s2_minutes": "", "s2_topics": "", "s2_errors": "", "s2_nm": "0"})
    seeded.post("/log/smart/save", data=f)
    kinds = sorted(r["type"] for r in conn_of(seeded).execute("SELECT type FROM result WHERE source='entry'"))
    assert kinds == ["practice_set", "practice_test"]


REPORT = "Verbal Reasoning Score 158\nQuantitative Reasoning Score 163\nAnalytical Writing Score 4.5"


def draft_page(c, ft, **data):
    out = {**OUT, "sets": [{**SET, "kind": "practice_test"}], "full_test": ft}
    return go(c, FakeAI(out), **data).text


def test_scaled_scores_prefilled_from_model(seeded):  # TC-001 (Spec 38)
    t = draft_page(seeded, {"name": "POWERPREP Test 1", "date": "", "scaled_quant": 163, "scaled_verbal": 158, "scaled_writing": 4.5})
    assert 'name="ft_quant" inputmode="numeric" placeholder="130–170" value="163"' in t and 'value="158"' in t and "read from your upload" in t


def test_scaled_scores_from_pasted_report(seeded):  # TC-002
    t = draft_page(seeded, {"name": "T", "date": "", "scaled_quant": 0, "scaled_verbal": 0}, text=REPORT)
    assert 'placeholder="130–170" value="163"' in t and 'placeholder="0–6" value="4.5"' in t


def test_invalid_scaled_scores_dropped(seeded):  # TC-003
    t = draft_page(seeded, {"name": "T", "date": "", "scaled_quant": 15, "scaled_verbal": 200, "scaled_writing": 4.3})
    assert 'name="ft_quant" inputmode="numeric" placeholder="130–170" value=""' in t and "No score report was found" in t


def test_missing_report_notice(seeded):  # TC-004
    assert "No score report was found" in draft_page(seeded, {"name": "T", "date": ""})
