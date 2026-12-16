"""Google sign-in (authorization code flow) with signed session cookies (Spec 25)."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
SESSION_COOKIE, OAUTH_COOKIE = "gre_session", "gre_oauth"
SESSION_SECONDS, OAUTH_SECONDS = 30 * 24 * 3600, 600


@dataclass
class Settings:
    client_id: str = ""
    client_secret: str = ""
    base_url: str = "http://127.0.0.1:8000"
    allowed: list[str] = field(default_factory=list)

    @property
    def on(self) -> bool:
        return bool(self.client_id)

    @property
    def redirect_uri(self) -> str:
        return self.base_url.rstrip("/") + "/auth/callback"


def from_env() -> Settings:
    return Settings(os.environ.get("GOOGLE_CLIENT_ID", ""), os.environ.get("GOOGLE_CLIENT_SECRET", ""),
                    os.environ.get("GRE_BASE_URL", "http://127.0.0.1:8000"),
                    [e.strip().lower() for e in os.environ.get("GRE_ALLOWED_EMAILS", "").split(",") if e.strip()])


def load_key(root: Path) -> bytes:
    p = Path(root) / "secret.key"
    if not p.exists():
        p.write_bytes(secrets.token_bytes(32))
        p.chmod(0o600)
    return p.read_bytes()


def sign(key: bytes, payload: dict, ttl: int) -> str:
    body = base64.urlsafe_b64encode(json.dumps({**payload, "exp": int(time.time()) + ttl}).encode()).decode()
    mac = hmac.new(key, body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{mac}"


def unsign(key: bytes, token: str | None) -> dict | None:
    if not token or "." not in token:
        return None
    body, mac = token.rsplit(".", 1)
    if not hmac.compare_digest(mac, hmac.new(key, body.encode(), hashlib.sha256).hexdigest()):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(body.encode()))
    except ValueError:
        return None
    return data if data.get("exp", 0) > time.time() else None


def authorize_url(s: Settings, state: str, nonce: str) -> str:
    q = {"client_id": s.client_id, "redirect_uri": s.redirect_uri, "response_type": "code", "scope": "openid email profile",
         "state": state, "nonce": nonce, "prompt": "select_account"}
    return AUTH_URL + "?" + urllib.parse.urlencode(q)


def exchange_code(s: Settings, code: str) -> dict:
    """Trade the code for claims. The ID token arrives over TLS straight from Google's token endpoint."""
    import httpx
    r = httpx.post(TOKEN_URL, data={"code": code, "client_id": s.client_id, "client_secret": s.client_secret,
                                    "redirect_uri": s.redirect_uri, "grant_type": "authorization_code"}, timeout=15)
    r.raise_for_status()
    seg = r.json()["id_token"].split(".")[1]
    return json.loads(base64.urlsafe_b64decode(seg + "=" * (-len(seg) % 4)))


def check_claims(s: Settings, claims: dict, nonce: str) -> str | None:
    """Return a problem description, or None when the claims are acceptable."""
    if claims.get("iss") not in ISSUERS:
        return "wrong issuer"
    aud = claims.get("aud")
    if s.client_id != aud and s.client_id not in (aud if isinstance(aud, list) else []):
        return "wrong audience"
    if int(claims.get("exp", 0)) <= time.time():
        return "token expired"
    if not hmac.compare_digest(str(claims.get("nonce", "")), nonce):
        return "nonce mismatch"
    if not claims.get("email") or not claims.get("email_verified") or not claims.get("sub"):
        return "email not verified"
    if s.allowed and claims["email"].lower() not in s.allowed:
        return "this email is not allowed"
    return None
