from datetime import date, timedelta

import pytest

from app import ai, plan_store
from .conftest import conn_of
from .helpers import FakeAI, PlanFake, make_plan

TODAY = date.today()
TEST = TODAY + timedelta(days=21)


@pytest.fixture
def pc(seeded):
    c = conn_of(seeded)
    c.execute("UPDATE profile SET test_date=?", (TEST.isoformat(),)); c.commit()
    return seeded


def use(client, fake):
    client.app.state.ai_client = lambda: fake


def test_generate_stores_active(pc):  # Spec 05 TC-001, Spec 09 TC-001
    use(pc, PlanFake())
    assert pc.post("/plan/generate").status_code == 303
    plan = plan_store.get_active(conn_of(pc))
    assert plan is not None and not ai.validate_plan(plan, TODAY, TEST)
    assert pc.get("/plan/job").json()["status"] == "done"


def test_kinds_and_minutes_come_from_code(pc):  # Spec 09 TC-002
    use(pc, PlanFake())
    pc.post("/plan/generate")
    days = plan_store.days(plan_store.get_active(conn_of(pc)))
    assert days[TEST.isoformat()]["kind"] == "rest" and days[TEST.isoformat()]["blocks"] == []
    assert days[(TEST - timedelta(days=1)).isoformat()]["kind"] == "taper"
    assert sum(1 for d in days.values() if d["kind"] == "practice_test") >= 2
    assert all(d["minutes"] == 60 for d in days.values() if d["kind"] in ("study", "check") and date.fromisoformat(d["date"]).weekday() < 5)


def test_week_calls_are_parallel_not_per_day(pc):  # Spec 09 TC-003
    fake = PlanFake()
    use(pc, fake)
    pc.post("/plan/generate")
    names = [c[0] for c in fake.calls]
    assert names.count("submit_outline") == 1 and names.count("submit_week") <= 5 and len(names) < 8


def test_bad_outline_retries_then_fails(pc):  # Spec 09 TC-004
    fake = PlanFake(outline_patch=lambda o: {**o, "practice_test_dates": []})
    use(pc, fake)
    pc.post("/plan/generate")
    assert "broke these rules twice" in pc.get("/schedule").text
    assert [c[0] for c in fake.calls] == ["submit_outline", "submit_outline"]
    assert "Fix these problems" in fake.calls[1][2] and plan_store.get_active(conn_of(pc)) is None


def test_week_missing_resource_retries_once(pc):  # Spec 09 TC-005
    def patch(out, n):
        if n == 1:
            out["days"][0]["blocks"][0]["resource"] = ""
        return out
    fake = PlanFake(week_patch=patch)
    use(pc, fake)
    pc.post("/plan/generate")
    assert plan_store.get_active(conn_of(pc)) is not None and fake.week_calls > 1


def test_ai_generated_material_rejected(pc):  # Spec 09 TC-006
    def patch(out, n):
        out["days"][0]["blocks"][0]["resource"] = "AI-generated practice questions"
        return out
    use(pc, PlanFake(week_patch=patch))
    pc.post("/plan/generate")
    assert plan_store.get_active(conn_of(pc)) is None and "not allowed" in pc.get("/schedule").text


def test_regenerate_keeps_history(pc):  # Spec 05 TC-005
    use(pc, PlanFake())
    pc.post("/plan/generate"); pc.post("/plan/generate")
    rows = conn_of(pc).execute("SELECT active FROM plan ORDER BY id").fetchall()
    assert [r[0] for r in rows] == [0, 1]


def test_no_key(pc, monkeypatch):  # Spec 05 TC-006
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    pc.app.state.ai_client = ai.default_client
    r = pc.post("/plan/generate")
    assert r.status_code == 503 and "ANTHROPIC_API_KEY" in r.text
    assert conn_of(pc).execute("SELECT COUNT(*) FROM plan").fetchone()[0] == 0


def test_client_error_keeps_previous(pc):  # Spec 05 TC-007
    use(pc, PlanFake())
    pc.post("/plan/generate")
    use(pc, FakeAI(ai.AIError("boom")))
    assert pc.post("/plan/generate").status_code == 303
    assert "The AI request failed" in pc.get("/schedule").text
    assert plan_store.get_active(conn_of(pc)) is not None


def test_prompts_carry_rules_and_profile(pc):  # Spec 05 TC-008
    fake = PlanFake()
    use(pc, fake)
    pc.post("/plan/generate")
    name, system, user = fake.calls[0]
    assert "Never invent or generate practice questions" in system and "realistic, not optimistic" in system.replace("Be realistic, not optimistic", "realistic, not optimistic")
    assert TEST.isoformat() in user and "Sample Learner" in user
    week = next(c for c in fake.calls if c[0] == "submit_week")
    assert "Sample Learner" in week[2] and "PLAN OUTLINE" in week[2] and "never invent or generate practice questions" in week[1]


