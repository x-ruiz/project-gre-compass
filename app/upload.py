"""Unified upload: one analysis for sets, topics, misses with causes, and the study guide (Spec 20)."""
import json
import sqlite3
from datetime import date, datetime
from pathlib import Path

from . import ai, entry, guide, smart

CAUSE_ENUM = list(entry.CAUSES)
MISS = guide.MISS


def _tool() -> dict:
    sets = json.loads(json.dumps(smart.IMPORT_TOOL["input_schema"]["properties"]["sets"]))
    props = sets["items"]["properties"]
    props.pop("errors", None)
    miss = {**MISS, "properties": {**MISS["properties"], "question_number": {"type": "integer", "description": "1-based number of the question within its set, 0 if unknown"}},
            "required": [*MISS["required"], "question_number"]}
    props["misses"] = {"type": "array", "description": "one per wrong or guessed question, analyzed per the skill", "items": miss}
    sets["items"]["required"] = [r for r in sets["items"]["required"] if r != "errors"] + ["misses"]
    gp = guide.GUIDE_TOOL["input_schema"]["properties"]
    return {"name": "submit_upload", "description": "Submit sets, misses, tips, lessons and the rebuilt sheet.",
            "input_schema": {"type": "object", "properties": {
                "sets": sets, "insights": smart.IMPORT_TOOL["input_schema"]["properties"]["insights"],
                "full_test": {"type": "object", "description": "only when the sets are sections of one official full test; 0 for scores not shown", "properties": {
                    "name": {"type": "string"}, "date": {"type": "string"}, "scaled_quant": {"type": "integer"}, "scaled_verbal": {"type": "integer"},
                    "scaled_writing": {"type": "number"}}},
                "tips": gp["tips"], "lessons_found": gp["lessons_found"], "sheet": gp["sheet"]},
                "required": ["sets", "insights", "tips", "lessons_found", "sheet"]}}


UPLOAD_TOOL = _tool()


def system_prompt() -> str:
    return (smart.SYSTEM + "\n\n---\nSTUDY GUIDE METHOD (also apply it now):\n" + guide.skill_text()
            + "\n\nFor every wrong or guessed question return one `misses` row in its set: an allowed topic, a `cause` from the list, and the deep reason per the method "
              "(never a symptom). Set `question_number` to the question's 1-based number within its set (0 if you cannot tell). No visible way to tell which were wrong: leave `misses` empty. Return `tips` only from visible work, `lessons_found` verbatim from the documents, "
              "and the full rebuilt `sheet`. Reuse existing pattern names exactly. Causes: concept_gap (didn't know how), method_choice (slow or wrong method), misread, "
              "slip (calculation), time_pressure, trap (fell for a trap answer), unclear.")


def validate(out: dict) -> list[str]:
    v = []
    flat = [m for s in out.get("sets", []) for m in s.get("misses", [])]
    v += guide.validate({"entries": flat, "tips": out.get("tips", []), "sheet": out.get("sheet") or {}})
    return v


def fix_topics(out: dict) -> None:
    """Clear a topic breakdown that cannot fit its set instead of blocking the upload (Spec 30)."""
    for s in out.get("sets", []):
        ts = s.get("topics") or []
        total = int(s.get("total") or 0)
        if ts and (sum(int(t.get("total") or 0) for t in ts) > total or any(int(t.get("correct") or 0) > int(t.get("total") or 0) for t in ts)):
            s["topics"] = []
            out.setdefault("insights", []).append(f"Topic counts for {s.get('source') or 'a set'} did not add up and were left blank; fill them in if you want topic stats.")


def _score(v, lo: int, hi: int, step: float = 1):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return 0
    return x if lo <= x <= hi and (x / step) % 1 == 0 else 0


def fix_full_test(out: dict, text: str) -> None:
    """Keep only valid scaled scores; fill blanks from a score report pasted in the notes (Spec 38)."""
    ft = dict(out.get("full_test") or {})
    try:
        pasted = entry.parse_report(text or "")
    except entry.EntryError:
        pasted = {}
    for key, lo, hi, step in (("scaled_quant", 130, 170, 1), ("scaled_verbal", 130, 170, 1), ("scaled_writing", 0, 6, 0.5)):
        v = _score(ft.get(key), lo, hi, step) or _score(pasted.get(key), lo, hi, step)
        ft[key] = int(v) if step == 1 else v
    out["full_test"] = ft


def create_draft(conn: sqlite3.Connection, data_dir: Path, client, text: str, lessons: str, files: list[bytes],
                 question_files: list[bytes] = ()) -> tuple[int, dict]:
    images, saved = smart.read_files([*files, *question_files])  # one cap and one set of limits for both groups
    n = len(files)
    if any(ext != "pdf" for _, ext in saved[n:]):
        raise smart.SmartError("question files must be PDFs")
    if not images and not text.strip() and not lessons.strip():
        raise smart.SmartError("add a PDF or screenshot, or paste some notes")
    where = (f"\n\nFILES: the first {n} attached file(s) are the learner's graded work; the last {len(images) - n} are the QUESTION PDFs for the same sets. "
             "Use the questions to judge why each miss happened and to number it. Never copy question text into any output.") if len(images) > n else ""
    user = ("LEARNER NOTES (may be empty):\n" + (text.strip() or "(none)") + smart.context_text(conn) + "\n\n"
            + guide.user_text(conn, lessons) + where)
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
    fix_topics(out)
    fix_full_test(out, text)
    out["lessons_typed"] = [x.strip() for x in lessons.splitlines() if x.strip()][:50]
    return smart.store_draft(conn, data_dir, out, text, saved[:n], saved[n:]), out


def misses_from_form(form: dict, i: int) -> list[dict]:
    rows = []
    for j in range(int(form.get(f"s{i}_nm", 0) or 0)):
        g = lambda k: (form.get(f"s{i}_m{j}_{k}") or "").strip()
        if not form.get(f"s{i}_m{j}_keep"):
            continue
        topic, cause = g("topic").lower(), g("cause")
        if topic not in entry.TOPICS or cause not in entry.CAUSES:
            raise entry.EntryError({"miss": f"{g('ref') or 'a miss'}: pick a topic and a cause"})
        try:
            qn = int(g("qn") or 0)
        except ValueError:
            qn = 0
        rows.append({"question_number": qn, "question_ref": g("ref"), "topic": topic, "cause": cause, "what_happened": g("what"), "deep_cause": g("deep"),
                     "pattern": g("pattern").lower(), "trigger": g("trigger"), "rule": g("rule")})
    return rows


def save_guide(conn: sqlite3.Connection, rid: int, misses: list[dict]) -> None:
    now = datetime.now().isoformat(timespec="seconds")
    with conn:
        for m in misses:
            gid = conn.execute("INSERT INTO guide_entry (created_at,kind,question_ref,topic,what_happened,deep_cause,pattern,trigger,rule,result_id) VALUES (?,?,?,?,?,?,?,?,?,?)",
                               (now, "mistake", m["question_ref"], m["topic"], m["what_happened"], m["deep_cause"], m["pattern"], m["trigger"], m["rule"], rid)).lastrowid
            conn.execute("UPDATE error_entry SET guide_entry_id=? WHERE id=(SELECT id FROM error_entry WHERE result_id=? AND topic=? AND cause=? AND guide_entry_id IS NULL LIMIT 1)",
                         (gid, rid, m["topic"], m["cause"]))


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
