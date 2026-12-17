import time
from datetime import date
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.main import create_app
from tests.helpers import FakeAI

SET = auth.Settings(client_id="cid", client_secret="sec", base_url="http://testserver")


def claims(sub="g1", email="a@example.com", **kw):
    return {"iss": "https://accounts.google.com", "aud": "cid", "exp": int(time.time()) + 600, "sub": sub, "email": email,
            "email_verified": True, "name": email.split("@")[0], **kw}


def make(tmp_path, settings=SET):
    app = create_app(tmp_path, settings)
    app.state.run_inline = True
    return app


def sign_in(app, c, cl=None, who="g1"):
    """Drive /auth/google then /auth/callback with a fake Google that returns `cl`."""
    r = c.get("/auth/google")
    q = parse_qs(urlparse(r.headers["location"]).query)
    cl = cl or claims(sub=who, email=f"{who}@example.com", nonce=q["nonce"][0])
    cl.setdefault("nonce", q["nonce"][0])
    app.state.google_exchange = lambda s, code: cl
    return c.get("/auth/callback", params={"code": "c", "state": q["state"][0]})


@pytest.fixture
def app(tmp_path):
    return make(tmp_path)


def new(app):
    return TestClient(app, follow_redirects=False)


def test_gate_and_public_paths(app):  # TC-001
    c = new(app)
    r = c.get("/")
    assert r.status_code == 303 and r.headers["location"] == "/login"
    assert c.get("/health").status_code == 200 and c.get("/login").status_code == 200 and c.get("/static/style.css").status_code == 200


def test_google_redirect_params(app):  # TC-002
    r = new(app).get("/auth/google")
    u = urlparse(r.headers["location"])
    q = parse_qs(u.query)
    assert u.netloc == "accounts.google.com" and q["client_id"] == ["cid"] and q["redirect_uri"] == ["http://testserver/auth/callback"]
    assert q["scope"] == ["openid email profile"] and q["state"] and q["nonce"] and "gre_oauth" in r.headers["set-cookie"]


def test_valid_sign_in(app):  # TC-003
    c = new(app)
    r = sign_in(app, c)
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert c.get("/", follow_redirects=False).headers["location"] == "/profile"  # signed in, no profile yet
    assert app.state.tenants.reg.execute("SELECT COUNT(*) FROM account").fetchone()[0] == 1
    assert "a" in c.get("/profile").text and "g1@example.com" in c.get("/profile").text


def test_wrong_state(app):  # TC-004
    c = new(app)
    c.get("/auth/google")
    r = c.get("/auth/callback", params={"code": "c", "state": "nope"})
    assert r.status_code == 400 and c.get("/").status_code == 303


@pytest.mark.parametrize("patch", [{"aud": "other"}, {"exp": 1}, {"nonce": "bad"}, {"email_verified": False}, {"iss": "https://evil.example"}])
def test_bad_claims(app, patch):  # TC-005
    c = new(app)
    r = sign_in(app, c, claims(**patch))
    assert r.status_code == 403 and app.state.tenants.reg.execute("SELECT COUNT(*) FROM account").fetchone()[0] == 0


def test_allowlist(tmp_path):  # TC-006
    app = make(tmp_path, auth.Settings("cid", "sec", "http://testserver", ["ok@example.com"]))
    c = new(app)
    assert sign_in(app, c, who="g1").status_code == 403
    assert app.state.tenants.reg.execute("SELECT COUNT(*) FROM account").fetchone()[0] == 0
    c2 = new(app)
    assert sign_in(app, c2, claims(sub="g2", email="ok@example.com")).status_code == 303


def test_accounts_are_isolated(app, sample):  # TC-007, TC-013
    a, b = new(app), new(app)
    sign_in(app, a, who="g1")
    sign_in(app, b, who="g2")
    assert a.post("/profile", files={"file": ("p.md", sample)}).status_code == 303
    assert a.get("/", follow_redirects=False).status_code == 200
    assert b.get("/", follow_redirects=False).headers["location"] == "/profile"
    assert "Test date" in a.get("/profile").text and "Current profile" not in b.get("/profile").text
    up = app.state.tenants.for_account("g1").dir / "uploads"
    up.mkdir(exist_ok=True)
    (up / ("a" * 32 + ".png")).write_bytes(b"x")
    assert a.get(f"/uploads/{'a' * 32}.png").status_code == 200 and b.get(f"/uploads/{'a' * 32}.png").status_code == 404


def test_logout_and_tamper(app):  # TC-008, TC-009
    c = new(app)
    sign_in(app, c)
    assert c.post("/auth/logout").status_code == 303
    c.cookies.clear()
    assert c.get("/").headers["location"] == "/login"
    c2 = new(app)
    sign_in(app, c2)
    good = c2.cookies.get("gre_session")
    assert new(app).get("/", headers={"cookie": "gre_session=" + good[:-3] + "abc"}).headers["location"] == "/login"
    assert new(app).get("/", headers={"cookie": "gre_session=" + good}).headers["location"] == "/profile"


def test_legacy_data_adopted_by_first_only(tmp_path, sample):  # TC-010
    legacy = create_app(tmp_path, auth.Settings())
    lc = TestClient(legacy)
    assert lc.post("/profile", files={"file": ("p.md", sample)}, follow_redirects=False).status_code == 303
    app = make(tmp_path)
    a, b = new(app), new(app)
    sign_in(app, a, who="g1")
    sign_in(app, b, who="g2")
    assert a.get("/", follow_redirects=False).status_code == 200
    assert b.get("/", follow_redirects=False).headers["location"] == "/profile"
    assert (tmp_path / "gre.db").is_file()


def test_local_mode_unchanged(tmp_path):  # TC-011
    c = TestClient(create_app(tmp_path, auth.Settings()), follow_redirects=False)
    assert c.get("/").headers["location"] == "/profile" and c.get("/profile").status_code == 200
    assert (tmp_path / "gre.db").is_file()


def test_coach_reports_stay_with_account(app, sample):  # TC-012
    a, b = new(app), new(app)
    sign_in(app, a, who="g1")
    sign_in(app, b, who="g2")
    a.post("/profile", files={"file": ("p.md", sample)})
    app.state.ai_client = lambda: FakeAI({"improved": ["Quant 160 -> 162"], "regressed": [], "verdict": "on_track_160_162", "ask": "go",
                                          "changes": [{"change": "more algebra", "number": "algebra 55%"}]})
    assert a.post("/coach/weekly").status_code == 303
    assert "On track for 160" in a.get("/coach").text and "On track for 160" not in b.get("/coach").text


def test_wrong_host_redirects_to_registered_host(app):  # Spec 26 TC-001
    r = new(app).get("/profile", headers={"host": "localhost:8000"})
    assert r.status_code == 307 and r.headers["location"] == "http://testserver/profile"
    assert new(app).get("/health", headers={"host": "localhost:8000"}).status_code == 200


def test_specific_callback_messages(app):  # Spec 26 TC-002
    c = new(app)
    assert "cookie was missing" in c.get("/auth/callback", params={"code": "c", "state": "x"}).text
    c.get("/auth/google")
    assert "did not match" in c.get("/auth/callback", params={"code": "c", "state": "x"}).text
    assert "access_denied" in c.get("/auth/callback", params={"error": "access_denied"}).text
