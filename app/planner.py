"""Fast plan generation (Spec 09): code builds the calendar, the model fills it.

Stage 1 asks for a small outline; stage 2 fills each week's blocks in parallel.
Dates, kinds, and minutes come from code, so the model never writes them.
"""
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from . import ai, plan_store

WEEKDAYS_FIRST = 0  # Monday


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

WEEK_TOOL = {"name": "submit_week", "description": "Submit the blocks for each listed date.",
             "input_schema": {"type": "object", "properties": {"days": {"type": "array", "items": {
                 "type": "object", "properties": {"date": {"type": "string"}, "blocks": {"type": "array", "items": ai._BLOCK}},
                 "required": ["date", "blocks"]}}}, "required": ["days"]}}

OUTLINE_RULES = """You are a GRE coach outlining a prep plan. Do not write daily sessions yet.
- Return one entry per listed week start, in order, with a theme, the timed mini-check target band (a realistic range), one weekday check_date inside that week (not in the final 3 days), and the 2-4 topics to focus on that week, sequenced by likely point yield for the learner's level and error patterns.
- practice_test_dates: at least two Saturday or Sunday dates before the final 3 days, the first mid-prep and the last as the go/no-go read about two weeks out.
- Respect the learner's schedule constraints and disruptions (moves, on-call weeks) by lightening those weeks' themes.
- Be realistic, not optimistic. Never invent or generate practice questions; plan only official or established material (ETS POWERPREP, ETS Official Guide, GregMat, Manhattan Prep).
- Include assumptions, milestones with on-track rules (on track for 163+, 160-162, or consider the retake path), and a retake contingency outline.
Reply with the outline as JSON matching the schema."""

WEEK_RULES = """You are a GRE coach writing one week of daily sessions. You get the week's dates with their kind and minutes; do not change them.
- For every listed date return 1 or 2 blocks that fit the minutes: topic, a named official or established resource with chapter or section, question count, timed or not, and a short done_when.
- check days: a timed mini-check on the week's focus topics with the target band in done_when. practice_test days: one block for a full official timed test. taper days: light review only.
- Follow the week's focus topics, use pacing drills (finish with about 2 minutes to spare) where quant timing is weak, and never invent or generate practice questions.
- Keep strings terse (under 15 words). Reply with the days as JSON matching the schema."""


def validate_outline(o: dict, starts: list[date], start: date, test: date) -> list[str]:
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
            v.append(f"{p}: practice tests must be a weekend date before the final 3 days")
        else:
            pts.append(p)
    if len(set(pts)) < 2:
        v.append("need at least two valid practice_test_dates")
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


def _week_days(client, profile_md, outline_summary, week, specs, on_progress):
    """specs: list of (date, kind, minutes) for non-rest dates of this week."""
    want = [d.isoformat() for d, _, _ in specs]
    user = (f"LEARNER PROFILE:\n{profile_md}\n\nPLAN OUTLINE:\n{outline_summary}\n\nWEEK TO WRITE: theme {week['theme']!r}, "
            f"focus {week.get('focus')}, mini-check band {week['check_band']!r}.\nDATES:\n"
            + json.dumps([{"date": d.isoformat(), "kind": k, "minutes": m} for d, k, m in specs]))
    kinds = {d.isoformat(): (k, m) for d, k, m in specs}

    def check(out):
        v = []
        days = out.get("days") if isinstance(out, dict) else None
        if not isinstance(days, list) or [x.get("date") for x in days if isinstance(x, dict)] != want:
            return [f"days must be exactly these dates in order: {want}"]
        for x in days:
            k, m = kinds[x["date"]]
            if not x.get("blocks"):
                v.append(f"{x['date']}: needs at least one block")
            v += ai.validate_day({"date": x["date"], "kind": k, "minutes": m, "blocks": x.get("blocks", [])}, date.max)
        return v
    out = _ask(client, WEEK_RULES, user, WEEK_TOOL, on_progress, check, effort="low")  # blocks need little reasoning; low is faster
    return {x["date"]: x["blocks"] for x in out["days"]}


def generate_plan(conn: sqlite3.Connection, client, today: date | None = None, on_progress=None, on_step=None) -> dict:
    today = today or date.today()
    p = conn.execute("SELECT * FROM profile WHERE id=1").fetchone()
    if p is None:
        raise LookupError("no profile imported")
    test = date.fromisoformat(p["test_date"])
    starts = week_starts(today, test)
    total = 1 + len(starts)
    done = [0]

    def step():
        done[0] += 1
        if on_step:
            on_step(done[0], total)

    if on_step:
        on_step(0, total)
    prompt = (f"Today is {today.isoformat()} ({today.strftime('%A')}). Test date {test.isoformat()}. Plan from {today.isoformat()}.\n"
              f"WEEK STARTS (Mondays): {[s.isoformat() for s in starts]}\n\nLEARNER PROFILE:\n{p['raw_markdown']}")
    outline = _ask(client, OUTLINE_RULES, prompt, OUTLINE_TOOL, on_progress, lambda o: validate_outline(o, starts, today, test))
    step()
    practice = set(outline["practice_test_dates"])
    checks = _resolve_checks(outline, starts, today, test, practice)
    summary = json.dumps([{"week": w["start"], "theme": w["theme"], "focus": w.get("focus")} for w in outline["weeks"]])

    jobs = []
    for w, s in zip(outline["weeks"], starts):
        specs = []
        for i in range(7):
            d = s + timedelta(days=i)
            if d < today or d > test:
                continue
            k, m = day_spec(d, test, practice, checks)
            if k != "rest":
                specs.append((d, k, m))
        jobs.append((w, s, specs))

    def run(job):
        w, s, specs = job
        blocks = _week_days(client, p["raw_markdown"], summary, w, specs, on_progress) if specs else {}
        step()
        return blocks

    with ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(run, jobs))

    weeks = []
    for (w, s, specs), blocks in zip(jobs, results):
        days = []
        for i in range(7):
            d = s + timedelta(days=i)
            if d < today or d > test:
                continue
            k, m = day_spec(d, test, practice, checks)
            days.append({"date": d.isoformat(), "kind": k, "minutes": m, "blocks": blocks.get(d.isoformat(), [])})
        if days:
            weeks.append({"start": days[0]["date"] if s < today else s.isoformat(), "theme": w["theme"],
                          "check_band": w["check_band"], "days": days})
    plan = {"generated_for": today.isoformat(), "assumptions": outline["assumptions"], "weeks": weeks,
            "milestones": outline["milestones"], "contingency": outline["contingency"]}
    violations = ai.validate_plan(plan, today, test)
    if violations:
        raise ai.PlanInvalid(violations)
    plan_store.save_active(conn, plan)
    conn.execute("UPDATE coach_report SET superseded=1 WHERE accepted=0")
    conn.commit()
    return plan
