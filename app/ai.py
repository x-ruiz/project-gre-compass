"""Claude client and plan validation (Specs 05, 09)."""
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


usage_sink = None  # set by the app: callable(purpose, model, input_tokens, output_tokens)


class ClaudeClient:
    """Thin streaming wrapper; the only network egress in the app."""

    sink = None  # per-account usage recorder; falls back to the module sink

    def __init__(self, api_key: str):
        import anthropic
        self._c = anthropic.Anthropic(api_key=api_key)

    def complete_json(self, system: str, user: str, tool: dict, max_tokens: int = 24000, on_progress=None, effort: str = "medium", images=None) -> dict:
        """Structured output: the API constrains the reply to the schema (forced tool_choice is rejected on this model)."""
        parts: list[str] = []
        size = 0
        try:
            with self._c.messages.stream(
                model=config.ai_model(), max_tokens=max_tokens, system=system,
                messages=[{"role": "user", "content": [
                    *[({"type": "document", "source": {"type": "base64", "media_type": mt, "data": b64}} if mt == "application/pdf"
                       else {"type": "image", "source": {"type": "base64", "media_type": mt, "data": b64}}) for mt, b64 in (images or [])],
                    {"type": "text", "text": user}]}],
                output_config={"effort": effort, "format": {"type": "json_schema", "schema": strict_schema(tool["input_schema"])}},
            ) as stream:
                for chunk in stream.text_stream:
                    parts.append(chunk)
                    size += len(chunk)
                    if on_progress:
                        on_progress(size)
                msg = stream.get_final_message()
        except Exception as e:  # network, auth, rate limit
            raise AIError(f"{type(e).__name__}: {e}") from e
        u = getattr(msg, "usage", None)
        sink = self.sink or usage_sink
        if sink and u is not None:
            try:
                sink(tool["name"], config.ai_model(), u.input_tokens, u.output_tokens)
            except Exception:  # metering must never break a request
                pass
        if msg.stop_reason == "max_tokens":
            raise AIError("the reply hit the output token limit and was cut off; try again")
        if msg.stop_reason == "refusal":
            raise AIError("the model declined this request")
        try:
            return json.loads("".join(parts))
        except ValueError as e:
            raise AIError(f"the model returned malformed JSON despite the schema: {e}") from e


def strict_schema(node):
    """Structured outputs require additionalProperties:false on every object."""
    if isinstance(node, dict):
        out = {k: strict_schema(v) for k, v in node.items()}
        if out.get("type") == "object":
            out["additionalProperties"] = False
        return out
    if isinstance(node, list):
        return [strict_schema(x) for x in node]
    return node


def default_client() -> ClaudeClient:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise MissingKey("ANTHROPIC_API_KEY is not set; export it in the shell that runs gre-compass")
    return ClaudeClient(key)


def extract_json(text: str) -> dict:
    i, j = text.find("{"), text.rfind("}")
    if i < 0 or j <= i:
        raise ValueError("no JSON object in model output")
    return json.loads(text[i:j + 1])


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
    mins_list = [b.get("minutes") for b in day["blocks"] if isinstance(b, dict)]
    if mins_list and all(isinstance(m, int) for m in mins_list):  # time-boxed blocks (Spec 11)
        total = sum(mins_list)
        if kind in ("study", "check") and total != mins:
            v.append(f"{tag}: blocks total {total} minutes but the day is {mins}")
        elif kind == "practice_test" and not mins - 15 <= total <= mins:
            v.append(f"{tag}: blocks total {total} minutes but the day is {mins}")
        elif kind == "taper" and total > mins:
            v.append(f"{tag}: taper blocks total {total} minutes, over {mins}")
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
