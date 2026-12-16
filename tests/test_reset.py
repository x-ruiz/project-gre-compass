import sqlite3
from datetime import date

import pytest

from app import cli, db
from .conftest import conn_of
from .test_dashboard import add_result

TODAY = date.today()


def populate(c):
    add_result(c, TODAY, sections=[("quant", 1, 8, 10, 0, 900)], topic="geometry")
    c.execute("INSERT INTO study_session (date) VALUES (?)", (TODAY.isoformat(),))
    c.execute("INSERT INTO error_entry (date,topic,error_type) VALUES (?,?,?)", (TODAY.isoformat(), "geometry", "careless"))
    c.commit()


def count(c, t):
    return c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]


def test_reset_logs_keeps_profile_and_reseeds(seeded):  # TC-001, TC-006
    c = conn_of(seeded)
    populate(c)
    db.reset(c, seeded.app.state.data_dir, "logs")
    assert count(c, "profile") == 1 and count(c, "study_session") == 0 and count(c, "error_entry") == 0
    seed = c.execute("SELECT scaled_quant FROM result WHERE source='seed'").fetchone()
    assert seed[0] == 160 and count(c, "result") == 1 and count(c, "section_result") == 4


def test_reset_all(seeded):  # TC-002
    c = conn_of(seeded)
    populate(c)
    db.reset(c, seeded.app.state.data_dir, "all")
    assert all(count(c, t) == 0 for t in ("profile", "result", "section_result", "plan", "study_session"))
    assert db.current_version(c) == db.MIGRATIONS[-1][0]


def test_backup_holds_pre_reset_rows(seeded):  # TC-003
    c = conn_of(seeded)
    populate(c)
    dest = db.reset(c, seeded.app.state.data_dir, "all")
    b = sqlite3.connect(str(dest))
    assert b.execute("SELECT COUNT(*) FROM profile").fetchone()[0] == 1
    assert b.execute("SELECT COUNT(*) FROM error_entry").fetchone()[0] == 1


def test_wrong_confirmation_changes_nothing(seeded):  # TC-004
    populate(conn_of(seeded))
    r = seeded.post("/admin/reset", data={"scope": "all", "confirm": "reset"})
    assert r.status_code == 422 and count(conn_of(seeded), "profile") == 1
    assert seeded.post("/admin/reset", data={"scope": "everything", "confirm": "RESET"}).status_code == 422
    ok = seeded.post("/admin/reset", data={"scope": "logs", "confirm": "RESET"})
    assert ok.status_code == 303 and "reset=gre-" in ok.headers["location"]


def test_backup_failure_deletes_nothing(seeded, monkeypatch):  # TC-005
    c = conn_of(seeded)
    populate(c)
    monkeypatch.setattr(db, "backup", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        db.reset(c, seeded.app.state.data_dir, "all")
    assert count(c, "profile") == 1 and count(c, "study_session") == 1


def test_cli_reset_names_backup(tmp_path, monkeypatch, capsys):  # TC-007
    monkeypatch.setenv("GRE_DATA_DIR", str(tmp_path))
    assert cli.main(["reset", "--scope", "all", "--yes"]) == 0
    assert "Backup:" in capsys.readouterr().out and list((tmp_path / "backups").glob("gre-*.db"))
