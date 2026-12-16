from datetime import date
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import ai, config, db, entry, profile as prof, smart, trophies, usage

HERE = Path(__file__).parent


def create_app(data_dir: Path | None = None) -> FastAPI:
    data = Path(data_dir) if data_dir else config.data_dir()
    conn = db.open_db(data)  # applies migrations; refuses a newer schema
    app = FastAPI(title="GRE Study Tool")
    app.state.conn = conn
    app.state.data_dir = data
    ai.usage_sink = lambda purpose, model, i, o: usage.record(conn, purpose, model, i, o)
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
        return render(request, "profile.html", errors={}, ok=request.query_params.get("ok"), reset=request.query_params.get("reset"), usage=usage.summary(conn))

    @app.post("/profile", response_class=HTMLResponse)
    async def profile_upload(request: Request, file: UploadFile = File(...)):
        data_bytes = await file.read(prof.MAX_BYTES + 1)
        try:
            text = prof.decode_upload(data_bytes)
            prof.import_profile(conn, text)
        except prof.ProfileError as e:
            status = 413 if "larger" in e.errors.get("file", "") else 422
            return render(request, "profile.html", status=status, errors=e.errors, ok=None, usage=usage.summary(conn))
        return RedirectResponse("/profile?ok=1", status_code=303)

    # ---- Spec 02: data entry ----
    def log_ctx(**extra):
        latest = conn.execute("SELECT id, date, type FROM result ORDER BY date DESC, id DESC LIMIT 12").fetchall()
        base = dict(topics=entry.TOPICS, rows=entry.SECTION_ROWS, types=entry.TYPES, recent=latest, feed=entry.recent_work(conn),
                    errors={}, prefill={}, ok=None, draft=None, err_text=None)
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

    @app.post("/log/set", response_class=HTMLResponse)
    async def log_set(request: Request):
        form = dict((await request.form()).items())
        try:
            clean = entry.validate_set(form)
        except entry.EntryError as e:
            return render(request, "log.html", status=422, **log_ctx(errors=e.errors, set_prefill=form))
        entry.save_result(conn, clean)
        _after_write(app)
        return RedirectResponse("/log?ok=Set+saved", status_code=303)

    @app.post("/log/result/{rid}/delete")
    def log_delete(request: Request, rid: int):
        try:
            entry.delete_result(conn, rid)
        except LookupError:
            raise HTTPException(404, "result not found") from None
        except entry.EntryError as e:
            return render(request, "log.html", status=422, **log_ctx(errors=e.errors))
        return RedirectResponse("/log?ok=Entry+deleted", status_code=303)

    @app.post("/log/smart", response_class=HTMLResponse)
    async def log_smart(request: Request):
        form = await request.form()
        files = [await f.read(smart.MAX_PDF_BYTES + 1) for f in form.getlist("files") if getattr(f, "filename", "")]
        try:
            client = app.state.ai_client()
            aid, out = smart.create_draft(conn, app.state.data_dir, client, str(form.get("text") or ""), files)
        except ai.MissingKey as e:
            return render(request, "log.html", status=503, **log_ctx(errors={"smart import": str(e)}))
        except smart.SmartError as e:
            return render(request, "log.html", status=e.status, **log_ctx(errors={"smart import": e.message}))
        except (ai.AIError, ai.PlanInvalid) as e:
            return render(request, "log.html", status=502, **log_ctx(errors={"smart import": f"the AI request failed, nothing was saved: {e}"}))
        return render(request, "log.html", **log_ctx(draft={"id": aid, "sets": out["sets"], "insights": out.get("insights", [])}))

    @app.post("/log/smart/save", response_class=HTMLResponse)
    async def log_smart_save(request: Request):
        form = dict((await request.form()).items())
        try:
            aid = int(form.get("artifact_id", ""))
        except ValueError:
            raise HTTPException(404, "unknown draft") from None
        if conn.execute("SELECT 1 FROM artifact WHERE id=?", (aid,)).fetchone() is None:
            raise HTTPException(404, "unknown draft")
        n = int(form.get("n_sets", 0) or 0)
        cleans, errs = [], {}
        for i in range(n):
            if not form.get(f"s{i}_keep"):
                continue
            try:
                cleans.append(smart.build_clean(form, i))
            except entry.EntryError as e:
                errs.update({f"set {i + 1} {k}": v for k, v in e.errors.items()})
        if errs or not cleans:
            sets = [{k: form.get(f"s{i}_{k}", "") for k in ("source", "date", "section", "kind", "total", "correct", "unanswered", "minutes", "topics", "errors")}
                    for i in range(n)]
            return render(request, "log.html", status=422, **log_ctx(errors=errs or {"save": "keep at least one set"},
                          draft={"id": aid, "sets": sets, "insights": [x for x in (form.get("insights") or "").splitlines() if x.strip()], "raw": True}))
        rids = [entry.save_result(conn, c) for c in cleans]
        smart.link_artifact(conn, aid, rids, [x.strip() for x in (form.get("insights") or "").splitlines() if x.strip()])
        _after_write(app)
        return RedirectResponse(f"/log?ok={len(rids)}+set(s)+imported", status_code=303)

    @app.post("/log/smart/discard")
    async def log_smart_discard(request: Request):
        form = dict((await request.form()).items())
        try:
            smart.discard(conn, app.state.data_dir, int(form.get("artifact_id", "")))
        except ValueError:
            pass
        return RedirectResponse("/log", status_code=303)

    @app.get("/uploads/{name}")
    def uploads(name: str):
        path = app.state.data_dir / "uploads" / name
        if not smart.safe_name(name) or not path.is_file():
            raise HTTPException(404, "not found")
        return FileResponse(path)

    @app.post("/admin/reset", response_class=HTMLResponse)
    async def admin_reset(request: Request):
        form = dict((await request.form()).items())
        if form.get("confirm") != "RESET" or form.get("scope") not in ("logs", "all"):
            return render(request, "profile.html", status=422, errors={"reset": "type RESET and choose a scope"}, ok=None, usage=usage.summary(conn))
        dest = db.reset(conn, app.state.data_dir, form["scope"])
        return RedirectResponse(f"/profile?reset={dest.name}", status_code=303)

    from . import web  # later specs register their routes here
    web.register(app)
    return app


def _after_write(app: FastAPI) -> None:
    from . import web
    web.after_write(app)
