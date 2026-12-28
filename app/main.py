import json
from datetime import date
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import ai, auth, config, db, entry, login, profile as prof, smart, tenancy, trophies, upload, usage

HERE = Path(__file__).parent


def create_app(data_dir: Path | None = None, settings: auth.Settings | None = None) -> FastAPI:
    data = Path(data_dir) if data_dir else config.data_dir()
    settings = settings or auth.from_env()
    tenants = tenancy.Tenants(data, settings.on)
    if not settings.on:
        tenants.local()  # applies migrations now; refuses a newer schema
    conn, data_proxy = tenancy.ConnProxy(tenants), tenancy.DirProxy(tenants)
    app = FastAPI(title="GRE Compass")
    app.state.conn = conn
    app.state.data_dir = data_proxy
    app.state.tenants, app.state.auth = tenants, settings
    key = auth.load_key(data)
    ai.usage_sink = lambda purpose, model, i, o: usage.record(conn, purpose, model, i, o)
    app.state.templates = Jinja2Templates(directory=str(HERE / "templates"))
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")

    def render(request: Request, name: str, status: int = 200, **ctx):
        ctx.setdefault("profile", prof.get_profile(conn))
        ctx.setdefault("today", date.today().isoformat())
        ctx.setdefault("path", request.url.path)
        ctx.setdefault("celebrate", trophies.unseen(conn))
        ctx.setdefault("xp", trophies.xp(conn))
        t = tenancy.current.get()
        ctx.setdefault("user", t.user if settings.on and t else None)
        return app.state.templates.TemplateResponse(request, name, ctx, status_code=status)

    app.state.render = render
    login.register(app, settings, tenants, key)

    @app.get("/health")
    def health():
        if settings.on and tenancy.current.get() is None:
            return {"status": "ok", "auth": True}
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
        base = dict(topics=entry.TOPICS, rows=entry.SECTION_ROWS, types=entry.TYPES, recent=latest,
                    errors={}, prefill={}, ok=None, draft=None, err_text=None, causes=entry.CAUSES)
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

    def back_to(request: Request) -> bool:
        """True when the form came from a set page (`?back=sets`), so the redirect returns there."""
        return request.query_params.get("back") == "sets"

    @app.post("/log/result/{rid}/delete")
    def log_delete(request: Request, rid: int):
        try:
            ids, names = smart.set_files(conn, rid)
            entry.delete_result(conn, rid)
            smart.drop_set_files(conn, app.state.data_dir, ids, names)
        except LookupError:
            raise HTTPException(404, "result not found") from None
        except entry.EntryError as e:
            return render(request, "log.html", status=422, **log_ctx(errors=e.errors))
        return RedirectResponse("/sets" if back_to(request) else "/log?ok=Entry+deleted", status_code=303)

    def _topic_rows(x) -> list[dict]:
        if isinstance(x, str):
            try:
                return smart.parse_topic_lines(x)
            except entry.EntryError:
                return []
        return [{"topic": t["topic"], "correct": t["correct"], "total": t["total"]} for t in x or []]

    def _draft(aid: int, out: dict) -> dict:
        out = {**out, "sets": [{**s, "topics": _topic_rows(s.get("topics"))} for s in out["sets"]]}
        ft = out.get("full_test") or {}
        full = {"name": ft.get("name") or "", "date": ft.get("date") or "", "quant": ft.get("scaled_quant") or "", "verbal": ft.get("scaled_verbal") or "",
                "writing": ft.get("scaled_writing") or ""}
        full["found"] = bool(full["quant"] or full["verbal"])
        return {"id": aid, "sets": out["sets"], "full": full, "insights": out.get("insights", []), "tips": out.get("tips", []),
                "lessons": [*out.get("lessons_typed", []), *out.get("lessons_found", [])]}

    @app.post("/log/smart", response_class=HTMLResponse)
    async def log_smart(request: Request):
        form = await request.form()
        files = [await f.read(smart.MAX_PDF_BYTES + 1) for f in form.getlist("files") if getattr(f, "filename", "")]
        qfiles = [await f.read(smart.MAX_PDF_BYTES + 1) for f in form.getlist("question_files") if getattr(f, "filename", "")]
        try:
            client = app.state.ai_client()
            aid, out = upload.create_draft(conn, app.state.data_dir, client, str(form.get("text") or ""), str(form.get("lessons") or ""), files, qfiles)
        except ai.MissingKey as e:
            return render(request, "log.html", status=503, **log_ctx(errors={"smart import": str(e)}))
        except smart.SmartError as e:
            return render(request, "log.html", status=e.status, **log_ctx(errors={"smart import": e.message}))
        except (ai.AIError, ai.PlanInvalid) as e:
            return render(request, "log.html", status=502, **log_ctx(errors={"smart import": f"the AI request failed, nothing was saved: {e}"}))
        return render(request, "log.html", **log_ctx(draft=_draft(aid, out)))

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
        cleans, errs, all_misses = [], {}, []
        for i in range(n):
            if not form.get(f"s{i}_keep"):
                continue
            rows = []
            for k in range(int(form.get(f"s{i}_nt", 0) or 0)):
                t = (form.get(f"s{i}_t{k}_topic") or "").strip()
                if t:
                    rows.append(f"{t} {(form.get(f's{i}_t{k}_correct') or '0').strip()}/{(form.get(f's{i}_t{k}_total') or '0').strip()}")
            if form.get(f"s{i}_nt") is not None:
                form[f"s{i}_topics"] = "\n".join(rows)
            try:
                c = smart.build_clean(form, i)
                ms = upload.misses_from_form(form, i)
                size = sum(s["total"] or 0 for s in c["sections"])
                numbered = lambda m: (m["question_number"], size) if 1 <= m["question_number"] <= size else (None, None)
                c["errors"] = [*c["errors"], *[(m["topic"], entry.CAUSES[m["cause"]][1], m["cause"], *numbered(m)) for m in ms]]
                cleans.append(c)
                all_misses.append(ms)
            except entry.EntryError as e:
                errs.update({f"set {i + 1} {k}": v for k, v in e.errors.items()})
        ft = {k: (form.get("ft_" + k) or "").strip() for k in ("name", "date", "quant", "verbal", "writing")}
        tests = [j for j, c in enumerate(cleans) if c["type"] == "practice_test"]
        if tests and not errs:
            try:
                merged, mm = smart.merge_full_test([cleans[j] for j in tests], [all_misses[j] for j in tests], ft)
                keep = [j for j in range(len(cleans)) if j not in tests]
                cleans = [cleans[j] for j in keep if j < tests[0]] + [merged] + [cleans[j] for j in keep if j > tests[0]]
                all_misses = [all_misses[j] for j in keep if j < tests[0]] + [mm] + [all_misses[j] for j in keep if j > tests[0]]
            except entry.EntryError as e:
                errs.update({f"full test {k}": v for k, v in e.errors.items()})
        if errs or not cleans:
            sets = [{**{k: form.get(f"s{i}_{k}", "") for k in ("source", "date", "section", "kind", "total", "correct", "unanswered", "minutes", "errors")},
                     "topics": _topic_rows(form.get(f"s{i}_topics", "")),
                     "misses": [{k2: form.get(f"s{i}_m{j}_{k}", "") for k2, k in (("question_ref", "ref"), ("question_number", "qn"), ("topic", "topic"), ("cause", "cause"), ("what_happened", "what"),
                                ("deep_cause", "deep"), ("pattern", "pattern"), ("trigger", "trigger"), ("rule", "rule"))}
                                for j in range(int(form.get(f"s{i}_nm", 0) or 0))]} for i in range(n)]
            return render(request, "log.html", status=422, **log_ctx(errors=errs or {"save": "keep at least one set"},
                          draft={"id": aid, "sets": sets, "full": ft, "insights": [x for x in (form.get("insights") or "").splitlines() if x.strip()], "raw": True}))
        rids = [entry.save_result(conn, c) for c in cleans]
        for rid, ms in zip(rids, all_misses):
            upload.save_guide(conn, rid, ms)
        row = conn.execute("SELECT extracted FROM artifact WHERE id=?", (aid,)).fetchone()
        try:
            upload.save_extras(conn, rids[0], json.loads(row["extracted"] or "{}"))
        except (ValueError, KeyError, TypeError):
            pass  # an older-shaped draft has no extras
        smart.link_artifact(conn, aid, rids, [x.strip() for x in (form.get("insights") or "").splitlines() if x.strip()])
        _after_write(app)
        return RedirectResponse(f"/log?ok={len(rids)}+set(s)+imported", status_code=303)

    @app.post("/sets/{rid}/scores")
    async def set_scores(request: Request, rid: int):
        form = dict((await request.form()).items())
        try:
            entry.set_scaled(conn, rid, form)
        except LookupError:
            raise HTTPException(404, "result not found") from None
        except entry.EntryError as e:
            return PlainTextResponse("; ".join(f"{k}: {v}" for k, v in e.errors.items()), status_code=422)
        _after_write(app)
        return RedirectResponse(f"/sets/{rid}", status_code=303)

    @app.post("/log/smart/discard")
    async def log_smart_discard(request: Request):
        form = dict((await request.form()).items())
        try:
            smart.discard(conn, app.state.data_dir, int(form.get("artifact_id", "")))
        except ValueError:
            pass
        return RedirectResponse("/log", status_code=303)

    @app.post("/log/result/{rid}/questions")
    async def log_questions_add(request: Request, rid: int):
        form = await request.form()
        files = [await f.read(smart.MAX_PDF_BYTES + 1) for f in form.getlist("question_files") if getattr(f, "filename", "")]
        try:
            smart.add_question_pdfs(conn, app.state.data_dir, rid, files)
        except LookupError:
            raise HTTPException(404, "result not found") from None
        except smart.SmartError as e:
            return render(request, "log.html", status=e.status, **log_ctx(errors={"question PDFs": e.message}))
        return RedirectResponse(f"/sets/{rid}" if back_to(request) else "/log?ok=Question+PDFs+added", status_code=303)

    @app.post("/log/result/{rid}/questions/{name}/delete")
    def log_questions_delete(request: Request, rid: int, name: str):
        try:
            smart.remove_question_pdf(conn, app.state.data_dir, rid, name)
        except LookupError:
            raise HTTPException(404, "file not found") from None
        return RedirectResponse(f"/sets/{rid}" if back_to(request) else "/log?ok=Question+PDF+removed", status_code=303)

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
