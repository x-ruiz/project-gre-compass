from datetime import date, timedelta

import pytest

from app import ai, plan_store
from .conftest import conn_of
from .helpers import FakeAI, make_plan

TODAY = date.today()
TEST = TODAY + timedelta(days=21)


@pytest.fixture
def pc(seeded):
    c = conn_of(seeded)
    c.execute("UPDATE profile SET test_date=?", (TEST.isoformat(),)); c.commit()
    return seeded


def use(client, fake):
    client.app.state.ai_client = lambda: fake


def test_generate_stores_active(pc):  # TC-001
    use(pc, FakeAI(make_plan(TODAY, TEST)))
    assert pc.post("/plan/generate").status_code == 303
    assert plan_store.get_active(conn_of(pc)) is not None


def test_missing_date_retries_then_fails(pc):  # TC-002
    bad = make_plan(TODAY, TEST)
    bad["weeks"][0]["days"].pop(1)
    fake = FakeAI(bad)
    use(pc, fake)
    r = pc.post("/plan/generate")
    assert r.status_code == 502 and len(fake.calls) == 2
    assert plan_store.get_active(conn_of(pc)) is None
    assert "must appear exactly once" in fake.calls[1][1]


def test_long_weekday_rejected(pc):  # TC-003
    p = make_plan(TODAY, TEST)
    wd = next(d for w in p["weeks"] for d in w["days"] if d["kind"] == "study" and date.fromisoformat(d["date"]).weekday() < 5)
    wd["minutes"] = 90
    assert any("exactly 60" in v for v in ai.validate_plan(p, TODAY, TEST))


def test_needs_two_practice_tests(pc):  # TC-004
    p = make_plan(TODAY, TEST)
    n = 0
    for w in p["weeks"]:
        for d in w["days"]:
            if d["kind"] == "practice_test":
                n += 1
                if n == 2:
                    d.update(kind="study", minutes=60 if date.fromisoformat(d["date"]).weekday() < 5 else 45)
    assert any("two practice tests" in v for v in ai.validate_plan(p, TODAY, TEST))


def test_regenerate_keeps_history(pc):  # TC-005
    use(pc, FakeAI(make_plan(TODAY, TEST)))
    pc.post("/plan/generate"); pc.post("/plan/generate")
    rows = conn_of(pc).execute("SELECT active FROM plan ORDER BY id").fetchall()
    assert [r[0] for r in rows] == [0, 1]


def test_no_key(pc, monkeypatch):  # TC-006
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    pc.app.state.ai_client = ai.default_client
    r = pc.post("/plan/generate")
    assert r.status_code == 503 and "ANTHROPIC_API_KEY" in r.text
    assert conn_of(pc).execute("SELECT COUNT(*) FROM plan").fetchone()[0] == 0


def test_client_error_keeps_previous(pc):  # TC-007
    use(pc, FakeAI(make_plan(TODAY, TEST)))
    pc.post("/plan/generate")
    use(pc, FakeAI(ai.AIError("boom")))
    assert pc.post("/plan/generate").status_code == 502
    assert plan_store.get_active(conn_of(pc)) is not None


def test_prompt_contents(pc):  # TC-008
    fake = FakeAI(make_plan(TODAY, TEST))
    use(pc, fake)
    pc.post("/plan/generate")
    system, user = fake.calls[0]
    assert "Include every calendar date" in system and "Never invent or generate practice questions" in system
    assert "realistic, not optimistic" in system and TEST.isoformat() in user and "Sample Learner" in user
