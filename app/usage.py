"""AI usage records and cost estimates (Spec 16)."""
import sqlite3
from datetime import datetime

from . import config


def cost(model: str, input_tokens: int, output_tokens: int) -> float | None:
    price = config.PRICES.get(model)
    if price is None:
        return None
    return (input_tokens * price[0] + output_tokens * price[1]) / 1_000_000


def record(conn: sqlite3.Connection, purpose: str, model: str, input_tokens: int, output_tokens: int) -> None:
    with conn:
        conn.execute("INSERT INTO ai_usage (created_at, purpose, model, input_tokens, output_tokens) VALUES (?,?,?,?,?)",
                     (datetime.now().isoformat(timespec="seconds"), purpose, model, int(input_tokens), int(output_tokens)))


def summary(conn: sqlite3.Connection) -> dict:
    rows = conn.execute("SELECT purpose, model, COUNT(*) n, SUM(input_tokens) i, SUM(output_tokens) o FROM ai_usage GROUP BY purpose, model").fetchall()
    by: dict[str, dict] = {}
    total = {"calls": 0, "input": 0, "output": 0, "cost": 0.0, "complete": True}
    for r in rows:
        c = cost(r["model"], r["i"], r["o"])
        b = by.setdefault(r["purpose"], {"calls": 0, "input": 0, "output": 0, "cost": 0.0})
        b["calls"] += r["n"]; b["input"] += r["i"]; b["output"] += r["o"]; b["cost"] += c or 0.0
        total["calls"] += r["n"]; total["input"] += r["i"]; total["output"] += r["o"]; total["cost"] += c or 0.0
        if c is None:
            total["complete"] = False
    return {"total": total, "by_purpose": by}
