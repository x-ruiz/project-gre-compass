"""Study guide: skill-driven root-cause analysis and an ongoing reference sheet (Spec 18)."""
import base64
import json
import re
import sqlite3
from datetime import date, datetime
from pathlib import Path

from . import ai, entry, smart

SKILL_PATH = Path(__file__).parent / "skills" / "gre-study-guide" / "SKILL.md"
SHALLOW = re.compile(r"^\W*(added|subtracted|multiplied|divided|calculated|computed)\s+(it\s+)?(wrong|incorrectly)\W*$|^\W*(careless( mistake| error)?|arithmetic (error|mistake)|misread|silly (mistake|error)|ran out of time|didn'?t know)\W*$", re.I)
S = {"type": "string"}
MISS = {"type": "object", "properties": {
    "question_ref": S, "topic": {"type": "string", "enum": list(entry.TOPICS)}, "cause": {"type": "string", "enum": list(entry.CAUSES)},
    "what_happened": S, "deep_cause": S, "pattern": S, "trigger": S, "rule": S},
    "required": ["question_ref", "topic", "cause", "what_happened", "deep_cause", "pattern", "trigger", "rule"]}
REASSESS_TOOL = {"name": "submit_reassess", "description": "Submit the corrected analysis of one miss.", "input_schema": MISS}
GUIDE_TOOL = {"name": "submit_guide", "description": "Submit root-cause entries and the rebuilt reference sheet.",
              "input_schema": {"type": "object", "properties": {
                  "entries": {"type": "array", "items": {"type": "object", "properties": {
                      "question_ref": S, "topic": {"type": "string", "enum": [*entry.TOPICS, ""]}, "what_happened": S, "deep_cause": S,
                      "pattern": S, "trigger": S, "rule": S},
                      "required": ["question_ref", "topic", "what_happened", "deep_cause", "pattern", "trigger", "rule"]}},
                  "tips": {"type": "array", "description": "faster methods seen in the shown work; empty if no work is visible", "items": {"type": "object", "properties": {
                      "question_ref": S, "topic": {"type": "string", "enum": [*entry.TOPICS, ""]}, "what_you_did": S, "faster_way": S,
                      "seconds_saved": {"type": "integer"}}, "required": ["question_ref", "topic", "what_you_did", "faster_way", "seconds_saved"]}},
                  "lessons_found": {"type": "array", "items": S, "description": "lessons the learner wrote inside the documents, verbatim"},
                  "sheet": {"type": "object", "properties": {
                      "top_rules": {"type": "array", "items": S}, "before_each_question": {"type": "array", "items": S},
                      "by_pattern": {"type": "array", "items": {"type": "object", "properties": {
                          "pattern": S, "trigger": S, "rule": S, "example": S}, "required": ["pattern", "trigger", "rule", "example"]}},
                      "faster_methods": {"type": "array", "items": S}, "formulas": {"type": "array", "items": S}, "pacing": {"type": "array", "items": S}},
                      "required": ["top_rules", "before_each_question", "by_pattern", "faster_methods", "formulas", "pacing"]}},
                  "required": ["entries", "tips", "lessons_found", "sheet"]}}


class GuideError(Exception):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.message, self.status = message, status


def skill_text() -> str:
    return re.sub(r"\A---\n.*?\n---\n", "", SKILL_PATH.read_text(), flags=re.S).strip()


def system_prompt() -> str:
    return (skill_text() + "\n\nYou are running inside the study app. Analyze only questions the learner got wrong or guessed; use the supplied topic list; "
            "reuse existing pattern names exactly when they fit. Return `entries` for the new analysis only, plus `tips` (faster methods with seconds saved, only from visible work), `lessons_found` (lessons written in the documents, verbatim) and the full rebuilt `sheet`.")


