"""Pure metric functions over the SQLite store (Spec 03 §4.2)."""
import sqlite3
from collections import defaultdict
from datetime import date, timedelta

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
    """Entered scaled scores only. Accuracy is never converted into a score (Spec 22)."""
    secs: dict[int, list] = defaultdict(list)
    for s in conn.execute("SELECT * FROM section_result WHERE section=?", (measure,)):
        secs[s["result_id"]].append(s)
    out = []
    for r in _results(conn):
        scaled = r["scaled_" + measure]
        if scaled is not None:
            out.append({"date": r["date"], "score": scaled, "est": False, "type": r["type"], "source": r["source"]})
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
        "SELECT t.topic, t.correct c, t.total t FROM topic_result t JOIN result r ON r.id=t.result_id"
        " WHERE r.source='entry' ORDER BY r.date, r.id, t.id").fetchall()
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
    """Days with a completed session or any logged work."""
    days = {r["date"] for r in conn.execute("SELECT date FROM study_session WHERE completed=1")}
    return days | {r["date"] for r in conn.execute("SELECT date FROM result WHERE source='entry'")}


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
    return {"done": sum(1 for d in week if d in done), "planned": 7}


def questions_answered(conn, include_seed: bool = False) -> int:
    q = ("SELECT COALESCE(SUM(s.total - s.unanswered),0) FROM section_result s JOIN result r ON r.id=s.result_id"
         + ("" if include_seed else " WHERE r.source='entry'"))
    return conn.execute(q).fetchone()[0]


def days_remaining(profile, today: date) -> int:
    return (date.fromisoformat(profile["test_date"]) - today).days


def stale_days(conn, today: date) -> int | None:
    r = conn.execute("SELECT MAX(date) d FROM result WHERE source='entry'").fetchone()
    return (today - date.fromisoformat(r["d"])).days if r and r["d"] else None


def cause_rows(conn) -> list[dict]:
    from .entry import CAUSES, LEGACY_CAUSE
    rows = []
    for e in conn.execute("SELECT date, topic, error_type, cause FROM error_entry"):
        c = e["cause"] if e["cause"] in CAUSES else LEGACY_CAUSE.get(e["error_type"], "unclear")
        rows.append({"date": e["date"], "topic": e["topic"], "cause": c})
    return rows


def cause_share(conn, today: date, days: int = 30) -> list[dict]:
    from .entry import CAUSES
    since = (today - timedelta(days=days)).isoformat()
    n: dict[str, int] = defaultdict(int)
    for r in cause_rows(conn):
        if r["date"] >= since:
            n[r["cause"]] += 1
    tot = sum(n.values())
    return sorted(({"cause": c, "label": CAUSES[c][0], "n": v, "pct": round(100 * v / tot)} for c, v in n.items()), key=lambda x: -x["n"])


def weekly_causes(conn) -> list[dict]:
    from .entry import CAUSES
    weeks: dict[str, dict] = defaultdict(lambda: {c: 0 for c in CAUSES})
    for r in cause_rows(conn):
        weeks[week_start(r["date"])][r["cause"]] += 1
    return [{"week": w, "total": sum(weeks[w].values()), **weeks[w]} for w in sorted(weeks)][-8:]


def accuracy_trend(conn, today: date, days: int = 14) -> dict:
    def acc(lo: date, hi: date):
        r = conn.execute("SELECT COALESCE(SUM(s.correct),0) c, COALESCE(SUM(s.total - s.unanswered),0) t, COALESCE(SUM(s.total),0) n FROM section_result s"
                         " JOIN result r ON r.id=s.result_id WHERE r.source='entry' AND r.date > ? AND r.date <= ?", (lo.isoformat(), hi.isoformat())).fetchone()
        return (r["c"] / r["n"] if r["n"] else None), r["n"]
    now, nn = acc(today - timedelta(days=days), today)
    before, bn = acc(today - timedelta(days=2 * days), today - timedelta(days=days))
    delta = round(100 * (now - before)) if now is not None and before is not None else None
    return {"pct": round(100 * now) if now is not None else None, "questions": nn, "delta": delta, "prior_questions": bn, "days": days}


