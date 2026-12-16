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
    assert r.status_code == 303 and len(fake.calls) == 2
    assert "broke these rules twice" in pc.get("/schedule").text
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
    assert pc.post("/plan/generate").status_code == 303
    assert "The AI request failed" in pc.get("/schedule").text
    assert plan_store.get_active(conn_of(pc)) is not None


def test_prompt_contents(pc):  # TC-008
    fake = FakeAI(make_plan(TODAY, TEST))
    use(pc, fake)
    pc.post("/plan/generate")
    system, user = fake.calls[0]
    assert "Include every calendar date" in system and "Never invent or generate practice questions" in system
    assert "realistic, not optimistic" in system and TEST.isoformat() in user and "Sample Learner" in user


def test_progress_reported_while_running(pc):  # Spec 08 TC-001
    pc.app.state.plan_job.update(status="running", chars=3000, started=__import__("time").time() - 5)
    html = pc.get("/schedule").text
    assert "Writing your plan" in html and "3000 characters" in html and 'http-equiv="refresh"' in html
    j = pc.get("/plan/job").json()
    assert j["status"] == "running" and j["chars"] == 3000


def test_second_click_does_not_start_second_job(pc):  # Spec 08 TC-002
    fake = FakeAI(make_plan(TODAY, TEST))
    use(pc, fake)
    pc.app.state.plan_job.update(status="running")
    pc.post("/plan/generate")
    assert fake.calls == []


def test_job_done_status_and_unexpected_error(pc):  # Spec 08 TC-003
    use(pc, FakeAI(make_plan(TODAY, TEST)))
    pc.post("/plan/generate")
    assert pc.get("/plan/job").json()["status"] == "done"
    use(pc, FakeAI(RuntimeError("kaput")))
    pc.post("/plan/generate")
    j = pc.get("/plan/job").json()
    assert j["status"] == "error" and "kaput" in j["error"]


def test_threaded_job_completes(pc):  # Spec 08 TC-004
    import time
    pc.app.state.run_inline = False
    use(pc, FakeAI(make_plan(TODAY, TEST)))
    assert pc.post("/plan/generate").status_code == 303
    for _ in range(50):
        if pc.get("/plan/job").json()["status"] == "done":
            break
        time.sleep(0.1)
    assert pc.get("/plan/job").json()["status"] == "done" and plan_store.get_active(conn_of(pc)) is not None


def test_tool_schema_and_forced_call():  # Spec 05 §4.1 via structured output
    from app import ai
    assert ai.PLAN_TOOL["name"] == "submit_plan" and "weeks" in ai.PLAN_TOOL["input_schema"]["required"]
    kinds = ai.PLAN_TOOL["input_schema"]["properties"]["weeks"]["items"]["properties"]["days"]["items"]["properties"]["kind"]["enum"]
    assert set(kinds) == ai.KINDS


def test_truncated_reply_surfaces_clear_error(pc):
    use(pc, FakeAI(ai.AIError("the reply hit the output token limit and was cut off; try again")))
    pc.post("/plan/generate")
    assert "cut off" in pc.get("/schedule").text


def test_claude_client_reads_tool_input_and_reports_progress():
    from types import SimpleNamespace as NS
    from app import ai

    class Stream:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def __iter__(self):
            for part in ('{"a":', '1}'):
                yield NS(type="content_block_delta", delta=NS(type="input_json_delta", partial_json=part))
        def get_final_message(self):
            return NS(stop_reason="tool_use", content=[NS(type="tool_use", input={"a": 1})])

    c = ai.ClaudeClient.__new__(ai.ClaudeClient)
    seen = []
    kw = {}
    c._c = NS(messages=NS(stream=lambda **k: (kw.update(k), Stream())[1]))
    assert c.complete_json("s", "u", ai.PLAN_TOOL, on_progress=seen.append) == {"a": 1}
    assert seen == [5, 7] and kw["tool_choice"] == {"type": "tool", "name": "submit_plan"}


def test_claude_client_max_tokens_is_an_error():
    from types import SimpleNamespace as NS
    from app import ai

    class Stream:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def __iter__(self): return iter(())
        def get_final_message(self): return NS(stop_reason="max_tokens", content=[])

    c = ai.ClaudeClient.__new__(ai.ClaudeClient)
    c._c = NS(messages=NS(stream=lambda **k: Stream()))
    with pytest.raises(ai.AIError, match="cut off"):
        c.complete_json("s", "u", ai.PLAN_TOOL)
