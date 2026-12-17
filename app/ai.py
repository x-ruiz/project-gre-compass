"""Claude client and shared AI errors."""
import json
import os
import re
import sqlite3
from datetime import date, datetime, timedelta

from . import config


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