def test_validate_plan_rules():  # Spec 05 TC-002..004
    p = make_plan(TODAY, TEST)
    p["weeks"][0]["days"].pop(1)
    assert any("exactly once" in v for v in ai.validate_plan(p, TODAY, TEST))
    p = make_plan(TODAY, TEST)
    wd = next(d for w in p["weeks"] for d in w["days"] if d["kind"] == "study" and date.fromisoformat(d["date"]).weekday() < 5)
    wd["minutes"] = 90
    assert any("exactly 60" in v for v in ai.validate_plan(p, TODAY, TEST))


def test_progress_reported_while_running(pc):  # Spec 08 TC-001
    pc.app.state.plan_job.update(status="running", chars=3000, started=__import__("time").time() - 5)
    html = pc.get("/schedule").text
    assert "Writing your plan" in html and "Step" in html and 'http-equiv="refresh"' in html
    j = pc.get("/plan/job").json()
    assert j["status"] == "running" and j["chars"] == 3000


def test_second_click_does_not_start_second_job(pc):  # Spec 08 TC-002
    fake = PlanFake()
    use(pc, fake)
    pc.app.state.plan_job.update(status="running")
    pc.post("/plan/generate")
    assert fake.calls == []


def test_job_done_status_and_unexpected_error(pc):  # Spec 08 TC-003
    use(pc, PlanFake())
    pc.post("/plan/generate")
    assert pc.get("/plan/job").json()["status"] == "done"
    use(pc, FakeAI(RuntimeError("kaput")))
    pc.post("/plan/generate")
    j = pc.get("/plan/job").json()
    assert j["status"] == "error" and "kaput" in j["error"]


def test_threaded_job_completes(pc):  # Spec 08 TC-004
    import time
    pc.app.state.run_inline = False
    use(pc, PlanFake())
    assert pc.post("/plan/generate").status_code == 303
    for _ in range(50):
        if pc.get("/plan/job").json()["status"] == "done":
            break
        time.sleep(0.1)
    assert pc.get("/plan/job").json()["status"] == "done" and plan_store.get_active(conn_of(pc)) is not None


def test_tool_schema_and_forced_call():  # Spec 05 §4.1 via structured output
    from app import ai
    from app import planner
    assert planner.OUTLINE_TOOL["name"] == "submit_outline" and "weeks" in planner.OUTLINE_TOOL["input_schema"]["required"]
    assert planner.WEEK_TOOL["name"] == "submit_week" and planner.FOCUS_BLOCK["properties"]["type"]["enum"] == sorted(planner.COSTS)


def test_truncated_reply_surfaces_clear_error(pc):
    use(pc, FakeAI(ai.AIError("the reply hit the output token limit and was cut off; try again")))
    pc.post("/plan/generate")
    assert "cut off" in pc.get("/schedule").text


def _client(stream_factory, capture=None):
    from types import SimpleNamespace as NS
    from app import ai

    def stream(**kw):
        if capture is not None:
            capture.update(kw)
        return stream_factory()
    c = ai.ClaudeClient.__new__(ai.ClaudeClient)
    c._c = NS(messages=NS(stream=stream))
    return c


def _stream(chunks, stop="end_turn"):
    from types import SimpleNamespace as NS

    class Stream:
        text_stream = chunks
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get_final_message(self): return NS(stop_reason=stop, content=[])
    return Stream


def test_claude_client_uses_structured_output_not_forced_tool():
    from app import ai, planner
    seen, kw = [], {}
    c = _client(lambda: _stream(['{"a":', '1}'])(), kw)
    assert c.complete_json("s", "u", planner.OUTLINE_TOOL, on_progress=seen.append) == {"a": 1}
    assert seen == [5, 7] and "tool_choice" not in kw and "tools" not in kw and kw["output_config"]["effort"] == "medium"
    fmt = kw["output_config"]["format"]
    assert fmt["type"] == "json_schema" and fmt["schema"]["additionalProperties"] is False


def test_strict_schema_closes_every_object():
    from app import ai, planner
    def objects(n):
        if isinstance(n, dict):
            if n.get("type") == "object":
                assert n.get("additionalProperties") is False
            for v in n.values():
                objects(v)
        elif isinstance(n, list):
            for v in n:
                objects(v)
    for tool in (planner.OUTLINE_TOOL, planner.WEEK_TOOL):
        objects(ai.strict_schema(tool["input_schema"]))


def test_claude_client_max_tokens_is_an_error():
    from app import ai, planner
    c = _client(lambda: _stream(['{"a":'], stop="max_tokens")())
    with pytest.raises(ai.AIError, match="cut off"):
        c.complete_json("s", "u", planner.OUTLINE_TOOL)


def test_claude_client_refusal_and_bad_json_are_errors():
    from app import ai, planner
    with pytest.raises(ai.AIError, match="declined"):
        _client(lambda: _stream([], stop="refusal")()).complete_json("s", "u", planner.OUTLINE_TOOL)
    with pytest.raises(ai.AIError, match="malformed"):
        _client(lambda: _stream(["{nope"])()).complete_json("s", "u", planner.OUTLINE_TOOL)
