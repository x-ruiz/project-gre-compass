"""Pure metric functions over the SQLite store (Spec 03 §4.2)."""
import sqlite3
from collections import defaultdict
from datetime import date, timedelta

from . import plan_store

QUANT_LIMITS = {12: 21 * 60, 15: 26 * 60}
VERBAL_LIMITS = {12: 18 * 60, 15: 23 * 60}


def estimate(correct: int, total: int) -> int:
    return round(130 + 40 * (correct / total)) if total else 0


def _results(conn):
    return conn.execute("SELECT * FROM result ORDER BY date, id").fetchall()


def _sections(conn):
    return conn.execute("SELECT s.*, r.date, r.type, r.source, r.focus_topic FROM section_result s"
                        " JOIN result r ON r.id=s.result_id ORDER BY r.date, s.id").fetchall()


def score_series(conn, measure: str) -> list[dict]:
    """Per-result score for 'quant' or 'verbal': scaled if entered, else labeled estimate."""
    secs: dict[int, list] = defaultdict(list)
    for s in conn.execute("SELECT * FROM section_result WHERE section=?", (measure,)):
        secs[s["result_id"]].append(s)
    out = []
    for r in _results(conn):
        scaled = r["scaled_" + measure]
        if scaled is not None:
            out.append({"date": r["date"], "score": scaled, "est": False, "type": r["type"], "source": r["source"]})
        elif secs.get(r["id"]):
            c = sum(s["correct"] or 0 for s in secs[r["id"]])
            t = sum(s["total"] or 0 for s in secs[r["id"]])
            if t:
                out.append({"date": r["date"], "score": estimate(c, t), "est": True, "type": r["type"], "source": r["source"]})
    return out


def _arrow(delta: int) -> str:
    return "up" if delta >= 1 else "down" if delta <= -1 else "flat"


def best_scores(conn, today: date) -> dict:
    out = {}
    base = conn.execute("SELECT * FROM result WHERE source='seed' ORDER BY id LIMIT 1").fetchone()
    for m in ("quant", "verbal"):
        series = score_series(conn, m)
        best = max((p["score"] for p in series), default=None)
        week_ago = (today - timedelta(days=7)).isoformat()
        prior = max((p["score"] for p in series if p["date"] <= week_ago), default=None)
        baseline = base["scaled_" + m] if base else None
        out[m] = {"best": best, "baseline": baseline,
                  "vs_week": _arrow(best - prior) if best is not None and prior is not None else "flat",
                  "vs_baseline": _arrow(best - baseline) if best is not None and baseline is not None else "flat",
                  "delta_baseline": (best - baseline) if best is not None and baseline is not None else 0}
    return out


def trajectory(conn, profile) -> dict:
    """Quant points plus the straight line from baseline to target-low at test date, and the band."""
    series = score_series(conn, "quant")
    base = conn.execute("SELECT date, scaled_quant FROM result WHERE source='seed' ORDER BY id LIMIT 1").fetchone()
    return {"points": series,
            "start": (base["date"], base["scaled_quant"]) if base else None,
            "end_date": profile["test_date"],
            "band": (profile["target_quant_lo"], profile["target_quant_hi"])}


def topic_accuracy(conn) -> list[dict]:
    rows = conn.execute(
        "SELECT r.focus_topic AS topic, r.date, SUM(s.correct) c, SUM(s.total) t FROM section_result s"
        " JOIN result r ON r.id=s.result_id WHERE r.focus_topic IS NOT NULL AND r.source='entry'"
        " GROUP BY r.id ORDER BY r.date, r.id").fetchall()
    by: dict[str, list] = defaultdict(list)
    for r in rows:
        by[r["topic"]].append((r["c"] or 0, r["t"] or 0))
    out = []
    for topic, items in by.items():
        c, t = sum(i[0] for i in items), sum(i[1] for i in items)
        trend = "flat"
        if len(items) >= 2:
            half = len(items) // 2
            a = sum(i[0] for i in items[:half]) / max(1, sum(i[1] for i in items[:half]))
            b = sum(i[0] for i in items[half:]) / max(1, sum(i[1] for i in items[half:]))
            trend = "up" if b - a >= 0.03 else "down" if a - b >= 0.03 else "flat"
        out.append({"topic": topic, "correct": c, "total": t, "acc": c / t if t else None, "trend": trend})
    out.sort(key=lambda x: (x["acc"] is None, x["acc"]))
    if out:
        out[0]["weakest"] = True
    return out


