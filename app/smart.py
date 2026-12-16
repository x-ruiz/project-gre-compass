"""Smart import: screenshots and notes -> structured sets with evidence kept (Spec 15)."""
import base64
import json
import re
import sqlite3
import uuid
from datetime import date, datetime
from pathlib import Path

from . import ai, entry

MAX_BYTES = 5_000_000
MAX_PDF_BYTES = 10_000_000
MAX_PDF_PAGES = 30
MAX_FILES = 4
KINDS = ["practice_set", "timed_set", "mini_check", "practice_test"]
TOPIC_ENUM = list(entry.TOPICS)  # no "other": classify, or leave the list empty

IMPORT_TOOL = {"name": "submit_import", "description": "Submit the sets found in the screenshots and notes.",
               "input_schema": {"type": "object", "properties": {
                   "sets": {"type": "array", "items": {"type": "object", "properties": {
                       "source": {"type": "string", "description": "book, test, or set name as shown"},
                       "date": {"type": "string", "description": "YYYY-MM-DD or empty if unknown"},
                       "section": {"type": "string", "enum": ["quant", "verbal"]},
                       "kind": {"type": "string", "enum": KINDS},
                       "total": {"type": "integer"}, "correct": {"type": "integer"}, "unanswered": {"type": "integer"},
                       "minutes": {"type": "integer", "description": "time used, 0 if unknown"},
                       "topics": {"type": "array", "items": {"type": "object", "properties": {
                           "topic": {"type": "string", "enum": TOPIC_ENUM}, "correct": {"type": "integer"}, "total": {"type": "integer"}},
                           "required": ["topic", "correct", "total"]}},
                       "errors": {"type": "array", "items": {"type": "object", "properties": {
                           "topic": {"type": "string", "enum": TOPIC_ENUM},
                           "error_type": {"type": "string", "enum": ["content_gap", "careless", "time_out"]}},
                           "required": ["topic", "error_type"]}}},
                       "required": ["source", "date", "section", "kind", "total", "correct", "unanswered", "minutes", "topics", "errors"]}},
                   "insights": {"type": "array", "items": {"type": "string"}, "description": "short observations useful for coaching"}},
                   "required": ["sets", "insights"]}}

SYSTEM = """You read GRE practice material: screenshots of graded sets, score tables, and the learner's notes.
Extract every set you can see. Rules:
- Use only what is visible or stated. Never invent numbers. Unknown counts are 0 and unknown dates are empty.
- total is the number of questions, correct is how many were right (green check or marked correct), unanswered is blanks or skipped.
- topics: classify EVERY question into one allowed topic and return counts per topic (the counts must add up to the set total). Use the question content, headings, or labels when visible, and use the learner context below (earlier sets from the same source, topic history) to stay consistent. Mixed sets are the normal case: do not collapse them into one topic. Only if you truly cannot tell, return an empty list; never invent a catch-all topic.
- errors: one row per wrong answer when the cause can be inferred from the material (careless, content_gap, time_out); otherwise leave the list empty.
- insights: short factual observations that would help a coach (pace problems, guessing, topics that tripped them up, how it felt).
- Nothing recognizable: return empty sets.
Reply with JSON matching the schema."""


UNCLASSIFIED = {"other", "mixed", "unknown", "unclassified", "n/a", "none"}


class SmartError(Exception):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.message, self.status = message, status


