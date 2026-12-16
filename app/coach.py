"""Weekly AI coaching: snapshot, report validation, accept (Spec 07)."""
import json
import re
import sqlite3
from datetime import date, datetime, timedelta

from . import ai, metrics, plan_store

VERDICTS = {"on_track_163", "on_track_160_162", "consider_retake"}
REPORT_TOOL = {"name": "submit_report", "description": "Submit the weekly coaching report.",
               "input_schema": {"type": "object", "properties": {
                   "improved": {"type": "array", "items": {"type": "string"}},
                   "regressed": {"type": "array", "items": {"type": "string"}},
                   "changes": {"type": "array", "items": {"type": "object", "properties": {
                       "change": {"type": "string"}, "number": {"type": "string"}}, "required": ["change", "number"]}},
                   "verdict": {"type": "string", "enum": sorted(VERDICTS)}, "ask": {"type": "string"},
                   "next_days": {"type": "array", "items": ai.DAY_SCHEMA}},
                   "required": ["improved", "regressed", "changes", "verdict", "ask", "next_days"]}}

SYSTEM = """You are a candid GRE coach reviewing one week of a learner's data. Every claim must cite a number from the snapshot.
Reply with the report as JSON matching the schema. `next_days` must be exactly the requested dates.
Rules: weekday study/check days are exactly 60 minutes; practice tests only on weekends; use official or established resources only; never invent practice questions; be realistic, not optimistic."""


def snapshot(conn: sqlite3.Connection, today: date) -> dict:
    p = conn.execute("SELECT * FROM profile WHERE id=1").fetchone()
    d = metrics.dashboard(conn, p, today)
    test = date.fromisoformat(p["test_date"])
    want = [today + timedelta(days=i) for i in range(1, 8) if today + timedelta(days=i) <= test]
    plan = plan_store.get_active(conn)
    pdays = plan_store.days(plan)
    return {"today": today.isoformat(), "days_remaining": d["remaining"], "target_quant": [p["target_quant_lo"], p["target_quant_hi"]],
            "scores": d["scores"], "topics": d["topics"], "weekly_errors": d["errors"][-2:], "pacing": d["pacing"][-4:],
            "streak": d["streak"], "week_sessions": d["week"], "days_since_last_result": d["stale"],
            "dates_to_plan": [x.isoformat() for x in want], "current_next_days": [pdays[x.isoformat()] for x in want if x.isoformat() in pdays]}


def validate_report(rep: dict, expected_dates: list[str], test_date: date) -> list[str]:
    v = []
    if rep.get("verdict") not in VERDICTS:
        v.append(f"verdict must be one of {sorted(VERDICTS)}")
    for k in ("improved", "regressed", "changes", "ask", "next_days"):
        if k not in rep:
            v.append(f"missing {k}")
    for c in rep.get("changes") or []:
        if not isinstance(c, dict) or not re.search(r"\d", str(c.get("number", ""))):
            v.append("every change must cite a number")
    days = rep.get("next_days") or []
    got = [x.get("date") for x in days if isinstance(x, dict)]
    if got != expected_dates:
        v.append(f"next_days must be exactly {expected_dates}")
    for day in days:
        if isinstance(day, dict):
            v += ai.validate_day(day, test_date)
    return v


def generate_report(conn: sqlite3.Connection, client, today: date | None = None) -> int:
    today = today or date.today()
    if plan_store.get_active(conn) is None:
        raise LookupError("no active plan")
    snap = snapshot(conn, today)
    test = date.fromisoformat(conn.execute("SELECT test_date FROM profile").fetchone()[0])
    user = "SNAPSHOT:\n" + json.dumps(snap, default=str)
    violations: list[str] = []
    for _ in range(2):
        prompt = user if not violations else user + "\n\nFix these problems and return the full JSON again:\n- " + "\n- ".join(violations)
        try:
            rep = client.complete_json(SYSTEM, prompt, REPORT_TOOL, 12000)
            violations = validate_report(rep, snap["dates_to_plan"], test)
        except ValueError as e:
            rep, violations = {}, [f"not valid JSON: {e}"]
        if not violations:
            with conn:
                cur = conn.execute("INSERT INTO coach_report (created_at, body) VALUES (?,?)",
                                   (datetime.now().isoformat(timespec="seconds"), json.dumps(rep)))
            return cur.lastrowid
    raise ai.PlanInvalid(violations)


def latest(conn: sqlite3.Connection):
    row = conn.execute("SELECT * FROM coach_report ORDER BY id DESC LIMIT 1").fetchone()
    return (row, json.loads(row["body"])) if row else (None, None)


def accept(conn: sqlite3.Connection, report_id: int) -> str:
    """Returns 'applied' or 'already'. Raises LookupError (404) or ValueError (409 superseded)."""
    row = conn.execute("SELECT * FROM coach_report WHERE id=?", (report_id,)).fetchone()
    if row is None:
        raise LookupError("report not found")
    if row["accepted"]:
        return "already"
    if row["superseded"]:
        raise ValueError("report superseded by a newer plan")
    rep = json.loads(row["body"])
    plan = plan_store.get_active(conn)
    new = {d["date"]: d for d in rep["next_days"]}
    for w in plan["weeks"]:
        w["days"] = [new.get(d["date"], d) for d in w["days"]]
    plan_store.save_active(conn, plan)
    with conn:
        conn.execute("UPDATE coach_report SET accepted=1 WHERE id=?", (report_id,))
        conn.execute("UPDATE coach_report SET superseded=1 WHERE accepted=0 AND id<>?", (report_id,))
    return "applied"
