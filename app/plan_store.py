"""Active plan storage and lookups (Spec 05/06 use; metrics read planned days)."""
import json
import sqlite3
from datetime import datetime


def get_active(conn: sqlite3.Connection) -> dict | None:
    row = conn.execute("SELECT id, created_at, body FROM plan WHERE active=1 ORDER BY id DESC LIMIT 1").fetchone()
    if not row:
        return None
    plan = json.loads(row["body"])
    plan["_id"], plan["_created_at"] = row["id"], row["created_at"]
    return plan


def save_active(conn: sqlite3.Connection, plan: dict) -> int:
    clean = {k: v for k, v in plan.items() if not k.startswith("_")}
    with conn:
        conn.execute("UPDATE plan SET active=0")
        cur = conn.execute("INSERT INTO plan (created_at, active, body) VALUES (?,1,?)",
                           (datetime.now().isoformat(timespec="seconds"), json.dumps(clean)))
    return cur.lastrowid


def days(plan: dict | None) -> dict[str, dict]:
    if not plan:
        return {}
    return {d["date"]: d for w in plan.get("weeks", []) for d in w.get("days", [])}
