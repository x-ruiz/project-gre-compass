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
