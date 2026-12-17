"""Weekly AI coaching review: analysis only (Spec 27)."""
import json
import re
import sqlite3
from datetime import date, datetime

from . import ai, metrics, smart

VERDICTS = {"on_track_163", "on_track_160_162", "consider_retake"}
REPORT_TOOL = {"name": "submit_report", "description": "Submit the weekly coaching report.",
               "input_schema": {"type": "object", "properties": {
                   "improved": {"type": "array", "items": {"type": "string"}},
                   "regressed": {"type": "array", "items": {"type": "string"}},
                   "changes": {"type": "array", "items": {"type": "object", "properties": {
                       "change": {"type": "string"}, "number": {"type": "string"}}, "required": ["change", "number"]}},
                   "verdict": {"type": "string", "enum": sorted(VERDICTS)}, "ask": {"type": "string"}},
                   "required": ["improved", "regressed", "changes", "verdict", "ask"]}}

SYSTEM = """You are a candid GRE coach reviewing a learner's recent data. Every claim must cite a number from the snapshot.
Reply with the report as JSON matching the schema: what improved, what regressed, the changes you recommend (each with the number that justifies it), a verdict, and one question to the learner.
Rules: use official or established resources only; never invent practice questions; be realistic, not optimistic."""


def snapshot(conn: sqlite3.Connection, today: date) -> dict:
    p = conn.execute("SELECT * FROM profile WHERE id=1").fetchone()
    if p is None:
        raise LookupError("no profile")
    d = metrics.dashboard(conn, p, today)
    return {"today": today.isoformat(), "days_remaining": d["remaining"], "target_quant": [p["target_quant_lo"], p["target_quant_hi"]],
            "scores": d["scores"], "topics": d["topics"], "weekly_errors": d["errors"][-2:], "miss_causes_30d": d["cause_share"],
            "accuracy_14d": d["accuracy"], "pacing": d["pacing"][-4:], "streak": d["streak"], "days_since_last_result": d["stale"],
            "recent_notes": smart.recent_insights(conn)}


def validate_report(rep: dict) -> list[str]:
    v = []
    if rep.get("verdict") not in VERDICTS:
        v.append(f"verdict must be one of {sorted(VERDICTS)}")
    for k in ("improved", "regressed", "changes", "ask"):
        if k not in rep:
            v.append(f"missing {k}")
    for c in rep.get("changes") or []:
        if not isinstance(c, dict) or not re.search(r"\d", str(c.get("number", ""))):
            v.append("every change must cite a number")
    return v


def generate_report(conn: sqlite3.Connection, client, today: date | None = None) -> int:
    snap = snapshot(conn, today or date.today())
    user = "SNAPSHOT:\n" + json.dumps(snap, default=str)
    violations: list[str] = []
    for _ in range(2):
        prompt = user if not violations else user + "\n\nFix these problems and return the full JSON again:\n- " + "\n- ".join(violations)
        try:
            rep = client.complete_json(SYSTEM, prompt, REPORT_TOOL, 6000)
            violations = validate_report(rep)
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
