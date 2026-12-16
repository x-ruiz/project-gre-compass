"""Profile markdown extraction and baseline seeding (Spec 01 §4.4)."""
import re
import sqlite3
from datetime import date, datetime

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"], 1)}
MAX_BYTES = 200_000


class ProfileError(Exception):
    def __init__(self, errors: dict[str, str]):
        super().__init__(", ".join(errors))
        self.errors = errors


def parse_profile(text: str) -> dict:
    errors: dict[str, str] = {}
    out: dict = {}

    m = re.search(r"Test date:\**\s*(?:[A-Za-z]+,\s*)?([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})", text)
    if m and m.group(1).lower() in MONTHS:
        out["test_date"] = date(int(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2))).isoformat()
    else:
        errors["test_date"] = "needs a line like 'Test date: Saturday, February 6, 2027'"

    m = re.search(r"Aim:\**\s*Quant\s*(\d{3})\s*[–-]\s*(\d{3})\s*,?\s*Verbal\s*(\d{3})\s*[–-]\s*(\d{3})", text)
    if m:
        out["targets"] = tuple(int(g) for g in m.groups())  # q_lo, q_hi, v_lo, v_hi
    else:
        errors["targets"] = "needs a line like 'Aim: Quant 163–165, Verbal 157–160'"

    lines = text.splitlines()
    base_i = next((i for i, l in enumerate(lines) if re.match(r"#+\s.*Baseline", l, re.I)), None)
    if base_i is None:
        errors["baseline"] = "needs a heading containing 'Baseline' with a month and year"
    else:
        hm = re.search(r"(" + "|".join(MONTHS) + r")\s+(\d{4})", lines[base_i], re.I)
        if hm:
            out["baseline_date"] = date(int(hm.group(2)), MONTHS[hm.group(1).lower()], 1).isoformat()
        else:
            errors["baseline_month"] = "baseline heading needs a month and year, e.g. '(September 2026'"
        end = next((j for j in range(base_i + 1, len(lines)) if re.match(r"#+\s", lines[j])), len(lines))
        block = "\n".join(lines[base_i + 1:end])
        sm = re.search(r"Verbal\s+(\d{3}),\s*Quant\s+(\d{3}),\s*Analytical Writing\s+(\d(?:\.\d)?)", block)
        if sm:
            out["scaled"] = (int(sm.group(1)), int(sm.group(2)), float(sm.group(3)))
        else:
            errors["baseline_scores"] = "needs 'Verbal n, Quant n, Analytical Writing x.x' under the baseline heading"
        secs = []
        for line in block.splitlines():
            ms = list(re.finditer(r"(Verbal|Quant)\w*\s+section\s+(\d):\s*(\d+)/(\d+)\s+correct", line, re.I))
            for k, mm in enumerate(ms):
                seg_end = ms[k + 1].start() if k + 1 < len(ms) else len(line)
                um = re.search(r"(\d+)\s+questions?\s+left\s+unanswered", line[mm.end():seg_end])
                secs.append({"section": mm.group(1).lower(), "n": int(mm.group(2)),
                             "correct": int(mm.group(3)), "total": int(mm.group(4)),
                             "unanswered": int(um.group(1)) if um else 0})
        out["sections"] = secs
    if errors:
        raise ProfileError(errors)
    return out


def decode_upload(data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise ProfileError({"file": f"larger than {MAX_BYTES // 1000} KB"})
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise ProfileError({"file": "not UTF-8 text"}) from None


def import_profile(conn: sqlite3.Connection, text: str) -> dict:
    parsed = parse_profile(text)  # validate everything before touching the database
    qlo, qhi, vlo, vhi = parsed["targets"]
    v, q, w = parsed["scaled"]
    with conn:
        conn.execute("DELETE FROM profile")
        conn.execute("DELETE FROM result WHERE source='seed'")
        conn.execute("INSERT INTO profile VALUES (1,?,?,?,?,?,?,?)",
                     (text, parsed["test_date"], qlo, qhi, vlo, vhi, datetime.now().isoformat(timespec="seconds")))
        cur = conn.execute(
            "INSERT INTO result (date,type,source,label,date_precision,scaled_quant,scaled_verbal,scaled_writing)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (parsed["baseline_date"], "diagnostic", "seed", "Baseline diagnostic", "month", q, v, w))
        for s in parsed["sections"]:
            conn.execute("INSERT INTO section_result (result_id,section,n,correct,total,unanswered) VALUES (?,?,?,?,?,?)",
                         (cur.lastrowid, s["section"], s["n"], s["correct"], s["total"], s["unanswered"]))
    return parsed


def get_profile(conn: sqlite3.Connection):
    return conn.execute("SELECT * FROM profile WHERE id=1").fetchone()
