"""Claude client, plan generation, and plan validation (Spec 05)."""
import json
import os
import re
import sqlite3
from datetime import date, datetime, timedelta

from . import config, plan_store

KINDS = {"study", "check", "practice_test", "rest", "taper"}
BANNED = re.compile(r"ai[- ]generated|generated (by )?(ai|chatgpt|an llm)|chatgpt|llm[- ]generated", re.I)


class MissingKey(Exception):
    pass


class AIError(Exception):
    pass


class PlanInvalid(Exception):
    def __init__(self, violations: list[str]):
        super().__init__("; ".join(violations[:5]))
        self.violations = violations


class ClaudeClient:
    """Thin streaming wrapper; the only network egress in the app."""

    def __init__(self, api_key: str):
        import anthropic
        self._c = anthropic.Anthropic(api_key=api_key)

    def complete(self, system: str, user: str, max_tokens: int = 24000, on_progress=None) -> str:
        parts: list[str] = []
        try:
            with self._c.messages.stream(model=config.ai_model(), max_tokens=max_tokens, system=system,
                                         messages=[{"role": "user", "content": user}]) as stream:
                for chunk in stream.text_stream:
                    parts.append(chunk)
                    if on_progress:
                        on_progress(sum(len(x) for x in parts))
        except Exception as e:  # network, auth, rate limit
            raise AIError(f"{type(e).__name__}: {e}") from e
        return "".join(parts)


def default_client() -> ClaudeClient:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise MissingKey("ANTHROPIC_API_KEY is not set; export it in the shell that runs gre-tool")
    return ClaudeClient(key)


def extract_json(text: str) -> dict:
    i, j = text.find("{"), text.rfind("}")
    if i < 0 or j <= i:
        raise ValueError("no JSON object in model output")
    return json.loads(text[i:j + 1])


SCHEMA_HELP = """Return ONLY one JSON object, no prose, with this shape:
{"generated_for":"YYYY-MM-DD","assumptions":["..."],
 "weeks":[{"start":"YYYY-MM-DD (a Monday)","theme":"...","check_band":"e.g. Q158-161 on the weekly mini-check",
   "days":[{"date":"YYYY-MM-DD","kind":"study|check|practice_test|rest|taper","minutes":60,
     "blocks":[{"topic":"...","resource":"named official/established source and section","count":10,"timed":true,"done_when":"..."}]}]}],
 "milestones":[{"date":"YYYY-MM-DD","rule":"on track for 163+ if ...; 160-162 if ...; consider the retake path if ..."}],
 "contingency":"retake plan outline"}"""

PLAN_RULES = """You are a GRE coach writing a week-by-week plan. Hard rules:
- Include every calendar date from the start date through the test date, each exactly once.
- Weekday days of kind study or check total exactly 60 minutes. Study days on any day are at most 60 minutes.
- Full practice tests (kind practice_test, up to 240 minutes) only on Saturday or Sunday; schedule at least two before the test date, none in the final 3 days.
- Final 3 days before the test are kind taper (30 minutes or less); the test date is kind rest.
- Every block names a real official or established resource and section (ETS POWERPREP, ETS Official Guide, GregMat, Manhattan Prep). Never invent or generate practice questions.
- Sequence quant topics by likely point yield for the learner's level and error patterns; include pacing drills, a weekly timed mini-check with a target band, and test-week logistics.
- Be realistic, not optimistic: give honest bands, and name what would change them. Follow the learner's schedule constraints and disruptions (moves, on-call weeks) from the profile.
- Keep the JSON compact: at most 2 blocks per day, terse strings (under 15 words each), no whitespace padding. A long reply is slow.
- Put assumptions you made in `assumptions`. """ + SCHEMA_HELP


