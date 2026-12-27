from .conftest import conn_of
from .test_unified import MISS, SET, TODAY, FakeAI, OUT, form_from, go


def save_one(c):
    go(c, FakeAI(OUT))
    r = c.post("/log/smart/save", data=form_from())
    assert r.status_code in (200, 303)


def test_sets_cards_grouped(seeded):  # TC-001, TC-002
    save_one(seeded)
    t = seeded.get("/sets").text
    assert "OG PS 3" in t and "Baseline diagnostic" in t
    assert 'class="gh">Tests and diagnostics ' in t and 'class="gh">Quant ' in t
    assert t.index("Tests and diagnostics") < t.index('class="gh">Quant ')


def test_set_breakdown(seeded):  # TC-003
    save_one(seeded)
    rid = conn_of(seeded).execute("SELECT id FROM result WHERE label='OG PS 3'").fetchone()[0]
    t = seeded.get(f"/sets/{rid}").text
    assert "Topic distribution" in t and "Why questions were missed" in t and "PS 3 #4" in t and "By section" in t


def test_unknown_set_redirects(seeded):  # TC-004
    r = seeded.get("/sets/9999", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/sets"


def test_baseline_notes_missing_data(seeded):  # TC-005
    rid = conn_of(seeded).execute("SELECT id FROM result WHERE source='seed'").fetchone()[0]
    t = seeded.get(f"/sets/{rid}").text
    assert "By section" in t and "No question-level data" in t


def test_manage_from_set_page(seeded):  # TC-003
    save_one(seeded)
    rid = conn_of(seeded).execute("SELECT id FROM result WHERE label='OG PS 3'").fetchone()[0]
    assert "Delete this set" in seeded.get(f"/sets/{rid}").text and "Delete this set" not in seeded.get("/sets/" + str(
        conn_of(seeded).execute("SELECT id FROM result WHERE source='seed'").fetchone()[0])).text
    r = seeded.post(f"/log/result/{rid}/delete?back=sets", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/sets"
