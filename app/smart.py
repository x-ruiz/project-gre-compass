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
- Official full tests: when the pages are sections of ONE official full-length test (for example POWERPREP), return one set per scored section with kind "practice_test" and the same test name in source, and fill `full_test`: name, date, and the official scaled scores. The score report page lists "Verbal Reasoning", "Quantitative Reasoning" and "Analytical Writing" with the scaled scores (Verbal and Quant 130 to 170, Writing 0 to 6); read them from there whenever that page is among the files. A score report is not a set. Use 0 for any score not shown; never estimate a score from the counts. Books and chapter drills are never "practice_test".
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


def write_files(data_dir: Path, saved: list[tuple[bytes, str]]) -> list[str]:
    up = Path(data_dir) / "uploads"
    up.mkdir(parents=True, exist_ok=True)
    names = []
    for raw, ext in saved:
        name = f"{uuid.uuid4().hex}.{ext}"
        (up / name).write_bytes(raw)
        names.append(name)
    return names


def store_draft(conn: sqlite3.Connection, data_dir: Path, out: dict, text: str, saved: list[tuple[bytes, str]],
                question_saved: list[tuple[bytes, str]] = ()) -> int:
    names, qnames = write_files(data_dir, saved), write_files(data_dir, list(question_saved))
    with conn:
        cur = conn.execute("INSERT INTO artifact (created_at, kind, path, question_path, raw_text, extracted, insights) VALUES (?,?,?,?,?,?,?)",
                           (datetime.now().isoformat(timespec="seconds"), "screenshot" if names else "text", "\n".join(names) or None,
                            "\n".join(qnames) or None, text.strip() or None, json.dumps(out), json.dumps(out.get("insights", []))))
    return cur.lastrowid


def _names(row, col: str) -> list[str]:
    return [n for n in (row[col] or "").split("\n") if n and safe_name(n)]


def _drop_unreferenced(conn: sqlite3.Connection, data_dir: Path, names: list[str]) -> None:
    """Delete uploaded files no remaining artifact row points at (sets from one upload share files)."""
    for name in set(names):
        used = conn.execute("SELECT 1 FROM artifact WHERE (path LIKE ? OR question_path LIKE ?) LIMIT 1", (f"%{name}%", f"%{name}%")).fetchone()
        if not used:
            (Path(data_dir) / "uploads" / name).unlink(missing_ok=True)


def add_question_pdfs(conn: sqlite3.Connection, data_dir: Path, rid: int, files: list[bytes]) -> None:
    """Attach question PDFs to a saved set without any model call (Spec 28)."""
    if conn.execute("SELECT 1 FROM result WHERE id=?", (rid,)).fetchone() is None:
        raise LookupError("result not found")
    _, saved = read_files(files)
    if not saved or any(ext != "pdf" for _, ext in saved):
        raise SmartError("question files must be PDFs")
    names = write_files(data_dir, saved)
    row = conn.execute("SELECT id, question_path FROM artifact WHERE result_id=? ORDER BY id LIMIT 1", (rid,)).fetchone()
    with conn:
        if row is None:
            conn.execute("INSERT INTO artifact (result_id, created_at, kind, question_path) VALUES (?,?,?,?)",
                         (rid, datetime.now().isoformat(timespec="seconds"), "questions", "\n".join(names)))
        else:
            conn.execute("UPDATE artifact SET question_path=? WHERE id=?", ("\n".join([*_names(row, "question_path"), *names]), row["id"]))


def remove_question_pdf(conn: sqlite3.Connection, data_dir: Path, rid: int, name: str) -> None:
    if not safe_name(name):
        raise LookupError("file not found")
    with conn:
        for row in conn.execute("SELECT id, question_path FROM artifact WHERE result_id=?", (rid,)).fetchall():
            keep = [n for n in _names(row, "question_path") if n != name]
            conn.execute("UPDATE artifact SET question_path=? WHERE id=?", ("\n".join(keep) or None, row["id"]))
    _drop_unreferenced(conn, data_dir, [name])


def set_files(conn: sqlite3.Connection, rid: int) -> tuple[list[int], list[str]]:
    """Artifact ids and file names of a set; read before the set is deleted."""
    rows = conn.execute("SELECT id, path, question_path FROM artifact WHERE result_id=?", (rid,)).fetchall()
    return [r["id"] for r in rows], [n for r in rows for n in (*_names(r, "path"), *_names(r, "question_path"))]


def drop_set_files(conn: sqlite3.Connection, data_dir: Path, ids: list[int], names: list[str]) -> None:
    """Remove a deleted set's uploads unless another set from the same upload still uses them."""
    with conn:
        conn.executemany("DELETE FROM artifact WHERE id=?", [(i,) for i in ids])
    _drop_unreferenced(conn, data_dir, names)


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
    names = [*_names(row, "path"), *_names(row, "question_path")]
    with conn:
        conn.execute("DELETE FROM artifact WHERE id=?", (artifact_id,))
    _drop_unreferenced(conn, data_dir, names)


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


def merge_full_test(cleans: list[dict], misses: list[list[dict]], ft: dict) -> tuple[dict, list[dict]]:
    """Sections of one official full test -> one result (Spec 37 §4.2). `ft` holds name, date, quant, verbal, writing as strings."""
    total = sum(s["total"] for c in cleans for s in c["sections"])
    counts: dict[str, int] = {}
    sections, errors, topics, offset = [], [], {}, 0
    for c in cleans:
        for s in c["sections"]:
            counts[s["section"]] = counts.get(s["section"], 0) + 1
            sections.append({**s, "n": counts[s["section"]]})
        for t in c["topic_results"]:
            acc = topics.setdefault(t["topic"], {"topic": t["topic"], "correct": 0, "total": 0})
            acc["correct"] += t["correct"]
            acc["total"] += t["total"]
        for e in c["errors"]:
            errors.append((*e[:3], e[3] + offset, total) if len(e) > 4 and e[3] is not None else e)
        offset += sum(s["total"] for s in c["sections"])
    first = cleans[0]
    probe = entry.validate_result({"date": ft.get("date") or first["date"], "type": "practice_test", "label": ft.get("name") or first["label"] or "",
                                   "quant1_total": "1", "scaled_quant": ft.get("quant", ""), "scaled_verbal": ft.get("verbal", ""), "scaled_writing": ft.get("writing", "")})
    merged = {**first, "date": probe["date"], "label": probe["label"], "focus_topic": None, "sections": sections, "topic_results": list(topics.values()),
              "errors": errors, "scaled_quant": probe["scaled_quant"], "scaled_verbal": probe["scaled_verbal"], "scaled_writing": probe["scaled_writing"]}
    return merged, [m for ms in misses for m in ms]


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
        raise entry.EntryError({"topics": f"topic totals ({sum(t['total'] for t in topics)}) exceed the set total ({clean['sections'][0]['total']}); fix the topic rows or clear them"})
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
            conn.execute("INSERT INTO artifact (result_id, created_at, kind, path, question_path, raw_text, extracted, insights) VALUES (?,?,?,?,?,?,?,NULL)",
                         (rid, row["created_at"], row["kind"], row["path"], row["question_path"], row["raw_text"], row["extracted"]))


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
