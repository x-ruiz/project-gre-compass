import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    return Path(os.environ.get("GRE_DATA_DIR") or PROJECT_ROOT / "data")


def ai_model() -> str:
    return os.environ.get("GRE_AI_MODEL") or "claude-sonnet-5-5"


# USD per million tokens (input, output). Estimates only; prompts over 100K tokens on Haiku 5.5 cost more.
PRICES = {"claude-sonnet-5-5": (2.0, 10.0), "claude-sonnet-5": (2.0, 10.0), "claude-opus-5-5": (4.0, 20.0),
          "claude-opus-5": (5.0, 25.0), "claude-haiku-5-5": (0.10, 0.50), "claude-haiku-4-5": (1.0, 5.0)}
