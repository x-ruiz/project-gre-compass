"""Training data entry: validation, shorthand errors, report parsing (Spec 02)."""
import re
import sqlite3
from datetime import date

QUANT_TOPICS = ["arithmetic", "number properties", "algebra", "geometry", "word problems",
                "data interpretation", "quantitative comparison"]
VERBAL_TOPICS = ["reading comprehension", "text completion", "sentence equivalence", "vocabulary"]
TOPICS = QUANT_TOPICS + VERBAL_TOPICS
ALIASES = {"di": "data interpretation", "qc": "quantitative comparison", "rc": "reading comprehension",
           "tc": "text completion", "se": "sentence equivalence", "np": "number properties",
           "wp": "word problems", "vocab": "vocabulary"}
TYPES = ["timed_set", "mini_check", "practice_test"]
ERROR_TYPES = {"content": "content_gap", "careless": "careless", "time": "time_out",
               "timeout": "time_out", "time-out": "time_out"}
SECTION_ROWS = [("quant", 1), ("quant", 2), ("verbal", 1), ("verbal", 2)]


class EntryError(Exception):
    def __init__(self, errors: dict[str, str]):
        super().__init__(", ".join(f"{k}: {v}" for k, v in errors.items()))
        self.errors = errors


def _int(v, lo=None, hi=None):
    v = (v or "").strip()
    if v == "":
        return None
    n = int(v)
    if (lo is not None and n < lo) or (hi is not None and n > hi):
        raise ValueError
    return n


def validate_result(form: dict) -> dict:
    errors: dict[str, str] = {}
    try:
        d = date.fromisoformat((form.get("date") or "").strip())
        if d > date.today():
            errors["date"] = "cannot be in the future"
    except ValueError:
        errors["date"] = "needs a valid date"
        d = None
    typ = form.get("type")
    if typ not in TYPES:
        errors["type"] = f"must be one of {', '.join(TYPES)}"
    topic = (form.get("focus_topic") or "").strip().lower() or None
    if topic and topic not in TOPICS:
        errors["focus_topic"] = "unknown topic; use one of: " + ", ".join(TOPICS)
    scaled = {}
    for key, lo, hi in (("scaled_quant", 130, 170), ("scaled_verbal", 130, 170)):
        try:
            scaled[key] = _int(form.get(key), lo, hi)
        except ValueError:
            errors[key] = f"must be a whole number {lo}-{hi}"
    w = (form.get("scaled_writing") or "").strip()
    scaled["scaled_writing"] = None
    if w:
        try:
            wf = float(w)
            if not 0 <= wf <= 6 or (wf * 2) % 1:
                raise ValueError
            scaled["scaled_writing"] = wf
        except ValueError:
            errors["scaled_writing"] = "must be 0-6 in 0.5 steps"
    sections = []
    for sec, n in SECTION_ROWS:
        p = f"{sec}{n}_"
        if not (form.get(p + "total") or "").strip():
            continue
        label = f"{sec} {n}"
        try:
            total = _int(form.get(p + "total"), 1)
            correct = _int(form.get(p + "correct"), 0) or 0
            unanswered = _int(form.get(p + "unanswered"), 0) or 0
            minutes = (form.get(p + "minutes") or "").strip()
            seconds = int(round(float(minutes) * 60)) if minutes else None
            if seconds is not None and seconds < 0:
                raise ValueError
        except ValueError:
            errors[label] = "counts must be whole numbers, total ≥ 1, time ≥ 0"
            continue
        if correct + unanswered > total:
            errors[label] = "correct + unanswered cannot exceed total"
            continue
        sections.append({"section": sec, "n": n, "correct": correct, "total": total,
                         "unanswered": unanswered, "seconds": seconds})
    if not sections and "date" not in errors and not any(scaled.values()):
        errors["sections"] = "enter at least one section (total questions required)"
    if errors:
        raise EntryError(errors)
    return {"date": d.isoformat(), "type": typ, "focus_topic": topic, "sections": sections, **scaled}


