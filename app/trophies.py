"""Trophy registry, evaluator, and XP (Spec 04)."""
import logging
import sqlite3
from collections import defaultdict
from datetime import date, datetime, timedelta

from . import metrics

log = logging.getLogger("gre.trophies")


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def build_ctx(conn: sqlite3.Connection, today: date) -> dict:
    done = metrics.completed_dates(conn)
    practice_q = [r["scaled_quant"] for r in conn.execute(
        "SELECT scaled_quant FROM result WHERE type='practice_test' AND scaled_quant IS NOT NULL AND source='entry'")]
    base = conn.execute("SELECT scaled_quant FROM result WHERE source='seed' LIMIT 1").fetchone()
    sections = conn.execute(
        "SELECT s.*, r.date FROM section_result s JOIN result r ON r.id=s.result_id"
        " WHERE r.source='entry' AND s.section='quant'").fetchall()
    weekly = metrics.weekly_errors(conn)
    week_q: dict[str, int] = defaultdict(int)
    for s in conn.execute("SELECT s.total, s.unanswered, r.date FROM section_result s JOIN result r ON r.id=s.result_id WHERE r.source='entry'"):
        week_q[metrics.week_start(s["date"])] += (s["total"] or 0) - (s["unanswered"] or 0)
    return {"done": done, "streak_best": metrics.longest_streak(done), "practice_q": practice_q,
            "base_q": base["scaled_quant"] if base else None, "quant_sections": sections,
            "weekly_errors": weekly, "topics": metrics.topic_accuracy(conn), "week_q": week_q, "today": today}


def _streak(n):
    return lambda c: (c["streak_best"] >= n, _clamp(c["streak_best"] / n))


def _first_week(c):
    if not c["done"]:
        return False, 0.0
    d0 = date.fromisoformat(min(c["done"]))
    n = sum(1 for d in c["done"] if date.fromisoformat(d) <= d0 + timedelta(days=6))
    return n >= 7, _clamp(n / 7)


def _zero_unanswered(c):
    ok = any((s["unanswered"] or 0) == 0 and (s["total"] or 0) >= 12 and s["seconds"] for s in c["quant_sections"])
    return ok, 1.0 if ok else 0.0


def _careless_halved(c):
    wk = c["weekly_errors"]
    base = next((w for w in wk if w["total"] >= 5), None)
    if not base or base["careless"] < 2:
        return False, 0.0
    later = [w for w in wk if w["week"] > base["week"]]
    if not later:
        return False, 0.0
    cur = min(w["careless"] for w in later)
    return cur <= base["careless"] / 2, _clamp((base["careless"] - cur) / (base["careless"] / 2))


def _mastery(c):
    best = 0.0
    for t in c["topics"]:
        if t["acc"] is None:
            continue
        if t["total"] >= 20 and t["acc"] >= 0.8:
            return True, 1.0
        best = max(best, min(t["total"] / 20, 1) * min(t["acc"] / 0.8, 1))
    return False, _clamp(best)


def _q_at(v):
    return lambda c: (bool(c["practice_q"]) and max(c["practice_q"]) >= v,
                      _clamp(max(c["practice_q"]) / v) if c["practice_q"] else 0.0)


def _pb_quant(c):
    ok = bool(c["practice_q"]) and c["base_q"] is not None and max(c["practice_q"]) > c["base_q"]
    return ok, 1.0 if ok else 0.0


def _fast_section(c):
    t = sorted((s["seconds"] for s in c["quant_sections"] if (s["unanswered"] or 0) == 0 and s["seconds"]))
    return len(t) >= 2, _clamp(len(t) / 2)


def _big_week(c):
    best = max(c["week_q"].values(), default=0)
    return best >= 50, _clamp(best / 50)