def strengths(conn, today: date) -> list[str]:
    from .entry import CAUSES
    out = []
    for t in topic_accuracy(conn):
        if t["acc"] is not None and t["total"] >= 8 and t["acc"] >= 0.8:
            out.append(f"{t['topic'].title()}: {round(100 * t['acc'])}% over {t['total']} questions")
    out += [f"{t['topic'].title()} is improving" for t in topic_accuracy(conn) if t["trend"] == "up" and t["total"] >= 8]
    wk = weekly_causes(conn)
    if len(wk) >= 2:
        a, b = wk[-2], wk[-1]
        for c in CAUSES:
            if a[c] >= 2 and b[c] < a[c]:
                out.append(f"“{CAUSES[c][0]}” misses fell from {a[c]} to {b[c]} this week")
    return out[:6]


def dashboard(conn, profile, today: date) -> dict:
    done = completed_dates(conn)
    return {"scores": best_scores(conn, today), "traj": trajectory(conn, profile),
            "topics": topic_accuracy(conn), "errors": weekly_errors(conn), "pacing": pacing(conn),
            "streak": streak(done, today), "calendar": calendar(done, today), "week": weekly_consistency(conn, today),
            "remaining": days_remaining(profile, today), "stale": stale_days(conn, today),
            "cause_share": cause_share(conn, today), "cause_weeks": weekly_causes(conn), "accuracy": accuracy_trend(conn, today),
            "strengths": strengths(conn, today)}


# ---- Spec 29: where and why mistakes happen -------------------------------------------------

TIMED_TYPES = ("timed_set", "practice_test", "diagnostic")
BUDGET = {"quant": 105, "verbal": 90}  # seconds per question
MIN_POSITION, MIN_OTHER, MIN_QUESTIONS = 8, 5, 10
BUCKETS = ("First third", "Middle third", "Last third")


def _cause_of(e) -> str:
    from .entry import CAUSES, LEGACY_CAUSE
    return e["cause"] if e["cause"] in CAUSES else LEGACY_CAUSE.get(e["error_type"], "unclear")