def save_result(conn: sqlite3.Connection, clean: dict) -> int:
    with conn:
        cur = conn.execute(
            "INSERT INTO result (date,type,source,focus_topic,scaled_quant,scaled_verbal,scaled_writing)"
            " VALUES (?,?,?,?,?,?,?)",
            (clean["date"], clean["type"], "entry", clean["focus_topic"], clean["scaled_quant"],
             clean["scaled_verbal"], clean["scaled_writing"]))
        for s in clean["sections"]:
            conn.execute("INSERT INTO section_result (result_id,section,n,correct,total,unanswered,seconds)"
                         " VALUES (?,?,?,?,?,?,?)",
                         (cur.lastrowid, s["section"], s["n"], s["correct"], s["total"], s["unanswered"], s["seconds"]))
    return cur.lastrowid


def parse_shorthand(text: str) -> list[tuple[str, str]]:
    """'3 geometry careless, 2 data interpretation content' -> [(topic, type), ...] one per error."""
    rows, bad = [], []
    for part in re.split(r"[,\n;]+", text):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^(\d+)\s+(.+?)\s+([A-Za-z-]+)$", part)
        if not m:
            bad.append(part)
            continue
        count, topic, typ = int(m.group(1)), m.group(2).strip().lower(), m.group(3).lower()
        topic = ALIASES.get(topic, topic)
        if typ not in ERROR_TYPES or topic not in TOPICS or count < 1:
            bad.append(part)
            continue
        rows += [(topic, ERROR_TYPES[typ])] * count
    if bad:
        raise EntryError({"lines": "could not parse: " + " | ".join(bad)})
    if not rows:
        raise EntryError({"lines": "nothing to log"})
    return rows


def save_errors(conn: sqlite3.Connection, rows, result_id: int | None, when: str | None = None, note: str | None = None) -> int:
    when = when or date.today().isoformat()
    with conn:
        for topic, etype in rows:
            conn.execute("INSERT INTO error_entry (result_id,date,topic,error_type,note) VALUES (?,?,?,?,?)",
                         (result_id, when, topic, etype, note))
    return len(rows)


def save_session(conn: sqlite3.Connection, form: dict) -> None:
    errors = {}
    try:
        d = date.fromisoformat((form.get("date") or "").strip())
    except ValueError:
        errors["date"] = "needs a valid date"
    try:
        minutes = _int(form.get("minutes") or "60", 0, 600)
    except ValueError:
        errors["minutes"] = "must be 0-600"
    topic = (form.get("focus_topic") or "").strip().lower() or None
    if topic and topic not in TOPICS:
        errors["focus_topic"] = "unknown topic"
    if errors:
        raise EntryError(errors)
    done = 1 if form.get("completed", "on") in ("on", "1", "true") else 0
    with conn:
        conn.execute(
            "INSERT INTO study_session (date,completed,minutes,focus_topic) VALUES (?,?,?,?)"
            " ON CONFLICT(date) DO UPDATE SET completed=excluded.completed, minutes=excluded.minutes,"
            " focus_topic=excluded.focus_topic",
            (d.isoformat(), done, minutes, topic))


def parse_report(text: str) -> dict:
    """Best-effort parse of a pasted score report into form prefill values."""
    out: dict = {}
    for key, pat in (("scaled_verbal", r"Verbal Reasoning\D{0,25}?(\d{3})"),
                     ("scaled_quant", r"Quantitative Reasoning\D{0,25}?(\d{3})"),
                     ("scaled_writing", r"Analytical Writing\D{0,25}?(\d(?:\.\d)?)")):
        m = re.search(pat, text, re.I)
        if m:
            out[key] = m.group(1)
    for m in re.finditer(r"(Verbal|Quant\w*)[^\n]{0,40}?section\s*(\d)\D{0,8}(\d+)\s*/\s*(\d+)", text, re.I):
        sec = "verbal" if m.group(1).lower().startswith("v") else "quant"
        p = f"{sec}{m.group(2)}_"
        out[p + "correct"], out[p + "total"] = m.group(3), m.group(4)
    if not out:
        raise EntryError({"report": "no scores or section counts recognized; use the manual form"})
    return out
