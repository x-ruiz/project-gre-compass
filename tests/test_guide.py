import io
from pathlib import Path

import pytest

from app import ai, guide
from tests.helpers import FakeAI

PDF = b"%PDF-1.4\n/Type /Page\n"
GOOD = {"question_ref": "OG Q12", "topic": "algebra", "what_happened": "expanded both brackets before spotting a common factor",
        "deep_cause": "carried complex algebra instead of simplifying first", "pattern": "Simplify-Late", "trigger": "two related brackets", "rule": "Factor before expanding"}
SHEET = {"top_rules": ["Factor first"], "before_each_question": ["Underline what is asked"],
         "by_pattern": [{"pattern": "simplify-late", "trigger": "related brackets", "rule": "factor first", "example": "OG Q12"}], "formulas": [], "pacing": ["2 min cap"]}


def out(*entries):
    return {"entries": list(entries), "sheet": SHEET}


@pytest.fixture
def conn(client):
    return client.app.state.conn


def run(client, fake, files=None, lessons=""):
    client.app.state.ai_client = lambda: fake
    return client.post("/coach/guide", data={"lessons": lessons}, files=[("files", ("q.pdf", io.BytesIO(PDF), "application/pdf"))] if files is None else files,
                       follow_redirects=False)


def test_analyze_stores_entries_and_sheet(client, conn):  # TC-001, TC-009 shape
    fake = FakeAI(out(GOOD))
    assert run(client, fake).status_code == 303
    assert guide.skill_text()[:20] in fake.calls[0][0] and fake.images
    assert conn.execute("SELECT pattern FROM guide_entry").fetchone()[0] == "simplify-late"
    assert "simplify-late" in client.get("/guide").text


def test_shallow_cause_retries_then_stores_nothing(client, conn):  # TC-002
    bad = {**GOOD, "deep_cause": "added wrong"}
    fake = FakeAI(out(bad))
    r = run(client, fake)
    assert r.status_code == 502 and len(fake.calls) == 2 and "Fix these problems" in fake.calls[1][1]
    assert conn.execute("SELECT COUNT(*) FROM guide_entry").fetchone()[0] == 0


def test_patterns_reused_and_counted(client, conn):  # TC-003, TC-005
    run(client, FakeAI(out(GOOD)))
    fake = FakeAI(out(GOOD))
    run(client, fake)
    assert "simplify-late" in fake.calls[0][1]
    assert guide.latest_sheet(conn)["by_pattern"][0]["count"] == 2
    assert conn.execute("SELECT COUNT(*) FROM guide_sheet").fetchone()[0] == 2


def test_lessons_verbatim(client, conn):  # TC-004
    run(client, FakeAI(out()), files=[], lessons="Plug in numbers first\nRead the unit")
    assert [r[0] for r in conn.execute("SELECT lesson FROM guide_entry WHERE kind='lesson'")] == ["Plug in numbers first", "Read the unit"]


def test_markdown_and_delete_rebuild(client, conn):  # TC-006, TC-007
    run(client, FakeAI(out(GOOD)), lessons="Factor first")
    md = client.get("/guide.md")
    assert "Top rules" in md.text and "simplify-late" in md.text and "Factor first" in md.text
    eid = conn.execute("SELECT id FROM guide_entry WHERE kind='mistake'").fetchone()[0]
    client.post(f"/guide/entry/{eid}/delete")
    assert run(client, FakeAI(out()), files=[]).status_code == 303
    assert guide.latest_sheet(conn)["by_pattern"][0]["count"] == 0


def test_no_input_no_entries(client, conn):  # TC-008
    r = run(client, FakeAI(out()), files=[])
    assert r.status_code == 422 and conn.execute("SELECT COUNT(*) FROM guide_sheet").fetchone()[0] == 0


def test_usage_purpose(): # TC-009
    assert guide.GUIDE_TOOL["name"] == "submit_guide"


def test_vendored_skill_matches():  # TC-010
    src = Path(__file__).resolve().parents[3] / "playground-ai-engineering/skills/gre-study-guide/SKILL.md"
    if src.exists():
        assert src.read_text() == guide.SKILL_PATH.read_text()


def test_missing_key(client, conn):  # TC-011
    def boom():
        raise ai.MissingKey("no key")
    client.app.state.ai_client = boom
    r = client.post("/coach/guide", data={"lessons": "x"})
    assert r.status_code == 503 and conn.execute("SELECT COUNT(*) FROM guide_entry").fetchone()[0] == 0


def test_lessons_found_in_pdf(client, conn):  # TC-012
    run(client, FakeAI({**out(GOOD), "lessons_found": ["Plug in numbers first"]}), lessons="Read the unit")
    assert [r[0] for r in conn.execute("SELECT lesson FROM guide_entry WHERE kind='lesson' ORDER BY id")] == ["Read the unit", "Plug in numbers first"]


TIP = {"question_ref": "OG Q7", "topic": "algebra", "what_you_did": "solved the equation fully", "faster_way": "plug in the answer choices", "seconds_saved": 45}


def test_tips_stored_and_shown(client, conn):  # TC-001, TC-004, TC-005
    sheet = {**SHEET, "faster_methods": ["Back-solve when choices are numbers"]}
    run(client, FakeAI({"entries": [], "tips": [TIP], "lessons_found": [], "sheet": sheet}))
    assert conn.execute("SELECT seconds_saved FROM guide_tip").fetchone()[0] == 45
    page = client.get("/guide").text
    assert "plug in the answer choices" in page and "Back-solve" in page and "Faster methods" in client.get("/guide.md").text
    assert "tips" in guide.GUIDE_TOOL["input_schema"]["properties"] and "105 s" in guide.skill_text()


def test_bad_tip_rejected_and_delete(client, conn):  # TC-002, TC-003
    r = run(client, FakeAI({"entries": [], "tips": [{**TIP, "seconds_saved": 0}], "lessons_found": [], "sheet": SHEET}))
    assert r.status_code == 502 and conn.execute("SELECT COUNT(*) FROM guide_tip").fetchone()[0] == 0
    run(client, FakeAI({"entries": [], "tips": [TIP], "lessons_found": [], "sheet": SHEET}))
    tid = conn.execute("SELECT id FROM guide_tip").fetchone()[0]
    client.post(f"/guide/tip/{tid}/delete")
    assert conn.execute("SELECT COUNT(*) FROM guide_tip").fetchone()[0] == 0