def bucket(number: int, total: int) -> int:
    return min(2, (3 * (number - 1)) // total)


def position_stats(conn) -> dict:
    """Miss rate by third of the set, split by cause. Only sets whose every miss is numbered count."""
    from .entry import CAUSES
    sets = conn.execute("SELECT r.id, COALESCE(SUM(s.total),0) AS total, COALESCE(SUM(s.correct),0) AS correct FROM result r"
                        " JOIN section_result s ON s.result_id=r.id WHERE r.source='entry' GROUP BY r.id").fetchall()
    rows = [{"label": b, "questions": 0, "misses": 0, "causes": {c: 0 for c in CAUSES}} for b in BUCKETS]
    used = misses = 0
    for s in sets:
        errs = conn.execute("SELECT * FROM error_entry WHERE result_id=?", (s["id"],)).fetchall()
        total = s["total"]
        if errs:
            if any(not e["q_number"] or not e["q_total"] or e["q_number"] > e["q_total"] for e in errs):
                continue
            total = max(e["q_total"] for e in errs)
        elif s["total"] - s["correct"] > 0 or not total:
            continue  # wrong answers exist but none were recorded: unknown, not zero
        used += 1
        for q in range(1, total + 1):
            rows[bucket(q, total)]["questions"] += 1
        for e in errs:
            b = rows[bucket(e["q_number"], e["q_total"])]
            b["misses"] += 1
            b["causes"][_cause_of(e)] += 1
            misses += 1
    for b in rows:
        b["rate"] = round(100 * b["misses"] / b["questions"]) if b["questions"] else None
    return {"buckets": rows, "misses": misses, "sets": used}


def back_to_back(conn) -> dict:
    by: dict[int, set[int]] = defaultdict(set)
    for e in conn.execute("SELECT result_id, q_number FROM error_entry WHERE q_number IS NOT NULL AND q_total IS NOT NULL AND result_id IS NOT NULL"):
        by[e["result_id"]].add(e["q_number"])
    n = sum(len(v) for v in by.values())
    adj = sum(1 for v in by.values() for q in v if q - 1 in v or q + 1 in v)
    return {"misses": n, "adjacent": adj, "pct": round(100 * adj / n) if n else None}


def timed_split(conn) -> list[dict]:
    out = []
    for label, types in (("Timed", TIMED_TYPES), ("Untimed", ("practice_set", "mini_check"))):
        q = ",".join("?" * len(types))
        r = conn.execute(f"SELECT COALESCE(SUM(s.correct),0) c, COALESCE(SUM(s.total),0) n FROM section_result s JOIN result r ON r.id=s.result_id"
                         f" WHERE r.source='entry' AND r.type IN ({q})", types).fetchone()
        out.append({"label": label, "questions": r["n"], "pct": round(100 * r["c"] / r["n"]) if r["n"] else None})
    return out


def pace_split(conn) -> list[dict]:
    groups = {"Within budget": [0, 0], "Over budget": [0, 0]}
    for s in conn.execute("SELECT s.section, s.correct, s.total, s.seconds FROM section_result s JOIN result r ON r.id=s.result_id"
                          " WHERE r.source='entry' AND s.seconds IS NOT NULL AND s.total > 0"):
        g = groups["Within budget" if s["seconds"] / s["total"] <= BUDGET.get(s["section"], 105) else "Over budget"]
        g[0] += s["correct"] or 0
        g[1] += s["total"]
    return [{"label": k, "questions": n, "pct": round(100 * c / n) if n else None} for k, (c, n) in groups.items()]


def topic_causes(conn, limit: int = 5) -> list[dict]:
    from .entry import CAUSES
    by: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in cause_rows(conn):
        by[r["topic"]][r["cause"]] += 1
    out = []
    for t, cs in by.items():
        n = sum(cs.values())
        top = max(cs, key=cs.get)
        out.append({"topic": t, "misses": n, "cause": top, "label": CAUSES[top][0], "pct": round(100 * cs[top] / n)})
    return sorted([x for x in out if x["misses"] >= 3], key=lambda x: -x["misses"])[:limit]


def insights(conn) -> dict:
    """All Spec 29 metrics plus plain-language findings (each only past its minimum sample)."""
    from .entry import CAUSES
    pos, b2b, tm, pace, tc = position_stats(conn), back_to_back(conn), timed_split(conn), pace_split(conn), topic_causes(conn)
    notes: list[str] = []
    f, m, l = pos["buckets"]
    if pos["misses"] >= MIN_POSITION and f["rate"] is not None and l["rate"] is not None:
        top = max(l["causes"], key=l["causes"].get) if l["misses"] else None
        if l["rate"] - f["rate"] >= 10:
            notes.append(f"You miss {l['rate']}% of the last third of a set versus {f['rate']}% of the first third"
                         + (f"; late misses are mostly “{CAUSES[top][0].lower()}”." if top else "."))
        elif f["rate"] - l["rate"] >= 10:
            notes.append(f"You miss {f['rate']}% of the first third versus {l['rate']}% of the last: a slow start, so use the first questions as a warm-up you do not rush.")
        else:
            notes.append("Misses are spread evenly across the set; position is not the issue.")
    if b2b["misses"] >= MIN_OTHER and b2b["pct"] is not None and b2b["pct"] >= 40:
        notes.append(f"{b2b['pct']}% of your misses sit right next to another miss. After one miss, reset before the next question.")
    t, u = tm
    if t["questions"] >= MIN_QUESTIONS and u["questions"] >= MIN_QUESTIONS and u["pct"] - t["pct"] >= 8:
        notes.append(f"Timed accuracy is {t['pct']}% versus {u['pct']}% untimed: the clock costs you more than the content.")
    w, o = pace
    if w["questions"] >= MIN_QUESTIONS and o["questions"] >= MIN_QUESTIONS and w["pct"] is not None and o["pct"] is not None and abs(w["pct"] - o["pct"]) >= 8:
        notes.append(f"Sets within the time budget score {w['pct']}% versus {o['pct']}% when over it.")
    return {"position": pos, "b2b": b2b, "timed": tm, "pace": pace, "topic_causes": tc, "notes": notes,
            "enough_position": pos["misses"] >= MIN_POSITION}


# ---- Spec 30: one set at a time --------------------------------------------------------------

def set_list(conn) -> list[dict]:
    out = []
    for r in conn.execute("SELECT r.id, r.date, r.type, r.label FROM result r WHERE r.source='entry' ORDER BY r.date DESC, r.id DESC LIMIT 60"):
        s = conn.execute("SELECT COALESCE(SUM(correct),0) c, COALESCE(SUM(total),0) n FROM section_result WHERE result_id=?", (r["id"],)).fetchone()
        out.append({"id": r["id"], "date": r["date"], "type": r["type"], "label": r["label"] or r["type"].replace("_", " ").title(),
                    "correct": s["c"], "total": s["n"], "pct": round(100 * s["c"] / s["n"]) if s["n"] else None})
    return out


def set_detail(conn, rid: int, with_seed: bool = False) -> dict | None:
    from .entry import CAUSES
    r = conn.execute("SELECT * FROM result WHERE id=? AND source IN ('entry'" + (",'seed'" if with_seed else "") + ")", (rid,)).fetchone()
    if r is None:
        return None
    secs = conn.execute("SELECT * FROM section_result WHERE result_id=?", (rid,)).fetchall()
    total = sum(s["total"] or 0 for s in secs)
    correct = sum(s["correct"] or 0 for s in secs)
    seconds = sum(s["seconds"] or 0 for s in secs)
    misses = []
    for e in conn.execute("SELECT e.*, g.question_ref, g.what_happened, g.deep_cause, g.pattern, g.rule, g.id AS gid FROM error_entry e"
                          " LEFT JOIN guide_entry g ON g.id=e.guide_entry_id WHERE e.result_id=? ORDER BY COALESCE(e.q_number, 9999), e.id", (rid,)):
        c = _cause_of(e)
        misses.append({"number": e["q_number"], "ref": e["question_ref"], "topic": e["topic"], "cause": c, "label": CAUSES[c][0],
                       "what": e["what_happened"], "deep": e["deep_cause"], "pattern": e["pattern"], "rule": e["rule"], "gid": e["gid"]})
    size = max([e["q_total"] or 0 for e in conn.execute("SELECT q_total FROM error_entry WHERE result_id=?", (rid,))] + [0]) or total
    marks = {m["number"]: m for m in misses if m["number"] and size and m["number"] <= size}
    strip = [{"n": q, "miss": marks.get(q)} for q in range(1, size + 1)] if marks else []
    tips = [dict(t) for t in conn.execute("SELECT * FROM guide_tip WHERE result_id=? ORDER BY seconds_saved DESC", (rid,))]
    art = conn.execute("SELECT path, question_path FROM artifact WHERE result_id=?", (rid,)).fetchall()
    names = lambda col: sorted({n for a in art for n in (a[col] or "").split("\n") if n})
    topics = [dict(t) for t in conn.execute("SELECT topic, correct, total FROM topic_result WHERE result_id=?", (rid,))]
    return {"id": rid, "label": r["label"] or r["type"].replace("_", " ").title(), "date": r["date"], "type": r["type"], "correct": correct, "total": total,
            "pct": round(100 * correct / total) if total else None, "minutes": round(seconds / 60) if seconds else None,
            "sec_per_q": round(seconds / total) if seconds and total else None, "misses": misses, "strip": strip, "tips": tips, "topics": topics,
            "work": names("path"), "questions": names("question_path"), "numbered": len(marks)}


GROUPS = ["Tests and diagnostics", "Quant", "Verbal", "Mixed"]


def set_group(rtype: str, sections: set[str]) -> str:
    if rtype in ("practice_test", "diagnostic"):
        return GROUPS[0]
    if sections == {"quant"}:
        return GROUPS[1]
    if sections == {"verbal"}:
        return GROUPS[2]
    return GROUPS[3]


def set_cards(conn) -> list[dict]:
    """Every logged set, seed baseline included, newest first, each tagged with its group."""
    out = []
    for r in conn.execute("SELECT * FROM result ORDER BY date DESC, id DESC LIMIT 200"):
        secs = conn.execute("SELECT * FROM section_result WHERE result_id=?", (r["id"],)).fetchall()
        total = sum(s["total"] or 0 for s in secs)
        correct = sum(s["correct"] or 0 for s in secs)
        misses = conn.execute("SELECT COUNT(*) FROM error_entry WHERE result_id=?", (r["id"],)).fetchone()[0]
        out.append({"id": r["id"], "date": r["date"], "type": r["type"], "label": r["label"] or r["type"].replace("_", " ").title(),
                    "scaled": {k: r["scaled_" + k] for k in ("quant", "verbal") if r["scaled_" + k] is not None}, "baseline": r["source"] == "seed", "correct": correct, "total": total, "pct": round(100 * correct / total) if total else None,
                    "misses": misses, "group": set_group(r["type"], {s["section"] for s in secs})})
    return out


def grouped_cards(conn) -> list[dict]:
    cards = set_cards(conn)
    return [{"name": g, "cards": [c for c in cards if c["group"] == g]} for g in GROUPS if any(c["group"] == g for c in cards)]


def set_breakdown(conn, rid: int) -> dict | None:
    """The per-set detail plus the section split, scaled scores and the topic and cause distributions."""
    d = set_detail(conn, rid, with_seed=True)
    if d is None:
        return None
    r = conn.execute("SELECT * FROM result WHERE id=?", (rid,)).fetchone()
    d["baseline"] = r["source"] == "seed"
    d["scaled"] = {k: r["scaled_" + k] for k in ("quant", "verbal", "writing") if r["scaled_" + k] is not None}
    d["sections"] = [{"name": f"{s['section'].capitalize()} {s['n']}", "correct": s["correct"], "total": s["total"], "unanswered": s["unanswered"],
                      "pct": round(100 * s["correct"] / s["total"]) if s["total"] else None, "minutes": round(s["seconds"] / 60) if s["seconds"] else None}
                     for s in conn.execute("SELECT * FROM section_result WHERE result_id=? ORDER BY section DESC, n", (rid,))]
    d["unanswered"] = sum(s["unanswered"] or 0 for s in d["sections"])
    for t in d["topics"]:
        t["pct"] = round(100 * t["correct"] / t["total"]) if t["total"] else 0
        t["share"] = round(100 * t["total"] / d["total"]) if d["total"] else 0
    counts: dict[str, dict] = {}
    for m in d["misses"]:
        c = counts.setdefault(m["cause"], {"cause": m["cause"], "label": m["label"], "n": 0})
        c["n"] += 1
    d["cause_dist"] = sorted(({**c, "pct": round(100 * c["n"] / len(d["misses"]))} for c in counts.values()), key=lambda c: -c["n"])
    d["group"] = set_group(r["type"], {s["section"] for s in conn.execute("SELECT section FROM section_result WHERE result_id=?", (rid,))})
    return d
