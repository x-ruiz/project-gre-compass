"""Plan generation (Specs 09, 11, 12): code owns the calendar and time budgets, the model fills focus blocks.

Stage 1 asks for a small outline; stage 2 fills each week's focus blocks in parallel.
Dates, kinds, minutes, question counts, error review, and logging all come from code.
"""
import json
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from . import ai, metrics, plan_store, smart

# Spec 11 §4.1: (minutes per question or None, timed)
COSTS: dict[str, tuple[float | None, bool]] = {
    "timed_quant": (1.75, True), "untimed_quant": (3.5, False), "verbal_set": (1.25, True),
    "reading": (7.0, True), "drill": (1.5, True), "mini_check": (1.75, True),
    "full_test": (None, True), "review": (None, False),
}
FOCUS_MINUTES = {"study": 40, "check": 25, "practice_test": 135, "taper": 30}
EXTRAS = {"study": 15, "check": 30, "practice_test": 60}  # error-review minutes; log is always 5
LOG_MINUTES = 5

FOCUS_BLOCK = {"type": "object", "properties": {
    "topic": {"type": "string"}, "resource": {"type": "string", "description": "named official or established source with chapter or section"},
    "type": {"type": "string", "enum": sorted(COSTS)}, "minutes": {"type": "integer"},
    "done_when": {"type": "string", "description": "measurable finish line with a number, e.g. 8 of 10 correct in 15 min"}},
    "required": ["topic", "resource", "type", "minutes", "done_when"]}


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def week_starts(start: date, test: date) -> list[date]:
    out, d = [], monday(start)
    while d <= test:
        out.append(d)
        d += timedelta(days=7)
    return out


def day_spec(d: date, test: date, practice: set[str], check: set[str]) -> tuple[str, int]:
    iso = d.isoformat()
    if d == test:
        return "rest", 0
    if d >= test - timedelta(days=3):
        return "taper", 30
    if iso in practice:
        return "practice_test", 200
    if iso in check:
        return "check", 60
    return "study", 60


# ---- Spec 11: focus validation and expansion -------------------------------------------------

def check_focus(kind: str, blocks: list) -> list[str]:
    v: list[str] = []
    budget = FOCUS_MINUTES.get(kind)
    if budget is None:
        return [f"{kind} days take no blocks"]
    if not isinstance(blocks, list) or not 1 <= len(blocks) <= 2:
        return [f"needs 1 or 2 blocks (got {len(blocks) if isinstance(blocks, list) else 0})"]
    total = 0
    for b in blocks:
        if not isinstance(b, dict):
            v.append("block must be an object")
            continue
        m = b.get("minutes")
        if b.get("type") not in COSTS:
            v.append(f"type must be one of {sorted(COSTS)}")
        if not isinstance(m, int) or m < 5:
            v.append("each block needs whole minutes of at least 5")
        else:
            total += m
        if not str(b.get("topic", "")).strip() or not str(b.get("resource", "")).strip():
            v.append("every block needs topic and resource")
        elif ai.BANNED.search(f"{b.get('resource')} {b.get('topic')}"):
            v.append("AI-generated practice material is not allowed")
        if not re.search(r"\d", str(b.get("done_when", ""))):
            v.append("done_when must be a finish line containing a number")
    if total != budget:
        v.append(f"{kind} focus blocks must total exactly {budget} minutes (got {total})")
    types = {b.get("type") for b in blocks if isinstance(b, dict)}
    if kind == "check" and "mini_check" not in types:
        v.append("check days need a mini_check block")
    if kind == "practice_test" and types != {"full_test"}:
        v.append("practice test days need a single full_test block")
    if kind in ("study", "taper") and types & {"mini_check", "full_test"}:
        v.append("mini_check and full_test only belong on check and practice test days")
    return v