def week_start(d: str) -> str:
    dt = date.fromisoformat(d)
    return (dt - timedelta(days=dt.weekday())).isoformat()


def weekly_errors(conn) -> list[dict]:
    weeks: dict[str, dict] = defaultdict(lambda: {"content_gap": 0, "careless": 0, "time_out": 0})
    for e in conn.execute("SELECT date, error_type FROM error_entry"):
        weeks[week_start(e["date"])][e["error_type"]] += 1
    out = []
    for w in sorted(weeks):
        v = weeks[w]
        tot = sum(v.values())
        out.append({"week": w, "total": tot, **v, **{k + "_pct": round(100 * v[k] / tot) for k in v}})
    return out


def pacing(conn) -> list[dict]:
    out = []
    for s in _sections(conn):
        if s["section"] != "quant":
            continue
        limit = QUANT_LIMITS.get(s["total"]) if s["total"] else None
        attempted = (s["total"] or 0) - (s["unanswered"] or 0)
        out.append({"date": s["date"], "unanswered": s["unanswered"] or 0,
                    "sec_per_q": round(s["seconds"] / s["total"]) if s["seconds"] and s["total"] else None,
                    "buffer": (limit - s["seconds"]) if limit and s["seconds"] else None,
                    "acc_attempted": (s["correct"] or 0) / attempted if attempted > 0 else None})
    return out


def completed_dates(conn) -> set[str]:
    return {r["date"] for r in conn.execute("SELECT date FROM study_session WHERE completed=1")}


def streak(done: set[str], today: date) -> int:
    d = today if today.isoformat() in done else today - timedelta(days=1)
    n = 0
    while d.isoformat() in done:
        n += 1
        d -= timedelta(days=1)
    return n


def longest_streak(done: set[str]) -> int:
    best = cur = 0
    prev = None
    for s in sorted(done):
        d = date.fromisoformat(s)
        cur = cur + 1 if prev and (d - prev).days == 1 else 1
        best, prev = max(best, cur), d
    return best


def calendar(done: set[str], today: date, days: int = 28) -> list[dict]:
    return [{"date": (today - timedelta(days=i)).isoformat(), "done": (today - timedelta(days=i)).isoformat() in done,
             "today": i == 0} for i in range(days - 1, -1, -1)]


def weekly_consistency(conn, today: date) -> dict:
    ws = date.fromisoformat(week_start(today.isoformat()))
    week = [(ws + timedelta(days=i)).isoformat() for i in range(7)]
    done = completed_dates(conn)
    pdays = plan_store.days(plan_store.get_active(conn))
    planned = sum(1 for d in week if pdays.get(d, {}).get("kind") not in (None, "rest")) if pdays else 7
    return {"done": sum(1 for d in week if d in done), "planned": planned or 7}


def questions_answered(conn, include_seed: bool = False) -> int:
    q = ("SELECT COALESCE(SUM(s.total - s.unanswered),0) FROM section_result s JOIN result r ON r.id=s.result_id"
         + ("" if include_seed else " WHERE r.source='entry'"))
    return conn.execute(q).fetchone()[0]


def days_remaining(profile, today: date) -> int:
    return (date.fromisoformat(profile["test_date"]) - today).days


def stale_days(conn, today: date) -> int | None:
    r = conn.execute("SELECT MAX(date) d FROM result WHERE source='entry'").fetchone()
    return (today - date.fromisoformat(r["d"])).days if r and r["d"] else None


def dashboard(conn, profile, today: date) -> dict:
    done = completed_dates(conn)
    return {"scores": best_scores(conn, today), "traj": trajectory(conn, profile),
            "topics": topic_accuracy(conn), "errors": weekly_errors(conn), "pacing": pacing(conn),
            "streak": streak(done, today), "calendar": calendar(done, today), "week": weekly_consistency(conn, today),
            "remaining": days_remaining(profile, today), "stale": stale_days(conn, today)}
