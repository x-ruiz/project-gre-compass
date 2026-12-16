from datetime import date
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import config, db, entry, profile as prof, trophies

HERE = Path(__file__).parent


def create_app(data_dir: Path | None = None) -> FastAPI:
    data = Path(data_dir) if data_dir else config.data_dir()
    conn = db.open_db(data)  # applies migrations; refuses a newer schema
    app = FastAPI(title="GRE Study Tool")
    app.state.conn = conn
    app.state.templates = Jinja2Templates(directory=str(HERE / "templates"))
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")

    def render(request: Request, name: str, status: int = 200, **ctx):
        ctx.setdefault("profile", prof.get_profile(conn))
        ctx.setdefault("today", date.today().isoformat())
        ctx.setdefault("path", request.url.path)
        ctx.setdefault("celebrate", trophies.unseen(conn))
        ctx.setdefault("xp", trophies.xp(conn))
        return app.state.templates.TemplateResponse(request, name, ctx, status_code=status)

    app.state.render = render

    @app.get("/health")
    def health():
        try:
            version = db.current_version(conn)
            has = prof.get_profile(conn) is not None
        except Exception:
            return JSONResponse({"status": "down"}, status_code=503)
        return {"status": "ok", "schema_version": version, "profile": has}

    @app.get("/profile", response_class=HTMLResponse)
    def profile_page(request: Request):
        return render(request, "profile.html", errors={}, ok=request.query_params.get("ok"))

    @app.post("/profile", response_class=HTMLResponse)
    async def profile_upload(request: Request, file: UploadFile = File(...)):
        data_bytes = await file.read(prof.MAX_BYTES + 1)
        try:
            text = prof.decode_upload(data_bytes)
            prof.import_profile(conn, text)
        except prof.ProfileError as e:
            status = 413 if "larger" in e.errors.get("file", "") else 422
            return render(request, "profile.html", status=status, errors=e.errors, ok=None)
        return RedirectResponse("/profile?ok=1", status_code=303)

    # ---- Spec 02: data entry ----
    def log_ctx(**extra):
        latest = conn.execute("SELECT id, date, type FROM result ORDER BY date DESC, id DESC LIMIT 12").fetchall()
        base = dict(topics=entry.TOPICS, rows=entry.SECTION_ROWS, types=entry.TYPES, recent=latest,
                    errors={}, prefill={}, ok=None)
        base.update(extra)
        return base

    @app.get("/log", response_class=HTMLResponse)
    def log_page(request: Request):
        return render(request, "log.html", **log_ctx(ok=request.query_params.get("ok")))

    @app.post("/log/result", response_class=HTMLResponse)
    async def log_result(request: Request):
        form = dict((await request.form()).items())
        try:
            clean = entry.validate_result(form)
        except entry.EntryError as e:
            return render(request, "log.html", status=422, **log_ctx(errors=e.errors, prefill=form))
        entry.save_result(conn, clean)
        _after_write(app)
        return RedirectResponse("/log?ok=Result+saved", status_code=303)

    @app.post("/log/errors", response_class=HTMLResponse)
    async def log_errors(request: Request):
        form = dict((await request.form()).items())
        try:
            rows = entry.parse_shorthand(form.get("text", ""))
            rid = form.get("result_id") or None
            if rid is None:
                last = conn.execute("SELECT id FROM result ORDER BY date DESC, id DESC LIMIT 1").fetchone()
                rid = last["id"] if last else None
            n = entry.save_errors(conn, rows, int(rid) if rid else None)
        except entry.EntryError as e:
            return render(request, "log.html", status=422, **log_ctx(errors=e.errors, err_text=form.get("text", "")))
        _after_write(app)
        return RedirectResponse(f"/log?ok={n}+errors+logged", status_code=303)

    @app.post("/log/session", response_class=HTMLResponse)
    async def log_session(request: Request):
        form = dict((await request.form()).items())
        form["completed"] = "on" if form.get("completed") else "off"
        try:
            entry.save_session(conn, form)
        except entry.EntryError as e:
            return render(request, "log.html", status=422, **log_ctx(errors=e.errors))
        _after_write(app)
        return RedirectResponse("/log?ok=Session+saved", status_code=303)

    @app.post("/log/import", response_class=HTMLResponse)
    async def log_import(request: Request):
        form = dict((await request.form()).items())
        try:
            pre = entry.parse_report(form.get("report", ""))
        except entry.EntryError as e:
            return render(request, "log.html", status=422, **log_ctx(errors=e.errors))
        pre.setdefault("type", "practice_test")
        pre["date"] = date.today().isoformat()
        return render(request, "log.html", **log_ctx(prefill=pre, ok="Report parsed: review the numbers, then save"))

    from . import web  # later specs register their routes here
    web.register(app)
    return app


def _after_write(app: FastAPI) -> None:
    from . import web
    web.after_write(app)