def pdf_pages(data: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", data))


def sniff(data: bytes) -> tuple[str, str] | None:
    if data.startswith(b"%PDF-"):
        return "application/pdf", "pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    if data[:4] == b"GIF8":
        return "image/gif", "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    return None


def safe_name(name: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-f]{32}\.(png|jpg|gif|webp|pdf)", name))


def context_text(conn: sqlite3.Connection) -> str:
    """What the app already knows, so topic labels stay consistent with earlier analysis."""
    from . import metrics
    recent = []
    for r in conn.execute("SELECT id, label FROM result WHERE source='entry' AND label IS NOT NULL ORDER BY date DESC, id DESC LIMIT 8"):
        topics = [f"{t['topic']} {t['correct']}/{t['total']}" for t in conn.execute("SELECT * FROM topic_result WHERE result_id=?", (r["id"],))]
        if topics:
            recent.append({"source": r["label"], "topics": topics})
    stats = [{"topic": t["topic"], "accuracy": round(t["acc"], 2), "questions": t["total"]} for t in metrics.topic_accuracy(conn)[:6]]
    if not recent and not stats:
        return ""
    return "\n\nLEARNER CONTEXT (earlier analysis): " + json.dumps({"recent_sets": recent, "topic_accuracy": stats})


def extract(client, text: str, images: list[tuple[str, str]], context: str = "") -> dict:
    user = "LEARNER NOTES (may be empty):\n" + (text.strip() or "(none)") + f"\n\nToday is {date.today().isoformat()}." + context
    out = client.complete_json(SYSTEM, user, IMPORT_TOOL, 8000, effort="low", images=images)
    if not isinstance(out, dict) or not out.get("sets"):
        raise SmartError("Nothing recognizable was found. Use the quick set form, or try a clearer screenshot.")
    return out


def read_files(files: list[bytes]) -> tuple[list[tuple[str, str]], list[tuple[bytes, str]]]:
    """Validate uploads (Spec 15/16 limits) -> model images and files to keep."""
    if len(files) > MAX_FILES:
        raise SmartError(f"at most {MAX_FILES} files per import")
    images, saved = [], []
    for raw in files:
        kind = sniff(raw)
        if kind is None:
            raise SmartError("only PNG, JPEG, WebP, GIF images or PDF files are accepted")
        if kind[1] == "pdf":
            if len(raw) > MAX_PDF_BYTES:
                raise SmartError("a PDF must be 10 MB or smaller")
            if pdf_pages(raw) > MAX_PDF_PAGES:
                raise SmartError(f"a PDF can have at most {MAX_PDF_PAGES} pages; split it or send the relevant pages")
        elif len(raw) > MAX_BYTES:
            raise SmartError("each image must be 5 MB or smaller")
        images.append((kind[0], base64.b64encode(raw).decode()))
        saved.append((raw, kind[1]))
    return images, saved


def store_draft(conn: sqlite3.Connection, data_dir: Path, out: dict, text: str, saved: list[tuple[bytes, str]]) -> int:
    up = Path(data_dir) / "uploads"
    up.mkdir(parents=True, exist_ok=True)
    names = []
    for raw, ext in saved:
        name = f"{uuid.uuid4().hex}.{ext}"
        (up / name).write_bytes(raw)
        names.append(name)
    with conn:
        cur = conn.execute("INSERT INTO artifact (created_at, kind, path, raw_text, extracted, insights) VALUES (?,?,?,?,?,?)",
                           (datetime.now().isoformat(timespec="seconds"), "screenshot" if names else "text", "\n".join(names) or None,
                            text.strip() or None, json.dumps(out), json.dumps(out.get("insights", []))))
    return cur.lastrowid


def create_draft(conn: sqlite3.Connection, data_dir: Path, client, text: str, files: list[bytes]) -> tuple[int, dict]:
    images, saved = read_files(files)
    if not images and not text.strip():
        raise SmartError("add a screenshot or paste some notes")
    out = extract(client, text, images, context_text(conn))  # nothing is stored if extraction fails
    return store_draft(conn, data_dir, out, text, saved), out


def discard(conn: sqlite3.Connection, data_dir: Path, artifact_id: int) -> None:
    row = conn.execute("SELECT * FROM artifact WHERE id=? AND result_id IS NULL", (artifact_id,)).fetchone()
    if not row:
        return
    for name in (row["path"] or "").split("\n"):
        if name and safe_name(name):
            (Path(data_dir) / "uploads" / name).unlink(missing_ok=True)
    with conn:
        conn.execute("DELETE FROM artifact WHERE id=?", (artifact_id,))


def parse_topic_lines(text: str) -> list[dict]:
    rows = []
    for line in re.split(r"[\n;,]+", text or ""):
        line = line.strip()
        if not line:
            continue
        m = re.match(r"^(.+?)\s+(\d+)\s*/\s*(\d+)$", line)
        topic = entry.ALIASES.get(m.group(1).strip().lower(), m.group(1).strip().lower()) if m else None
        if m and topic in UNCLASSIFIED:  # not a topic: counts toward scores and pacing only
            continue
        if not m or topic not in entry.TOPICS:
            raise entry.EntryError({"topics": f"could not read {line!r}; use lines like 'geometry 4/6'"})
        rows.append({"topic": topic, "correct": int(m.group(2)), "total": int(m.group(3))})
    return rows


def build_clean(form: dict, i: int) -> dict:
    """One reviewed set from the review form -> a validated result (Spec 15 §4.1)."""
    g = lambda k: (form.get(f"s{i}_{k}") or "").strip()
    sec = g("section") or "quant"
    base = {"date": g("date") or date.today().isoformat(), "type": g("kind") or "practice_set", "label": g("source"),
            f"{sec}1_correct": g("correct"), f"{sec}1_total": g("total"), f"{sec}1_unanswered": g("unanswered"), f"{sec}1_minutes": g("minutes")}
    topics = parse_topic_lines(g("topics"))
    if len(topics) == 1:
        base["focus_topic"] = topics[0]["topic"]
    clean = entry.validate_result(base)
    for t in topics:
        if t["correct"] > t["total"]:
            raise entry.EntryError({"topics": f"{t['topic']}: correct cannot exceed total"})
    if sum(t["total"] for t in topics) > clean["sections"][0]["total"]:
        raise entry.EntryError({"topics": "topic totals exceed the set total"})
    clean["topic_results"] = topics
    clean["errors"] = entry.parse_shorthand(g("errors")) if g("errors") else []
    return clean


def link_artifact(conn: sqlite3.Connection, artifact_id: int, result_ids: list[int], insights: list[str]) -> None:
    row = conn.execute("SELECT * FROM artifact WHERE id=?", (artifact_id,)).fetchone()
    if row is None or not result_ids:
        return
    with conn:
        conn.execute("UPDATE artifact SET result_id=?, insights=? WHERE id=?", (result_ids[0], json.dumps(insights), artifact_id))
        for rid in result_ids[1:]:
            conn.execute("INSERT INTO artifact (result_id, created_at, kind, path, raw_text, extracted, insights) VALUES (?,?,?,?,?,?,NULL)",
                         (rid, row["created_at"], row["kind"], row["path"], row["raw_text"], row["extracted"]))


def recent_insights(conn: sqlite3.Connection, limit: int = 5) -> list[dict]:
    out = []
    for r in conn.execute("SELECT created_at, insights FROM artifact WHERE insights IS NOT NULL ORDER BY id DESC LIMIT ?", (limit * 2,)):
        try:
            items = json.loads(r["insights"])
        except ValueError:
            continue
        if items:
            out.append({"date": r["created_at"][:10], "insights": items})
        if len(out) >= limit:
            break
    return out
