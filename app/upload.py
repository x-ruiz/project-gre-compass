"""Unified upload: one analysis for sets, topics, misses with causes, and the study guide (Spec 20)."""
import json
import sqlite3
from datetime import date, datetime
from pathlib import Path

from . import ai, entry, guide, smart

CAUSE_ENUM = list(entry.CAUSES)
S = {"type": "string"}
MISS = {"type": "object", "properties": {
    "question_ref": S, "topic": {"type": "string", "enum": list(entry.TOPICS)}, "cause": {"type": "string", "enum": CAUSE_ENUM},
    "what_happened": S, "deep_cause": S, "pattern": S, "trigger": S, "rule": S},
    "required": ["question_ref", "topic", "cause", "what_happened", "deep_cause", "pattern", "trigger", "rule"]}


def _tool() -> dict:
    sets = json.loads(json.dumps(smart.IMPORT_TOOL["input_schema"]["properties"]["sets"]))
    props = sets["items"]["properties"]
    props.pop("errors", None)
    props["misses"] = {"type": "array", "description": "one per wrong or guessed question, analyzed per the skill", "items": MISS}
    sets["items"]["required"] = [r for r in sets["items"]["required"] if r != "errors"] + ["misses"]
    gp = guide.GUIDE_TOOL["input_schema"]["properties"]
    return {"name": "submit_upload", "description": "Submit sets, misses, tips, lessons and the rebuilt sheet.",
            "input_schema": {"type": "object", "properties": {
                "sets": sets, "insights": smart.IMPORT_TOOL["input_schema"]["properties"]["insights"],
                "tips": gp["tips"], "lessons_found": gp["lessons_found"], "sheet": gp["sheet"]},
                "required": ["sets", "insights", "tips", "lessons_found", "sheet"]}}


UPLOAD_TOOL = _tool()


def system_prompt() -> str:
    return (smart.SYSTEM + "\n\n---\nSTUDY GUIDE METHOD (also apply it now):\n" + guide.skill_text()
            + "\n\nFor every wrong or guessed question return one `misses` row in its set: an allowed topic, a `cause` from the list, and the deep reason per the method "
              "(never a symptom). No visible way to tell which were wrong: leave `misses` empty. Return `tips` only from visible work, `lessons_found` verbatim from the documents, "
              "and the full rebuilt `sheet`. Reuse existing pattern names exactly. Causes: concept_gap (didn't know how), method_choice (slow or wrong method), misread, "
              "slip (calculation), time_pressure, trap (fell for a trap answer), unclear.")


def validate(out: dict) -> list[str]:
    v = []
    flat = [m for s in out.get("sets", []) for m in s.get("misses", [])]
    v += guide.validate({"entries": flat, "tips": out.get("tips", []), "sheet": out.get("sheet") or {}})
    return v


def create_draft(conn: sqlite3.Connection, data_dir: Path, client, text: str, lessons: str, files: list[bytes]) -> tuple[int, dict]:
    images, saved = smart.read_files(files)
    if not images and not text.strip() and not lessons.strip():
        raise smart.SmartError("add a PDF or screenshot, or paste some notes")
    user = ("LEARNER NOTES (may be empty):\n" + (text.strip() or "(none)") + smart.context_text(conn) + "\n\n"
            + guide.user_text(conn, lessons))
    problems: list[str] = []
    for _ in range(2):
        prompt = user if not problems else user + "\n\nFix these problems and return the full JSON again:\n- " + "\n- ".join(problems)
        try:
            out = client.complete_json(system_prompt(), prompt, UPLOAD_TOOL, 20000, effort="medium", images=images)
            if not isinstance(out, dict) or not out.get("sets"):
                raise smart.SmartError("Nothing recognizable was found. Use the quick set form, or try a clearer screenshot.")
            problems = validate(out)
        except ValueError as e:
            out, problems = {}, [f"not valid JSON: {e}"]
        if not problems:
            break
    else:
        raise ai.PlanInvalid(problems)
    out["lessons_typed"] = [x.strip() for x in lessons.splitlines() if x.strip()][:50]
    return smart.store_draft(conn, data_dir, out, text, saved), out


def misses_from_form(form: dict, i: int) -> list[dict]:
    rows = []
    for j in range(int(form.get(f"s{i}_nm", 0) or 0)):
        g = lambda k: (form.get(f"s{i}_m{j}_{k}") or "").strip()
        if not form.get(f"s{i}_m{j}_keep"):
            continue
        topic, cause = g("topic").lower(), g("cause")
        if topic not in entry.TOPICS or cause not in entry.CAUSES:
            raise entry.EntryError({"miss": f"{g('ref') or 'a miss'}: pick a topic and a cause"})
        rows.append({"question_ref": g("ref"), "topic": topic, "cause": cause, "what_happened": g("what"), "deep_cause": g("deep"),
                     "pattern": g("pattern").lower(), "trigger": g("trigger"), "rule": g("rule")})
    return rows


def save_guide(conn: sqlite3.Connection, rid: int, misses: list[dict]) -> None:
    now = datetime.now().isoformat(timespec="seconds")
    with conn:
        for m in misses:
            conn.execute("INSERT INTO guide_entry (created_at,kind,question_ref,topic,what_happened,deep_cause,pattern,trigger,rule,result_id) VALUES (?,?,?,?,?,?,?,?,?,?)",
                         (now, "mistake", m["question_ref"], m["topic"], m["what_happened"], m["deep_cause"], m["pattern"], m["trigger"], m["rule"], rid))


def save_extras(conn: sqlite3.Connection, rid: int, out: dict) -> None:
    """Tips, lessons and the sheet from the analysis, attached to the first kept set."""
    now = datetime.now().isoformat(timespec="seconds")
    with conn:
        for t in out.get("tips", []):
            conn.execute("INSERT INTO guide_tip (created_at,question_ref,topic,what_you_did,faster_way,seconds_saved,result_id) VALUES (?,?,?,?,?,?,?)",
                         (now, t["question_ref"], t.get("topic") or None, t["what_you_did"], t["faster_way"], int(t["seconds_saved"]), rid))
        for line in [*out.get("lessons_typed", []), *out.get("lessons_found", [])]:
            conn.execute("INSERT INTO guide_entry (created_at,kind,lesson,result_id) VALUES (?,?,?,?)", (now, "lesson", line, rid))
        if out.get("sheet"):
            conn.execute("INSERT INTO guide_sheet (created_at, body) VALUES (?,?)", (now, json.dumps(out["sheet"])))
