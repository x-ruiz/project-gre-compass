"""Login, Google callback and logout routes plus the request gate (Spec 25)."""
import hmac
import secrets

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import auth, tenancy

PUBLIC = ("/health", "/static", "/login", "/auth/")


def register(app: FastAPI, settings: auth.Settings, tenants: tenancy.Tenants, key: bytes) -> None:
    app.state.google_exchange = auth.exchange_code  # tests inject a fake
    secure = settings.base_url.startswith("https")

    def page(request: Request, status: int = 200, error: str | None = None):
        return app.state.templates.TemplateResponse(request, "login.html", {"error": error, "on": settings.on}, status_code=status)

    def set_cookie(resp, name: str, value: str, ttl: int):
        resp.set_cookie(name, value, max_age=ttl, httponly=True, samesite="lax", secure=secure, path="/")

    @app.middleware("http")
    async def gate(request: Request, call_next):
        if not settings.on:
            token = tenancy.current.set(tenants.local())
        else:
            sess = auth.unsign(key, request.cookies.get(auth.SESSION_COOKIE))
            t = tenants.for_account(sess["sub"]) if sess and sess.get("sub") else None
            if t is None and not request.url.path.startswith(PUBLIC):
                return RedirectResponse("/login", status_code=303)
            token = tenancy.current.set(t)
        try:
            return await call_next(request)
        finally:
            tenancy.current.reset(token)

    @app.get("/login", response_class=HTMLResponse)
    def login_page(request: Request):
        if settings.on and tenancy.current.get() is not None:
            return RedirectResponse("/", status_code=303)
        return page(request)

    @app.get("/auth/google")
    def google_start(request: Request):
        if not settings.on:
            return page(request, 404, "Google sign-in is not configured.")
        state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
        resp = RedirectResponse(auth.authorize_url(settings, state, nonce), status_code=303)
        set_cookie(resp, auth.OAUTH_COOKIE, auth.sign(key, {"state": state, "nonce": nonce}, auth.OAUTH_SECONDS), auth.OAUTH_SECONDS)
        return resp

    @app.get("/auth/callback")
    def google_callback(request: Request, code: str = "", state: str = "", error: str = ""):
        o = auth.unsign(key, request.cookies.get(auth.OAUTH_COOKIE))
        if not settings.on or error or not code or not o or not hmac.compare_digest(str(o.get("state", "")), state):
            return page(request, 400, "Sign-in could not be verified. Please try again.")
        try:
            claims = app.state.google_exchange(settings, code)
        except Exception:
            return page(request, 502, "Google could not be reached. Please try again.")
        problem = auth.check_claims(settings, claims, o["nonce"])
        if problem:
            return page(request, 403, f"Sign-in refused: {problem}.")
        t = tenants.sign_up(claims["sub"], claims["email"], claims.get("name") or claims["email"])
        resp = RedirectResponse("/", status_code=303)
        set_cookie(resp, auth.SESSION_COOKIE, auth.sign(key, {"sub": claims["sub"]}, auth.SESSION_SECONDS), auth.SESSION_SECONDS)
        resp.delete_cookie(auth.OAUTH_COOKIE, path="/")
        return resp

    @app.post("/auth/logout")
    def logout():
        resp = RedirectResponse("/login", status_code=303)
        resp.delete_cookie(auth.SESSION_COOKIE, path="/")
        return resp
