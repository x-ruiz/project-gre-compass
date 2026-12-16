import json
from datetime import date, timedelta


def make_plan(start: date, test: date) -> dict:
    days, d = [], start
    pts = [x for x in (start + timedelta(i) for i in range((test - start).days)) if x.weekday() == 5 and x < test - timedelta(days=3)][:2]
    pts = pts or [x for x in (start + timedelta(i) for i in range((test - start).days - 3)) if x.weekday() >= 5][:2]
    while d <= test:
        if d == test:
            day = {"date": d.isoformat(), "kind": "rest", "minutes": 0, "blocks": []}
        elif d >= test - timedelta(days=3):
            day = {"date": d.isoformat(), "kind": "taper", "minutes": 30, "blocks": [{"topic": "review", "resource": "ETS Official Guide", "count": 5, "timed": False, "done_when": "done"}]}
        elif d in pts:
            day = {"date": d.isoformat(), "kind": "practice_test", "minutes": 200, "blocks": [{"topic": "full test", "resource": "ETS POWERPREP", "count": 54, "timed": True, "done_when": "scored"}]}
        else:
            day = {"date": d.isoformat(), "kind": "study", "minutes": 60, "blocks": [{"topic": "geometry", "resource": "ETS Official Guide ch.3", "count": 10, "timed": False, "done_when": "80%"}]}
        days.append(day)
        d += timedelta(days=1)
    weeks = {}
    for day in days:
        dd = date.fromisoformat(day["date"])
        weeks.setdefault((dd - timedelta(days=dd.weekday())).isoformat(), []).append(day)
    return {"generated_for": start.isoformat(), "assumptions": ["a"], "milestones": [{"date": test.isoformat(), "rule": "r"}],
            "contingency": "retake", "weeks": [{"start": s, "theme": "t", "check_band": "Q158-161", "days": ds} for s, ds in weeks.items()]}


class FakeAI:
    """Stands in for ClaudeClient.complete_json: returns dicts, raises exceptions, or parses text."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def complete_json(self, system, user, tool, max_tokens=0, on_progress=None):
        self.calls.append((system, user))
        if on_progress:
            on_progress(1234)
        r = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(r, Exception):
            raise r
        if isinstance(r, str):
            from app import ai
            return ai.extract_json(r)
        return r
