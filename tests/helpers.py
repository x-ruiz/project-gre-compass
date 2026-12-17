import json
from datetime import date, timedelta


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
