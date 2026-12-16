from datetime import timedelta

import pytest

from app import ai, plan_store, planner
from .conftest import conn_of
from .helpers import PlanFake
from .test_plan import TODAY, TEST, pc, use


def blk(**kw):
    b = {"topic": "geometry", "resource": "ETS OG ch.3", "type": "timed_quant", "minutes": 40, "done_when": "8 of 10 in 15 min"}
    b.update(kw)
    return b


def test_sum_must_match_budget():  # TC-001
    v = planner.check_focus("study", [blk(minutes=30)])
    assert any("exactly 40" in x for x in v)
    assert planner.check_focus("study", [blk(minutes=25), blk(minutes=15, type="untimed_quant")]) == []


def test_counts_derived_by_code():  # TC-002
    b = planner.expand_day("study", [blk(minutes=35), blk(minutes=5, type="review")])[0]
    assert b["count"] == 20 and b["timed"] is True
    assert planner.expand_day("study", [blk(minutes=40, type="untimed_quant")])[0]["count"] == 11


def test_study_day_shape():  # TC-003
    day = planner.expand_day("study", [blk()])
    assert [b["minutes"] for b in day] == [40, 15, 5] and sum(b["minutes"] for b in day) == 60
    assert day[1]["topic"] == "Review logged errors" and day[2]["topic"] == "Log the session"


def test_check_and_practice_days():  # TC-004
    assert sum(b["minutes"] for b in planner.expand_day("check", [blk(type="mini_check", minutes=25)])) == 60
    assert sum(b["minutes"] for b in planner.expand_day("practice_test", [blk(type="full_test", minutes=135)])) == 200
    assert any("mini_check" in x for x in planner.check_focus("check", [blk(minutes=25)]))
    assert any("full_test" in x for x in planner.check_focus("practice_test", [blk(minutes=135)]))
    assert any("only belong" in x for x in planner.check_focus("study", [blk(type="mini_check")]))


def test_taper_has_no_extras():  # TC-005
    day = planner.expand_day("taper", [blk(minutes=30, type="untimed_quant")])
    assert len(day) == 1 and day[0]["minutes"] == 30


def test_finish_line_needs_a_number():  # TC-006
    assert any("number" in x for x in planner.check_focus("study", [blk(done_when="feel confident")]))


def test_overflow_retried_once(pc):  # TC-007
    def patch(out, n):
        if n == 1:
            out["days"][0]["blocks"][0]["minutes"] += 10
        return out
    fake = PlanFake(week_patch=patch)
    use(pc, fake)
    pc.post("/plan/generate")
    assert plan_store.get_active(conn_of(pc)) is not None and fake.week_calls > 1


def test_generated_days_always_fit(pc):  # Spec 11 invariant
    use(pc, PlanFake())
    pc.post("/plan/generate")
    for d in plan_store.days(plan_store.get_active(conn_of(pc))).values():
        if d["kind"] in ("study", "check"):
            assert sum(b["minutes"] for b in d["blocks"]) == d["minutes"] == 60
        assert all(b["done_when"] and b["count"] >= 0 for b in d["blocks"])
    assert not ai.validate_plan(plan_store.get_active(conn_of(pc)), TODAY, TEST)
