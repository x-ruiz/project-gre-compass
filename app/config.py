import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    return Path(os.environ.get("GRE_DATA_DIR") or PROJECT_ROOT / "data")


def ai_model() -> str:
    return os.environ.get("GRE_AI_MODEL") or "claude-sonnet-5-5"