def validate_day(day: dict, test_date: date) -> list[str]:
    v = []
    try:
        d = date.fromisoformat(day.get("date", ""))
    except (ValueError, TypeError):
        return [f"day has invalid date {day.get('date')!r}"]
    tag = d.isoformat()
    kind = day.get("kind")
    if kind not in KINDS:
        v.append(f"{tag}: kind must be one of {sorted(KINDS)}")
    mins = day.get("minutes")
    if not isinstance(mins, int) or mins < 0:
        v.append(f"{tag}: minutes must be a non-negative integer")
        return v
    if kind in ("study", "check"):
        if d.weekday() < 5 and mins != 60:
            v.append(f"{tag}: weekday {kind} day must be exactly 60 minutes (got {mins})")
        elif mins > 60:
            v.append(f"{tag}: study day over 60 minutes")
    if kind == "practice_test" and d.weekday() < 5:
        v.append(f"{tag}: practice tests only on weekends")
    if kind == "practice_test" and mins > 240:
        v.append(f"{tag}: practice test over 240 minutes")
    if not isinstance(day.get("blocks"), list):
        v.append(f"{tag}: blocks must be a list")
        return v
    for b in day["blocks"]:
        if not isinstance(b, dict) or not str(b.get("topic", "")).strip() or not str(b.get("resource", "")).strip():
            v.append(f"{tag}: every block needs topic and resource")
        elif BANNED.search(str(b.get("resource", "")) + " " + str(b.get("topic", ""))):
            v.append(f"{tag}: AI-generated practice material is not allowed")
    return v


def validate_plan(plan: dict, start: date, test_date: date) -> list[str]:
    v: list[str] = []
    if not isinstance(plan.get("weeks"), list) or not plan["weeks"]:
        return ["weeks must be a non-empty list"]
    seen: dict[str, int] = {}
    pts = []
    for w in plan["weeks"]:
        if not isinstance(w.get("days"), list):
            return ["each week needs a days list"]
        for day in w["days"]:
            v += validate_day(day, test_date)
            seen[day.get("date")] = seen.get(day.get("date"), 0) + 1
            if day.get("kind") == "practice_test":
                pts.append(day.get("date"))
    d = start
    while d <= test_date:
        n = seen.get(d.isoformat(), 0)
        if n != 1:
            v.append(f"{d.isoformat()}: must appear exactly once (found {n})")
        d += timedelta(days=1)
    good = [p for p in pts if p and date.fromisoformat(p) < test_date - timedelta(days=3)]
    if len(good) < 2:
        v.append("need at least two practice tests before the test date, none in the final 3 days")
    if any(p and date.fromisoformat(p) >= test_date - timedelta(days=3) for p in pts):
        v.append("no practice test in the final 3 days")
    for k in ("assumptions", "milestones", "contingency"):
        if k not in plan:
            v.append(f"missing {k}")
    return v


def build_plan_prompt(profile_md: str, today: date, test_date: date) -> tuple[str, str]:
    user = (f"Today is {today.isoformat()} ({today.strftime('%A')}). The test date is {test_date.isoformat()}. "
            f"Plan from {today.isoformat()} through {test_date.isoformat()}.\n\nLEARNER PROFILE (markdown):\n\n{profile_md}")
    return PLAN_RULES, user


def generate_plan(conn: sqlite3.Connection, client, today: date | None = None, on_progress=None) -> dict:
    today = today or date.today()
    p = conn.execute("SELECT * FROM profile WHERE id=1").fetchone()
    if p is None:
        raise LookupError("no profile imported")
    test_date = date.fromisoformat(p["test_date"])
    system, user = build_plan_prompt(p["raw_markdown"], today, test_date)
    violations: list[str] = []
    for attempt in range(2):
        prompt = user if not violations else user + "\n\nYour previous plan violated these rules; fix them and return the full JSON again:\n- " + "\n- ".join(violations[:20])
        text = client.complete(system, prompt, on_progress=on_progress) if on_progress else client.complete(system, prompt)
        try:
            plan = extract_json(text)
            violations = validate_plan(plan, today, test_date)
        except ValueError as e:
            plan, violations = {}, [f"output was not valid JSON: {e}"]
        if not violations:
            plan.setdefault("generated_for", today.isoformat())
            plan_store.save_active(conn, plan)
            conn.execute("UPDATE coach_report SET superseded=1 WHERE accepted=0")
            conn.commit()
            return plan
    raise PlanInvalid(violations)
