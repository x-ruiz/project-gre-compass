import sqlite3
from pathlib import Path

MIGRATIONS: list[tuple[int, str]] = [
    (1, """
CREATE TABLE profile (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  raw_markdown TEXT NOT NULL,
  test_date TEXT NOT NULL,
  target_quant_lo INTEGER NOT NULL, target_quant_hi INTEGER NOT NULL,
  target_verbal_lo INTEGER NOT NULL, target_verbal_hi INTEGER NOT NULL,
  imported_at TEXT NOT NULL
);
CREATE TABLE result (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  date TEXT NOT NULL,
  type TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT 'entry',
  label TEXT,
  date_precision TEXT NOT NULL DEFAULT 'day',
  scaled_quant INTEGER, scaled_verbal INTEGER, scaled_writing REAL
);
CREATE TABLE section_result (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  result_id INTEGER NOT NULL REFERENCES result(id) ON DELETE CASCADE,
  section TEXT NOT NULL,
  n INTEGER NOT NULL DEFAULT 1,
  correct INTEGER, total INTEGER, unanswered INTEGER NOT NULL DEFAULT 0,
  seconds INTEGER
);
CREATE TABLE error_entry (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  result_id INTEGER REFERENCES result(id) ON DELETE SET NULL,
  date TEXT NOT NULL,
  topic TEXT NOT NULL,
  error_type TEXT NOT NULL,
  note TEXT
);
CREATE TABLE study_session (
  date TEXT PRIMARY KEY,
  completed INTEGER NOT NULL DEFAULT 1,
  minutes INTEGER NOT NULL DEFAULT 60,
  focus_topic TEXT,
  planned_minutes INTEGER
);
"""),
    (2, "ALTER TABLE result ADD COLUMN focus_topic TEXT;"),
    (3, "CREATE TABLE trophy_unlock (trophy_id TEXT PRIMARY KEY, unlocked_at TEXT NOT NULL, seen INTEGER NOT NULL DEFAULT 0);"),
    (4, "CREATE TABLE plan (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, body TEXT NOT NULL);"),
    (5, "CREATE TABLE coach_report (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, body TEXT NOT NULL, accepted INTEGER NOT NULL DEFAULT 0, superseded INTEGER NOT NULL DEFAULT 0);"),
    (6, "ALTER TABLE study_session ADD COLUMN outcome TEXT NOT NULL DEFAULT 'plan'; ALTER TABLE study_session ADD COLUMN actual_note TEXT;"),
    (7, """
CREATE TABLE topic_result (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  result_id INTEGER NOT NULL REFERENCES result(id) ON DELETE CASCADE,
  topic TEXT NOT NULL, correct INTEGER NOT NULL, total INTEGER NOT NULL
);
CREATE TABLE artifact (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  result_id INTEGER REFERENCES result(id) ON DELETE SET NULL,
  created_at TEXT NOT NULL, kind TEXT NOT NULL, path TEXT, raw_text TEXT, extracted TEXT, insights TEXT
);
INSERT INTO topic_result (result_id, topic, correct, total)
  SELECT r.id, r.focus_topic, COALESCE(SUM(s.correct),0), COALESCE(SUM(s.total),0)
  FROM result r JOIN section_result s ON s.result_id=r.id
  WHERE r.focus_topic IS NOT NULL AND r.source='entry' GROUP BY r.id;
"""),
    (8, "CREATE TABLE ai_usage (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, purpose TEXT NOT NULL, model TEXT NOT NULL, input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL);"),
    (9, """
CREATE TABLE guide_entry (
  id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('mistake','lesson')),
  question_ref TEXT, topic TEXT, what_happened TEXT, deep_cause TEXT, pattern TEXT, trigger TEXT, rule TEXT, lesson TEXT
);
CREATE TABLE guide_sheet (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, body TEXT NOT NULL);
"""),
    (10, "CREATE TABLE guide_tip (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, question_ref TEXT, topic TEXT, what_you_did TEXT NOT NULL, faster_way TEXT NOT NULL, seconds_saved INTEGER NOT NULL DEFAULT 0);"),
    (11, """
ALTER TABLE error_entry ADD COLUMN cause TEXT;
ALTER TABLE guide_entry ADD COLUMN result_id INTEGER;
ALTER TABLE guide_tip ADD COLUMN result_id INTEGER;
"""),
    (12, """
ALTER TABLE guide_entry ADD COLUMN user_note TEXT;
ALTER TABLE error_entry ADD COLUMN guide_entry_id INTEGER;
"""),
    (13, "ALTER TABLE artifact ADD COLUMN question_path TEXT;"),
    (14, "ALTER TABLE error_entry ADD COLUMN q_number INTEGER; ALTER TABLE error_entry ADD COLUMN q_total INTEGER;"),
]


class SchemaTooNew(RuntimeError):
    pass


def connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def current_version(conn: sqlite3.Connection) -> int:
    has = conn.execute("SELECT name FROM sqlite_master WHERE name='schema_version'").fetchone()
    if not has:
        return 0
    row = conn.execute("SELECT MAX(version) AS v FROM schema_version").fetchone()
    return row["v"] or 0


def migrate(conn: sqlite3.Connection) -> int:
    """Apply pending migrations; return how many were applied."""
    conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)")
    conn.commit()
    cur = current_version(conn)
    latest = MIGRATIONS[-1][0]
    if cur > latest:
        raise SchemaTooNew(f"database schema v{cur} is newer than this app (v{latest}); upgrade the app")
    applied = 0
    for version, sql in MIGRATIONS:
        if version <= cur:
            continue
        conn.executescript("BEGIN;" + sql + f"INSERT INTO schema_version VALUES ({version}, datetime('now'));COMMIT;")
        applied += 1
    return applied


def open_db(data_dir: Path) -> sqlite3.Connection:
    data_dir.mkdir(parents=True, exist_ok=True)
    conn = connect(data_dir / "gre.db")
    migrate(conn)
    return conn


LOG_TABLES = ["guide_tip", "guide_sheet", "guide_entry", "topic_result", "error_entry", "section_result", "artifact", "result", "study_session", "trophy_unlock", "coach_report"]


def backup(conn: sqlite3.Connection, data_dir: Path) -> Path:
    """Consistent online backup of the database (and uploaded files) before any destructive step."""
    import shutil
    from datetime import datetime
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    bdir = Path(data_dir) / "backups"
    bdir.mkdir(parents=True, exist_ok=True)
    dest = bdir / f"gre-{stamp}.db"
    out = sqlite3.connect(str(dest))
    try:
        conn.backup(out)
    finally:
        out.close()
    up = Path(data_dir) / "uploads"
    if up.exists():
        shutil.copytree(up, bdir / f"uploads-{stamp}", dirs_exist_ok=True)
    return dest


def reset(conn: sqlite3.Connection, data_dir: Path, scope: str) -> Path:
    """Back up, then clear. scope 'logs' keeps profile and plans (re-seeding the baseline); 'all' keeps only the schema."""
    if scope not in ("logs", "all"):
        raise ValueError("scope must be 'logs' or 'all'")
    dest = backup(conn, data_dir)  # if this raises, nothing is deleted
    from . import profile as prof
    row = conn.execute("SELECT raw_markdown FROM profile WHERE id=1").fetchone()
    raw = row["raw_markdown"] if row else None
    with conn:
        for t in LOG_TABLES:
            conn.execute(f"DELETE FROM {t}")
        if scope == "all":
            conn.execute("DELETE FROM profile")
            conn.execute("DELETE FROM plan")
    if scope == "logs" and raw:
        prof.import_profile(conn, raw)
    return dest