def stored(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM guide_entry ORDER BY id")]


def pattern_counts(entries: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for e in entries:
        if e["kind"] == "mistake" and e["pattern"]:
            out[e["pattern"]] = out.get(e["pattern"], 0) + 1
    return out


def validate(out: dict) -> list[str]:
    v = []
    if not isinstance(out, dict) or not isinstance(out.get("entries"), list) or not isinstance(out.get("sheet"), dict):
        return ["reply must contain entries and sheet"]
    for i, e in enumerate(out["entries"], 1):
        cause = (e.get("deep_cause") or "").strip()
        if len(cause) < 25 or SHALLOW.match(cause):
            v.append(f"entry {i} ({e.get('question_ref', '?')}): deep_cause is a symptom; name the decision that went wrong")
        if not (e.get("rule") or "").strip() or not (e.get("pattern") or "").strip():
            v.append(f"entry {i}: pattern and rule are required")
        if e.get("topic") and e["topic"] not in entry.TOPICS:
            v.append(f"entry {i}: unknown topic")
    for i, t in enumerate(out.get("tips", []), 1):
        if not (t.get("faster_way") or "").strip() or not (t.get("what_you_did") or "").strip() or not 0 < int(t.get("seconds_saved") or 0) <= 300:
            v.append(f"tip {i}: needs what_you_did, faster_way and seconds_saved between 1 and 300")
    sh = out["sheet"]
    if len(sh.get("faster_methods", [])) > 6:
        v.append("faster_methods has at most 6 items")
    if len(sh.get("top_rules", [])) > 8:
        v.append("top_rules has at most 8 items")
    if len(sh.get("before_each_question", [])) > 4:
        v.append("before_each_question has at most 4 items")
    return v


def user_text(conn: sqlite3.Connection, lessons: str) -> str:
    ents = stored(conn)
    prior = [{"pattern": p, "count": n} for p, n in pattern_counts(ents).items()]
    keep = [{k: e[k] for k in ("kind", "question_ref", "topic", "deep_cause", "pattern", "rule", "lesson")} for e in ents[-60:]]
    tips = [dict(r) for r in conn.execute("SELECT question_ref, topic, what_you_did, faster_way, seconds_saved FROM guide_tip ORDER BY id DESC LIMIT 40")]
    notes = [{"question_ref": e["question_ref"], "correction": e["user_note"]} for e in ents if e.get("user_note")][-20:]
    return ("LEARNER CORRECTIONS (authoritative; never repeat these assumptions): " + json.dumps(notes) + "\nSTORED TIPS: " + json.dumps(tips) + "\nEXISTING PATTERNS: " + json.dumps(prior) + "\nSTORED ENTRIES (for rebuilding the sheet): " + json.dumps(keep)
            + "\nALLOWED TOPICS: " + ", ".join(entry.TOPICS) + "\nLEARNER LESSONS (authoritative, verbatim):\n" + (lessons.strip() or "(none)")
            + f"\n\nToday is {date.today().isoformat()}.")


def analyze(conn: sqlite3.Connection, client, lessons: str, files: list[bytes]) -> int:
    if len(files) > smart.MAX_FILES:
        raise GuideError(f"at most {smart.MAX_FILES} files per run")
    images = []
    for raw in files:
        kind = smart.sniff(raw)
        if kind is None:
            raise GuideError("only PNG, JPEG, WebP, GIF images or PDF files are accepted")
        if kind[1] == "pdf" and (len(raw) > smart.MAX_PDF_BYTES or smart.pdf_pages(raw) > smart.MAX_PDF_PAGES):
            raise GuideError(f"a PDF must be 10 MB or smaller and at most {smart.MAX_PDF_PAGES} pages")
        if kind[1] != "pdf" and len(raw) > smart.MAX_BYTES:
            raise GuideError("each image must be 5 MB or smaller")
        images.append((kind[0], base64.b64encode(raw).decode()))
    lessons = lessons.strip()[:6000]
    if not images and not lessons and not conn.execute("SELECT 1 FROM guide_entry").fetchone():
        raise GuideError("add a PDF or screenshot of your questions, or write down some lessons")
    user, problems = user_text(conn, lessons), []
    for _ in range(2):
        prompt = user if not problems else user + "\n\nFix these problems and return the full JSON again:\n- " + "\n- ".join(problems)
        try:
            out = client.complete_json(system_prompt(), prompt, GUIDE_TOOL, 16000, effort="medium", images=images)
            problems = validate(out)
        except ValueError as e:
            out, problems = {}, [f"not valid JSON: {e}"]
        if not problems:
            break
    else:
        raise ai.PlanInvalid(problems)
    now = datetime.now().isoformat(timespec="seconds")
    with conn:
        for e in out["entries"]:
            conn.execute("INSERT INTO guide_entry (created_at,kind,question_ref,topic,what_happened,deep_cause,pattern,trigger,rule) VALUES (?,?,?,?,?,?,?,?,?)",
                         (now, "mistake", e["question_ref"], e.get("topic") or None, e["what_happened"], e["deep_cause"], e["pattern"].strip().lower(), e["trigger"], e["rule"]))
        for t in out.get("tips", []):
            conn.execute("INSERT INTO guide_tip (created_at,question_ref,topic,what_you_did,faster_way,seconds_saved) VALUES (?,?,?,?,?,?)",
                         (now, t["question_ref"], t.get("topic") or None, t["what_you_did"], t["faster_way"], int(t["seconds_saved"])))
        for line in (x.strip() for x in [*lessons.splitlines(), *out.get("lessons_found", [])]):
            if line:
                conn.execute("INSERT INTO guide_entry (created_at,kind,lesson) VALUES (?,?,?)", (now, "lesson", line))
        cur = conn.execute("INSERT INTO guide_sheet (created_at, body) VALUES (?,?)", (now, json.dumps(out["sheet"])))
    return cur.lastrowid


def reassess(conn: sqlite3.Connection, client, entry_id: int, note: str, cause: str = "") -> None:
    """Re-run the analysis of one miss with the learner's correction as ground truth (Spec 24)."""
    row = conn.execute("SELECT * FROM guide_entry WHERE id=? AND kind='mistake'", (entry_id,)).fetchone()
    if row is None:
        raise LookupError("entry not found")
    note = note.strip()[:1000]
    if not note:
        raise GuideError("write what actually happened")
    if cause and cause not in entry.CAUSES:
        raise GuideError("unknown cause")
    old = dict(row)
    patterns = sorted(pattern_counts(stored(conn)))
    user = ("ORIGINAL ANALYSIS: " + json.dumps({k: old[k] for k in ("question_ref", "topic", "what_happened", "deep_cause", "pattern", "trigger", "rule")})
            + "\nLEARNER CORRECTION (authoritative): " + note + (f"\nLEARNER SAYS THE CAUSE IS: {cause}" if cause else "")
            + "\nEXISTING PATTERNS: " + json.dumps(patterns) + "\nALLOWED TOPICS: " + ", ".join(entry.TOPICS))
    system = (skill_text() + "\n\nRe-assess ONE miss. The learner's correction is ground truth: drop any assumption it contradicts, keep the same question_ref, "
              "and find the real deep cause per the method. Reuse an existing pattern name when it fits. Return the single miss as JSON.")
    problems: list[str] = []
    for _ in range(2):
        prompt = user if not problems else user + "\n\nFix these problems and return the full JSON again:\n- " + "\n- ".join(problems)
        try:
            out = client.complete_json(system, prompt, REASSESS_TOOL, 4000, effort="medium")
            problems = validate({"entries": [out], "sheet": {}}) if isinstance(out, dict) else ["reply must be one miss"]
        except ValueError as e:
            out, problems = {}, [f"not valid JSON: {e}"]
        if not problems:
            break
    else:
        raise ai.PlanInvalid(problems)
    new_cause = cause or out["cause"]
    with conn:
        conn.execute("UPDATE guide_entry SET topic=?, what_happened=?, deep_cause=?, pattern=?, trigger=?, rule=?, user_note=? WHERE id=?",
                     (out["topic"], out["what_happened"], out["deep_cause"], out["pattern"].strip().lower(), out["trigger"], out["rule"], note, entry_id))
        hit = conn.execute("UPDATE error_entry SET topic=?, cause=?, error_type=? WHERE guide_entry_id=?",
                           (out["topic"], new_cause, entry.CAUSES[new_cause][1], entry_id)).rowcount
        if not hit and row["result_id"]:  # saved before misses were linked: best-effort match
            conn.execute("UPDATE error_entry SET topic=?, cause=?, error_type=?, guide_entry_id=? WHERE id=(SELECT id FROM error_entry WHERE result_id=? AND topic=? AND guide_entry_id IS NULL LIMIT 1)",
                         (out["topic"], new_cause, entry.CAUSES[new_cause][1], entry_id, row["result_id"], row["topic"]))


def latest_sheet(conn: sqlite3.Connection) -> dict | None:
    row = conn.execute("SELECT * FROM guide_sheet ORDER BY id DESC LIMIT 1").fetchone()
    if not row:
        return None
    sheet = json.loads(row["body"])
    counts = pattern_counts(stored(conn))
    for p in sheet.get("by_pattern", []):
        p["count"] = counts.get(p["pattern"].strip().lower(), 0)
    sheet["by_pattern"].sort(key=lambda p: -p["count"])
    return {"created_at": row["created_at"], **sheet}


def tips(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM guide_tip ORDER BY seconds_saved DESC, id DESC")]


def delete_tip(conn: sqlite3.Connection, tip_id: int) -> None:
    with conn:
        conn.execute("DELETE FROM guide_tip WHERE id=?", (tip_id,))


def delete_entry(conn: sqlite3.Connection, entry_id: int) -> None:
    with conn:
        conn.execute("DELETE FROM guide_entry WHERE id=?", (entry_id,))


def to_markdown(conn: sqlite3.Connection) -> str:
    s = latest_sheet(conn)
    if s is None:
        return "# GRE test-day sheet\n\nNothing yet.\n"
    out = [f"# GRE test-day sheet\n\n_Updated {s['created_at']}_\n", "## Top rules\n", *[f"{i}. {r}" for i, r in enumerate(s["top_rules"], 1)],
           "\n## Before every question\n", *[f"- [ ] {r}" for r in s["before_each_question"]], "\n## By pattern\n"]
    out += [f"- **{p['pattern']}** (x{p['count']}): when {p['trigger']}, {p['rule']} _({p['example']})_" for p in s["by_pattern"]]
    if s.get("faster_methods"):
        out += ["\n## Faster methods (timed test)\n", *[f"- {x}" for x in s["faster_methods"]]]
    lessons = [e["lesson"] for e in stored(conn) if e["kind"] == "lesson"]
    if lessons:
        out += ["\n## My lessons\n", *[f"- {x}" for x in lessons]]
    if s["formulas"]:
        out += ["\n## Formulas\n", *[f"- {x}" for x in s["formulas"]]]
    if s["pacing"]:
        out += ["\n## Pacing\n", *[f"- {x}" for x in s["pacing"]]]
    return "\n".join(out) + "\n"
