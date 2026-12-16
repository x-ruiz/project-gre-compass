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

    def complete_json(self, system, user, tool, max_tokens=0, on_progress=None, effort=None, images=None):
        self.calls.append((system, user))
        self.images = images
        if on_progress:
            on_progress(1234)
        r = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(r, Exception):
            raise r
        if isinstance(r, str):
            from app import ai
            return ai.extract_json(r)
        return r


FOCUS_TYPE = {"study": "timed_quant", "check": "mini_check", "practice_test": "full_test", "taper": "untimed_quant"}


class PlanFake:
    """Fake model for the two-stage planner: answers submit_outline and submit_week from the prompt."""

    def __init__(self, outline_patch=None, week_patch=None, resource="ETS Official Guide ch.3"):
        self.calls = []
        self.outline_patch, self.week_patch, self.resource = outline_patch, week_patch, resource
        self.week_calls = 0

    def complete_json(self, system, user, tool, max_tokens=0, on_progress=None, effort=None, images=None):
        import re
        self.calls.append((tool["name"], system, user))
        if on_progress:
            on_progress(100)
        if tool["name"] == "submit_outline":
            starts = json.loads(re.search(r"WEEK STARTS \(Mondays\): (\[.*?\])", user).group(1).replace("'", '"'))
            begin = date.fromisoformat(re.search(r"Plan from (\d{4}-\d{2}-\d{2})", user).group(1))
            test = date.fromisoformat(re.search(r"Test date (\d{4}-\d{2}-\d{2})", user).group(1))
            need = int(re.search(r"at least (\d+) practice_test_dates", user).group(1))
            sats = [begin + timedelta(i) for i in range((test - begin).days - 3)]
            sats = [d.isoformat() for d in sats if d.weekday() == 5][:max(need, 0)]
            out = {"assumptions": ["a"], "practice_test_dates": sats, "milestones": [{"date": test.isoformat(), "rule": "r"}],
                   "contingency": "retake",
                   "weeks": [{"start": s, "theme": "t", "check_band": "Q158-161", "check_date": (date.fromisoformat(s) + timedelta(days=2)).isoformat(),
                              "focus": ["geometry"]} for s in starts]}
            return self.outline_patch(out) if self.outline_patch else out
        self.week_calls += 1
        dates = json.JSONDecoder().raw_decode(user.split("DATES:\n", 1)[1])[0]
        out = {"days": [{"date": d["date"], "blocks": [{"topic": "geometry", "resource": self.resource, "type": FOCUS_TYPE[d["kind"]],
                                                           "minutes": d["focus_minutes"], "done_when": "8 of 10 correct in 15 min"}]} for d in dates]}
        return self.week_patch(out, self.week_calls) if self.week_patch else out