TROPHIES = [
    {"id": "first_week", "name": "First Week Done", "icon": "🌱", "desc": "Complete 7 sessions in your first 7 days.", "fn": _first_week},
    {"id": "streak_7", "name": "7-Day Streak", "icon": "🔥", "desc": "Study 7 days in a row.", "fn": _streak(7)},
    {"id": "streak_30", "name": "30-Day Streak", "icon": "🌋", "desc": "Study 30 days in a row.", "fn": _streak(30)},
    {"id": "zero_unanswered", "name": "Finisher", "icon": "⏱️", "desc": "Finish a timed quant section with zero unanswered.", "fn": _zero_unanswered},
    {"id": "careless_halved", "name": "Steady Hands", "icon": "🎯", "desc": "Cut weekly careless errors in half vs your first full week.", "fn": _careless_halved},
    {"id": "topic_mastery", "name": "Topic Master", "icon": "🧠", "desc": "80%+ accuracy on a topic across 20+ questions.", "fn": _mastery},
    {"id": "q162", "name": "First Q162", "icon": "🥉", "desc": "Score Q162+ on a practice test.", "fn": _q_at(162)},
    {"id": "q163", "name": "First Q163", "icon": "🥈", "desc": "Score Q163+ on a practice test.", "fn": _q_at(163)},
    {"id": "q165", "name": "First Q165", "icon": "🥇", "desc": "Score Q165+ on a practice test.", "fn": _q_at(165)},
    {"id": "pb_quant", "name": "Personal Best", "icon": "📈", "desc": "Beat your baseline Quant on a practice test.", "fn": _pb_quant},
    {"id": "fast_section", "name": "Speed Run", "icon": "⚡", "desc": "Finish two full quant sections with zero unanswered.", "fn": _fast_section},
    {"id": "big_week", "name": "Volume Week", "icon": "📚", "desc": "Answer 50 questions in one week.", "fn": _big_week},
]


def evaluate(conn: sqlite3.Connection, today: date | None = None) -> list[str]:
    """Record unlocks (idempotent). Returns newly unlocked ids."""
    today = today or date.today()
    ctx = build_ctx(conn, today)
    have = {r["trophy_id"] for r in conn.execute("SELECT trophy_id FROM trophy_unlock")}
    new = []
    for t in TROPHIES:
        if t["id"] in have:
            continue
        try:
            ok, _ = t["fn"](ctx)
        except Exception:  # one broken rule must not block the others
            log.exception("trophy %s failed", t["id"])
            continue
        if ok:
            conn.execute("INSERT OR IGNORE INTO trophy_unlock (trophy_id, unlocked_at, seen) VALUES (?,?,0)",
                         (t["id"], datetime.now().isoformat(timespec="seconds")))
            new.append(t["id"])
    conn.commit()
    return new


def case(conn: sqlite3.Connection, today: date | None = None) -> list[dict]:
    today = today or date.today()
    ctx = build_ctx(conn, today)
    got = {r["trophy_id"]: r["unlocked_at"] for r in conn.execute("SELECT * FROM trophy_unlock")}
    out = []
    for t in TROPHIES:
        try:
            _, prog = t["fn"](ctx)
        except Exception:
            prog = 0.0
        out.append({"id": t["id"], "name": t["name"], "icon": t["icon"], "desc": t["desc"],
                    "earned": t["id"] in got, "when": got.get(t["id"], "")[:10], "progress": 1.0 if t["id"] in got else prog})
    return out


def next_within_reach(items: list[dict]) -> dict | None:
    locked = [t for t in items if not t["earned"]]
    return max(locked, key=lambda t: t["progress"]) if locked else None


def unseen(conn: sqlite3.Connection) -> list[dict]:
    meta = {t["id"]: t for t in TROPHIES}
    return [{"name": meta[r["trophy_id"]]["name"], "desc": meta[r["trophy_id"]]["desc"]}
            for r in conn.execute("SELECT trophy_id FROM trophy_unlock WHERE seen=0") if r["trophy_id"] in meta]


def mark_seen(conn: sqlite3.Connection) -> None:
    conn.execute("UPDATE trophy_unlock SET seen=1")
    conn.commit()


def xp(conn: sqlite3.Connection) -> dict:
    sessions = conn.execute("SELECT COUNT(*) FROM study_session WHERE completed=1").fetchone()[0]
    earned = conn.execute("SELECT COUNT(*) FROM trophy_unlock").fetchone()[0]
    total = sessions * 50 + metrics.questions_answered(conn) * 2 + earned * 100
    level = 1
    while 100 * (level + 1) * level // 2 <= total:
        level += 1
    start, nxt = 100 * level * (level - 1) // 2, 100 * (level + 1) * level // 2
    return {"xp": total, "level": level, "into": total - start, "span": nxt - start,
            "frac": (total - start) / (nxt - start)}