def _derive(b: dict) -> dict:
    cost, timed = COSTS[b["type"]]
    count = int(b["minutes"] // cost) if cost else 0
    return {"topic": b["topic"], "resource": b["resource"], "type": b["type"], "minutes": b["minutes"],
            "count": count, "timed": timed, "done_when": b["done_when"]}


def expand_day(kind: str, focus: list) -> list[dict]:
    blocks = [_derive(b) for b in focus]
    if kind in EXTRAS:
        blocks.append({"topic": "Review logged errors", "resource": "Your error log", "type": "review", "minutes": EXTRAS[kind],
                       "count": 0, "timed": False, "done_when": "Every miss has its cause (content, careless, time) and a one-line fix noted"})
        blocks.append({"topic": "Log the session", "resource": "GRE Compass: Log page", "type": "review", "minutes": LOG_MINUTES,
                       "count": 0, "timed": False, "done_when": "Set, errors, and session saved (1 minute each)"})
    return blocks


# ---- Prompts and tools -----------------------------------------------------------------------

OUTLINE_TOOL = {"name": "submit_outline", "description": "Submit the plan outline.",
                "input_schema": {"type": "object", "properties": {
                    "assumptions": {"type": "array", "items": {"type": "string"}},
                    "weeks": {"type": "array", "items": {"type": "object", "properties": {
                        "start": {"type": "string", "description": "the Monday, YYYY-MM-DD"},
                        "theme": {"type": "string"}, "check_band": {"type": "string"},
                        "check_date": {"type": "string", "description": "weekday for the timed mini-check"},
                        "focus": {"type": "array", "items": {"type": "string"}}},
                        "required": ["start", "theme", "check_band", "check_date", "focus"]}},
                    "practice_test_dates": {"type": "array", "items": {"type": "string"}},
                    "milestones": {"type": "array", "items": {"type": "object", "properties": {
                        "date": {"type": "string"}, "rule": {"type": "string"}}, "required": ["date", "rule"]}},
                    "contingency": {"type": "string"}},
                    "required": ["assumptions", "weeks", "practice_test_dates", "milestones", "contingency"]}}

WEEK_TOOL = {"name": "submit_week", "description": "Submit the focus blocks for each listed date.",
             "input_schema": {"type": "object", "properties": {"days": {"type": "array", "items": {
                 "type": "object", "properties": {"date": {"type": "string"}, "blocks": {"type": "array", "items": FOCUS_BLOCK}},
                 "required": ["date", "blocks"]}}}, "required": ["days"]}}

OUTLINE_RULES = """You are a GRE coach outlining a prep plan. Do not write daily sessions yet.
- Return one entry per listed week start, in order, with a theme, the timed mini-check target band (a realistic range), one weekday check_date inside that week (not in the final 3 days), and the 2-4 topics to focus on that week, sequenced by likely point yield for the learner's level and error patterns.
- practice_test_dates: weekend dates before the final 3 days, as many as the user message asks for; make the last the go/no-go read about two weeks out.
- Respect the learner's schedule constraints and disruptions (moves, on-call weeks) by lightening those weeks' themes.
- If a HISTORY section is given, adapt to it: reschedule topics the learner skipped or did differently, and weight topics with weak accuracy or frequent errors.
- Be realistic, not optimistic. Never invent or generate practice questions; plan only official or established material (ETS POWERPREP, ETS Official Guide, GregMat, Manhattan Prep).
- Include assumptions, milestones with on-track rules (on track for 163+, 160-162, or consider the retake path), and a retake contingency outline.
Reply with the outline as JSON matching the schema."""

WEEK_RULES = """You are a GRE coach writing one week of daily sessions. You get each date with its kind and focus_minutes; do not change them.
For every date return 1 or 2 focus blocks whose minutes add up to EXACTLY that date's focus_minutes. The app adds error review and logging itself, so do not schedule them.
Each block: topic, a named official or established resource with chapter or section, a type, minutes, and a measurable done_when that contains a number and a time (for example "8 of 10 correct in 15 min").
Types: timed_quant, untimed_quant (slower, includes checking answers), verbal_set, reading, drill (pacing drill), mini_check, full_test, review (concept reading). The app converts minutes into a question count, so size the work by minutes, not questions.
- check days need a mini_check block on the week's focus topics, with the target band in done_when. practice_test days are a single full_test block. taper days are light review only.
- Follow the week's focus topics, use pacing drills (finish with about 2 minutes to spare) where quant timing is weak, and never invent or generate practice questions.
- If a HISTORY section is given, adapt to what the learner actually did.
- Keep strings terse (under 15 words). Reply with the days as JSON matching the schema."""


def validate_outline(o: dict, starts: list[date], start: date, test: date, need_tests: int = 2) -> list[str]:
    v = []
    got = [w.get("start") for w in o.get("weeks", []) if isinstance(w, dict)]
    want = [s.isoformat() for s in starts]
    if got != want:
        v.append(f"weeks must be exactly these starts in order: {want}")
    pts = []
    for p in o.get("practice_test_dates", []):
        try:
            d = date.fromisoformat(p)
        except (ValueError, TypeError):
            v.append(f"bad practice date {p!r}")
            continue
        if d.weekday() < 5 or d < start or d >= test - timedelta(days=3):
            v.append(f"{p}: practice tests must be a weekend date from the start date and before the final 3 days")
        else:
            pts.append(p)
    if len(set(pts)) < need_tests:
        v.append(f"need at least {need_tests} valid practice_test_dates")
    for k in ("assumptions", "milestones", "contingency"):
        if not o.get(k):
            v.append(f"missing {k}")
    return v


def _resolve_checks(o: dict, starts, start, test, practice: set[str]) -> set[str]:
    checks = set()
    for w, s in zip(o["weeks"], starts):
        try:
            d = date.fromisoformat(w.get("check_date", ""))
        except (ValueError, TypeError):
            d = None
        ok = d and s <= d < s + timedelta(days=7) and d.weekday() < 5 and start <= d < test - timedelta(days=3) and d.isoformat() not in practice
        if not ok:  # fall back to the first eligible weekday of the week
            d = next((s + timedelta(days=i) for i in range(5)
                      if start <= s + timedelta(days=i) < test - timedelta(days=3) and (s + timedelta(days=i)).isoformat() not in practice), None)
        if d:
            checks.add(d.isoformat())
    return checks


def _ask(client, system, user, tool, on_progress, check, effort="medium"):
    """One structured call with a single corrective retry."""
    violations: list[str] = []
    for _ in range(2):
        prompt = user if not violations else user + "\n\nFix these problems and resubmit in full:\n- " + "\n- ".join(violations[:15])
        try:
            out = client.complete_json(system, prompt, tool, 12000, on_progress, effort=effort)
            violations = check(out)
        except ValueError as e:
            out, violations = {}, [f"output was not valid: {e}"]
        if not violations:
            return out
    raise ai.PlanInvalid(violations)


def _week_days(client, profile_md, outline_summary, history, week, specs, on_progress):
    """specs: list of (date, kind) for non-rest dates of this week. Returns {date: expanded blocks}."""
    kinds = {d.isoformat(): k for d, k in specs}
    want = list(kinds)
    user = (f"LEARNER PROFILE:\n{profile_md}\n\nPLAN OUTLINE:\n{outline_summary}\n{history}\nWEEK TO WRITE: theme {week['theme']!r}, "
            f"focus {week.get('focus')}, mini-check band {week['check_band']!r}.\nDATES:\n"
            + json.dumps([{"date": d.isoformat(), "kind": k, "focus_minutes": FOCUS_MINUTES[k]} for d, k in specs]))

    def check(out):
        days = out.get("days") if isinstance(out, dict) else None
        if not isinstance(days, list) or [x.get("date") for x in days if isinstance(x, dict)] != want:
            return [f"days must be exactly these dates in order: {want}"]
        v = []
        for x in days:
            v += [f"{x['date']}: {m}" for m in check_focus(kinds[x["date"]], x.get("blocks"))]
        return v
    out = _ask(client, WEEK_RULES, user, WEEK_TOOL, on_progress, check, effort="low")
    return {x["date"]: expand_day(kinds[x["date"]], x["blocks"]) for x in out["days"]}


# ---- Spec 12: history for replanning ---------------------------------------------------------

def history_text(conn: sqlite3.Connection, plan: dict | None, start: date, test: date) -> str:
    if plan is None:
        return ""
    pdays = plan_store.days(plan)
    sess = {r["date"]: r for r in conn.execute("SELECT * FROM study_session")}
    lines = []
    for i in range(14, 0, -1):
        d = (start - timedelta(days=i)).isoformat()
        day = pdays.get(d)
        if not day or day["kind"] == "rest":
            continue
        s = sess.get(d)
        planned = ", ".join(b["topic"] for b in day.get("blocks", [])[:2])
        if s is None:
            lines.append(f"{d}: planned {day['kind']} ({planned}); SKIPPED, nothing logged")
        elif s["outcome"] == "different":
            lines.append(f"{d}: planned {day['kind']} ({planned}); did something different: {s['actual_note'] or 'no note'} "
                         f"({s['minutes']} min, topic {s['focus_topic'] or 'n/a'})")
        elif s["outcome"] == "skipped" or not s["completed"]:
            lines.append(f"{d}: planned {day['kind']} ({planned}); SKIPPED" + (f": {s['actual_note']}" if s["actual_note"] else ""))
        else:
            lines.append(f"{d}: did the plan ({s['minutes']} min)")
    p = conn.execute("SELECT * FROM profile WHERE id=1").fetchone()
    snap = metrics.dashboard(conn, p, start)
    data = {"best_scores": snap["scores"], "weak_topics": [t for t in snap["topics"][:3]], "recent_errors_by_week": snap["errors"][-2:],
            "pacing": snap["pacing"][-3:], "streak": snap["streak"]}
    notes = smart.recent_insights(conn)
    extra = ("\nLEARNER NOTES FROM IMPORTS: " + json.dumps(notes)) if notes else ""
    return "\nHISTORY (use it to adapt):\n" + "\n".join(lines) + "\nMETRICS: " + json.dumps(data, default=str) + extra + "\n"


def generate_plan(conn: sqlite3.Connection, client, today: date | None = None, on_progress=None, on_step=None,
                  replan_from: date | None = None) -> dict:
    today = today or date.today()
    start = replan_from or today
    p = conn.execute("SELECT * FROM profile WHERE id=1").fetchone()
    if p is None:
        raise LookupError("no profile imported")
    test = date.fromisoformat(p["test_date"])
    existing = plan_store.get_active(conn)
    past_days = {d: day for d, day in plan_store.days(existing).items() if d < start.isoformat()}
    past_weeks = []
    for w in (existing or {}).get("weeks", []):
        keep = [d for d in w["days"] if d["date"] in past_days]
        if keep:
            past_weeks.append({**{k: v for k, v in w.items() if k != "days"}, "days": keep})
    past_tests = sum(1 for d in past_days.values() if d["kind"] == "practice_test" and date.fromisoformat(d["date"]) < test - timedelta(days=3))
    need = max(0, 2 - past_tests)
    history = history_text(conn, existing, start, test)

    starts = week_starts(start, test)
    total = 1 + len(starts)
    done = [0]

    def step():
        done[0] += 1
        if on_step:
            on_step(done[0], total)

    if on_step:
        on_step(0, total)
    prompt = (f"Today is {today.isoformat()} ({today.strftime('%A')}). Test date {test.isoformat()}. Plan from {start.isoformat()}.\n"
              f"WEEK STARTS (Mondays): {[s.isoformat() for s in starts]}\n"
              f"Provide at least {need} practice_test_dates ({past_tests} full practice tests are already done).\n{history}\n"
              f"LEARNER PROFILE:\n{p['raw_markdown']}")
    outline = _ask(client, OUTLINE_RULES, prompt, OUTLINE_TOOL, on_progress,
                   lambda o: validate_outline(o, starts, start, test, need))
    step()
    practice = set(outline["practice_test_dates"])
    checks = _resolve_checks(outline, starts, start, test, practice)
    summary = json.dumps([{"week": w["start"], "theme": w["theme"], "focus": w.get("focus")} for w in outline["weeks"]])

    jobs = []
    for w, s in zip(outline["weeks"], starts):
        specs = []
        for i in range(7):
            d = s + timedelta(days=i)
            if d < start or d > test:
                continue
            k, _ = day_spec(d, test, practice, checks)
            if k != "rest":
                specs.append((d, k))
        jobs.append((w, s, specs))

    def run(job):
        w, s, specs = job
        blocks = _week_days(client, p["raw_markdown"], summary, history, w, specs, on_progress) if specs else {}
        step()
        return blocks

    with ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(run, jobs))

    new_weeks = []
    for (w, s, specs), blocks in zip(jobs, results):
        days = []
        for i in range(7):
            d = s + timedelta(days=i)
            if d < start or d > test:
                continue
            k, m = day_spec(d, test, practice, checks)
            days.append({"date": d.isoformat(), "kind": k, "minutes": m, "blocks": blocks.get(d.isoformat(), [])})
        if days:
            new_weeks.append({"start": days[0]["date"] if s < start else s.isoformat(), "theme": w["theme"],
                              "check_band": w["check_band"], "days": days})
    plan = {"generated_for": (existing or {}).get("generated_for", start.isoformat()), "assumptions": outline["assumptions"],
            "weeks": past_weeks + new_weeks, "milestones": outline["milestones"], "contingency": outline["contingency"]}
    first = min(d["date"] for w in plan["weeks"] for d in w["days"])
    violations = ai.validate_plan(plan, date.fromisoformat(first), test)
    if violations:
        raise ai.PlanInvalid(violations)
    plan_store.save_active(conn, plan)
    conn.execute("UPDATE coach_report SET superseded=1 WHERE accepted=0")
    conn.commit()
    return plan
