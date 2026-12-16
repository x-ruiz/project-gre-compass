import socket

from app import cli, db
from app.main import create_app
from fastapi.testclient import TestClient
from .conftest import conn_of


def test_fresh_start_creates_data_file(tmp_path):  # TC-001
    create_app(tmp_path)
    assert (tmp_path / "gre.db").exists()


def test_cli_binds_loopback_only():  # TC-002
    src = open(cli.__file__).read()
    assert 'host = "127.0.0.1"' in src and "0.0.0.0" not in src


def test_cli_port_in_use(monkeypatch, capsys):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        assert cli.main(["--port", str(port)]) == 1
    assert "--port" in capsys.readouterr().err


def test_migrations_idempotent(tmp_path):  # TC-003
    c = db.open_db(tmp_path)
    assert db.migrate(c) == 0
    c.execute("INSERT INTO study_session (date) VALUES ('2026-01-01')"); c.commit()
    assert db.migrate(c) == 0 and c.execute("SELECT COUNT(*) FROM study_session").fetchone()[0] == 1


def test_newer_schema_refused(tmp_path):
    c = db.open_db(tmp_path)
    c.execute("INSERT INTO schema_version VALUES (999, 'x')"); c.commit()
    import pytest
    with pytest.raises(db.SchemaTooNew):
        db.migrate(c)


def test_import_seeds_baseline(seeded):  # TC-004
    c = conn_of(seeded)
    p = c.execute("SELECT * FROM profile").fetchone()
    assert (p["test_date"], p["target_quant_lo"], p["target_quant_hi"], p["target_verbal_lo"], p["target_verbal_hi"]) == ("2027-02-06", 163, 165, 157, 160)
    r = c.execute("SELECT * FROM result WHERE source='seed'").fetchone()
    assert (r["date"], r["scaled_verbal"], r["scaled_quant"], r["scaled_writing"], r["date_precision"]) == ("2026-09-01", 156, 160, 4.0, "month")
    secs = [tuple(x) for x in c.execute("SELECT section,n,correct,total,unanswered FROM section_result ORDER BY id")]
    assert secs == [("verbal", 1, 7, 12, 0), ("verbal", 2, 10, 15, 0), ("quant", 1, 9, 12, 0), ("quant", 2, 11, 15, 2)]


def test_raw_markdown_preserved(seeded, sample):  # TC-005
    assert conn_of(seeded).execute("SELECT raw_markdown FROM profile").fetchone()[0] == sample.decode()


def test_missing_aim_rejected_no_mutation(client, sample):  # TC-006
    bad = sample.replace(b"Aim:", b"Goal:")
    r = client.post("/profile", files={"file": ("p.md", bad)})
    assert r.status_code == 422 and "targets" in r.text
    assert conn_of(client).execute("SELECT COUNT(*) FROM profile").fetchone()[0] == 0
    assert conn_of(client).execute("SELECT COUNT(*) FROM result").fetchone()[0] == 0


def test_reimport_idempotent(seeded, sample):  # TC-007
    seeded.post("/profile", files={"file": ("p.md", sample)})
    c = conn_of(seeded)
    assert c.execute("SELECT COUNT(*) FROM profile").fetchone()[0] == 1
    assert c.execute("SELECT COUNT(*) FROM result WHERE source='seed'").fetchone()[0] == 1
    assert c.execute("SELECT COUNT(*) FROM section_result").fetchone()[0] == 4


def test_reimport_keeps_entry_rows(seeded, sample):  # TC-008
    c = conn_of(seeded)
    c.execute("INSERT INTO result (date,type,source) VALUES ('2026-10-01','timed_set','entry')"); c.commit()
    seeded.post("/profile", files={"file": ("p.md", sample)})
    assert c.execute("SELECT COUNT(*) FROM result WHERE source='entry'").fetchone()[0] == 1


def test_binary_upload_rejected(client):  # TC-009
    r = client.post("/profile", files={"file": ("p.bin", b"\xff\xfe\x00\x80")})
    assert r.status_code == 422
    assert conn_of(client).execute("SELECT COUNT(*) FROM profile").fetchone()[0] == 0


def test_empty_state_redirect_and_dark_layout(client):  # TC-010
    r = client.get("/")
    assert r.status_code == 303 and r.headers["location"] == "/profile"
    page = client.get("/profile")
    assert "/static/style.css" in page.text
    assert "--bg:#09090b" in client.get("/static/style.css").text


def test_health(seeded, client):  # TC-011
    j = seeded.get("/health").json()
    assert j["schema_version"] == db.MIGRATIONS[-1][0] and j["profile"] is True


def test_example_profile_imports(client):  # shipped example must stay parseable
    from pathlib import Path
    text = (Path(__file__).parent.parent / "examples" / "profile.example.md").read_bytes()
    assert client.post("/profile", files={"file": ("p.md", text)}).status_code == 303
