"""Routes for dashboard and trophies (and later plan, schedule, coaching)."""
import os
import threading
import time
from datetime import date, timedelta

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse

from . import ai, charts, coach, entry, guide, metrics, plan_store, planner, profile as prof, tenancy, trophies, usage


def today_day(conn):
    d = plan_store.days(plan_store.get_active(conn)).get(date.today().isoformat())
    if d is None:
        return None
    return {**d, "status": "done" if d["date"] in metrics.completed_dates(conn) else "today"}


def register(app: FastAPI) -> None:
    conn = app.state.conn
    render = app.state.render
    def default_client():
        c = ai.default_client()
        real = app.state.tenants.resolve().conn  # metering follows the account that made the request
        c.sink = lambda purpose, model, i, o: usage.record(real, purpose, model, i, o)
        return c

    app.state.ai_client = default_client  # tests inject a fake factory

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        p = prof.get_profile(conn)
        if p is None:
            return RedirectResponse("/profile", status_code=303)
        d = metrics.dashboard(conn, p, date.today())
        items = trophies.case(conn)
        return render(request, "home.html", d=d, nxt=trophies.next_within_reach(items),
                      traj_svg=charts.trajectory_svg(d["traj"]) if d["traj"]["points"] else "",
                      cause_svg=charts.cause_bars_svg(d["cause_weeks"]), cause_colors=charts.CAUSE_COLORS, today_day=today_day(conn))

    def day_status(day: dict, sessions: dict, today: str) -> str:
        s = sessions.get(day["date"])
        if s is not None:
            if s["outcome"] == "skipped" or not s["completed"]:
                return "skipped"
            return "different" if s["outcome"] == "different" else "done"
        if day["date"] == today:
            return "today"
        return "missed" if day["date"] < today and day.get("kind") != "rest" else "upcoming"

    def schedule_ctx(error: str | None = None, selected: str | None = None):
        plan = plan_store.get_active(conn)
        sessions = {r["date"]: r for r in conn.execute("SELECT * FROM study_session")}
        today = date.today().isoformat()
        weeks, cal_days = [], {}
        for w in (plan or {}).get("weeks", []):
            weeks.append({**w, "days": [{**d, "status": day_status(d, sessions, today)} for d in w["days"]]})
            for d in weeks[-1]["days"]:
                cal_days[d["date"]] = {"kind": d["kind"], "minutes": d["minutes"], "status": d["status"],
                                       "blocks": d.get("blocks", []), "theme": w.get("theme", ""), "check_band": w.get("check_band", ""),
                                       "actual": ({"outcome": sessions[d["date"]]["outcome"], "note": sessions[d["date"]]["actual_note"] or "",
                                                   "minutes": sessions[d["date"]]["minutes"], "topic": sessions[d["date"]]["focus_topic"] or ""}
                                                  if d["date"] in sessions else None)}
        cal = {"days": cal_days, "today": today, "selected": selected or "", "topics": entry.TOPICS,
               "milestones": {m["date"]: m["rule"] for m in (plan or {}).get("milestones", []) if isinstance(m, dict) and "date" in m}}
        job = dict(app.state.plan_job)
        job["elapsed"] = int(time.time() - job["started"]) if job["status"] == "running" else 0
        job["pct"] = round(100 * job["step"] / job["steps"]) if job["steps"] else 0
        if error is None and job["status"] == "error":
            error = job["error"]
        return dict(plan=plan, weeks=weeks, cal=cal, error=error, job=job, has_key=bool(os.environ.get("ANTHROPIC_API_KEY")))

    @app.get("/schedule", response_class=HTMLResponse)
    def schedule(request: Request, d: str | None = None, adjusted: int = 0):
        return render(request, "schedule.html", adjusted=bool(adjusted), **schedule_ctx(selected=d))

    app.state.plan_job = tenancy.PerAccount(app.state.tenants, lambda: {"status": "idle", "chars": 0, "started": 0.0, "step": 0, "steps": 0, "error": None})
    app.state.run_inline = False  # tests run the job synchronously
    job_lock = threading.Lock()

    def run_job(real, client, job, replan_from: date | None = None):
        # Runs in a worker thread: it gets the account's own connection, client and job record explicitly.
        try:
            planner.generate_plan(real, client, on_progress=lambda n: job.update(chars=n),
                                  on_step=lambda d, t: job.update(step=d, steps=t), replan_from=replan_from)
            job.update(status="done", error=None)
        except ai.MissingKey as e:
            job.update(status="error", error=str(e))
        except ai.AIError as e:
            job.update(status="error", error=f"The AI request failed: {e}. Your previous plan is unchanged; try again.")
        except ai.PlanInvalid as e:
            job.update(status="error", error="The model's plan broke these rules twice, so nothing was changed: " + "; ".join(e.violations[:6]))
        except Exception as e:  # never leave the page spinning
            job.update(status="error", error=f"Unexpected error: {type(e).__name__}: {e}")

    def start_job(request: Request, replan_from: date | None):
        if prof.get_profile(conn) is None:
            return render(request, "schedule.html", status=409, **schedule_ctx("Import a profile first."))
        try:
            client = app.state.ai_client()  # fail fast on a missing key
        except ai.MissingKey as e:
            return render(request, "schedule.html", status=503, **schedule_ctx(str(e)))
        job, real = app.state.plan_job.mine(), app.state.tenants.resolve().conn
        with job_lock:
            if job["status"] != "running":
                job.update(status="running", chars=0, step=0, steps=0, started=time.time(), error=None)
                if app.state.run_inline:
                    run_job(real, client, job, replan_from)
                else:
                    threading.Thread(target=run_job, args=(real, client, job, replan_from), daemon=True).start()
        return RedirectResponse("/schedule", status_code=303)

    @app.post("/plan/generate", response_class=HTMLResponse)
    def plan_generate(request: Request):
        return start_job(request, None)  # from today; earlier days are preserved

    @app.post("/plan/replan", response_class=HTMLResponse)
    async def plan_replan(request: Request):
        form = await request.form()
        start = date.today() + (timedelta(days=1) if form.get("from", "tomorrow") == "tomorrow" else timedelta(0))
        return start_job(request, start)

    @app.get("/plan/job")
    def plan_job():
        j = dict(app.state.plan_job)
        j["elapsed"] = int(time.time() - j["started"]) if j["status"] == "running" else 0
        return j

    @app.get("/plan/status")
    def plan_status():
        return {"plan": plan_store.get_active(conn) is not None, "api_key": bool(os.environ.get("ANTHROPIC_API_KEY"))}

    def _plan_day(d: str) -> dict:
        day = plan_store.days(plan_store.get_active(conn)).get(d)
        if day is None:
            raise HTTPException(404, "date not in the active plan")
        return day

    @app.post("/schedule/day/{d}/done")
    def day_done(d: str):
        day = _plan_day(d)
        topic = next((b["topic"].lower() for b in day.get("blocks", []) if b.get("topic", "").lower() in entry.TOPICS), None)
        with conn:
            conn.execute("INSERT INTO study_session (date,completed,minutes,focus_topic,planned_minutes) VALUES (?,1,?,?,?)"
                         " ON CONFLICT(date) DO UPDATE SET completed=1, outcome='plan', actual_note=NULL, planned_minutes=excluded.planned_minutes",
                         (d, day.get("minutes", 60), topic, day.get("minutes", 60)))
        after_write(app)
        return RedirectResponse(f"/schedule?d={d}", status_code=303)

    @app.post("/schedule/day/{d}/actual", response_class=HTMLResponse)
    async def day_actual(request: Request, d: str):
        _plan_day(d)
        form = dict((await request.form()).items())
        errors = {}
        outcome = form.get("outcome", "different")
        if outcome not in ("different", "skipped"):
            errors["outcome"] = "must be different or skipped"
        try:
            if date.fromisoformat(d) > date.today():
                errors["date"] = "cannot record a future day"
        except ValueError:
            errors["date"] = "invalid date"
        try:
            minutes = int(form.get("minutes") or 0)
            if not 0 <= minutes <= 600:
                raise ValueError
        except ValueError:
            errors["minutes"] = "must be 0-600"
            minutes = 0
        topic = (form.get("topic") or "").strip().lower() or None
        if topic and topic not in entry.TOPICS:
            errors["topic"] = "unknown topic"
        note = (form.get("note") or "").strip()[:500]
        if errors:
            return render(request, "schedule.html", status=422, **schedule_ctx("; ".join(f"{k}: {v}" for k, v in errors.items()), selected=d))
        completed = 1 if outcome == "different" else 0
        with conn:
            conn.execute("INSERT INTO study_session (date,completed,minutes,focus_topic,outcome,actual_note) VALUES (?,?,?,?,?,?)"
                         " ON CONFLICT(date) DO UPDATE SET completed=excluded.completed, minutes=excluded.minutes,"
                         " focus_topic=excluded.focus_topic, outcome=excluded.outcome, actual_note=excluded.actual_note",
                         (d, completed, minutes if completed else 0, topic, outcome, note))
        after_write(app)
        return RedirectResponse(f"/schedule?d={d}&adjusted=1", status_code=303)

    @app.post("/schedule/day/{d}/undo")
    def day_undo(d: str):
        _plan_day(d)
        with conn:
            conn.execute("DELETE FROM study_session WHERE date=?", (d,))
        return RedirectResponse(f"/schedule?d={d}", status_code=303)

    def coach_ctx(error: str | None = None):
        row, rep = coach.latest(conn)
        return dict(row=row, rep=rep, error=error, stale=metrics.stale_days(conn, date.today()),
                    has_plan=plan_store.get_active(conn) is not None)

    @app.get("/coach", response_class=HTMLResponse)
    def coach_page(request: Request):
        return render(request, "coach.html", **coach_ctx())

    @app.post("/coach/weekly", response_class=HTMLResponse)
    def coach_weekly(request: Request):
        try:
            coach.generate_report(conn, app.state.ai_client())
        except LookupError:
            return render(request, "coach.html", status=409, **coach_ctx("Generate a plan first."))
        except ai.MissingKey as e:
            return render(request, "coach.html", status=503, **coach_ctx(str(e)))
        except (ai.AIError, ai.PlanInvalid) as e:
            return render(request, "coach.html", status=502, **coach_ctx(f"Coaching failed, plan unchanged: {e}"))
        return RedirectResponse("/coach", status_code=303)

    def guide_view(request: Request, status: int, error: str | None):
        return render(request, "guide.html", status=status, error=error, sheet=guide.latest_sheet(conn), entries=list(reversed(guide.stored(conn))), tips=guide.tips(conn), fixed=False, causes=entry.CAUSES)

    @app.post("/coach/guide", response_class=HTMLResponse)
    async def coach_guide(request: Request):
        form = await request.form()
        files = [await f.read(guide.smart.MAX_PDF_BYTES + 1) for f in form.getlist("files") if getattr(f, "filename", "")]
        try:
            guide.analyze(conn, app.state.ai_client(), str(form.get("lessons") or ""), files)
        except ai.MissingKey as e:
            return guide_view(request, 503, str(e))
        except guide.GuideError as e:
            return guide_view(request, e.status, e.message)
        except ai.PlanInvalid as e:
            return guide_view(request, 502, "The analysis stayed too shallow, nothing was saved: " + "; ".join(e.violations[:4]))
        except ai.AIError as e:
            return guide_view(request, 502, f"The AI request failed, nothing was saved: {e}")
        return RedirectResponse("/guide", status_code=303)

    @app.get("/guide", response_class=HTMLResponse)
    def guide_page(request: Request, fixed: int = 0):
        ents = guide.stored(conn)
        return render(request, "guide.html", sheet=guide.latest_sheet(conn), entries=list(reversed(ents)), tips=guide.tips(conn), error=None, fixed=bool(fixed), causes=entry.CAUSES)

    @app.get("/guide.md", response_class=PlainTextResponse)
    def guide_md():
        return PlainTextResponse(guide.to_markdown(conn), headers={"Content-Disposition": 'attachment; filename="gre-test-day-sheet.md"'},
                                 media_type="text/markdown")

    @app.post("/guide/entry/{eid}/reassess", response_class=HTMLResponse)
    async def guide_reassess(request: Request, eid: int):
        form = await request.form()
        try:
            guide.reassess(conn, app.state.ai_client(), eid, str(form.get("note") or ""), str(form.get("cause") or ""))
        except LookupError:
            raise HTTPException(404, "entry not found") from None
        except ai.MissingKey as e:
            return guide_view(request, 503, str(e))
        except guide.GuideError as e:
            return guide_view(request, e.status, e.message)
        except (ai.AIError, ai.PlanInvalid) as e:
            return guide_view(request, 502, f"Re-assessment failed, the entry is unchanged: {e}")
        return RedirectResponse("/guide?fixed=1", status_code=303)

    @app.post("/guide/tip/{tid}/delete")
    def guide_tip_delete(tid: int):
        guide.delete_tip(conn, tid)
        return RedirectResponse("/guide", status_code=303)

    @app.post("/guide/entry/{eid}/delete")
    def guide_delete(eid: int):
        guide.delete_entry(conn, eid)
        return RedirectResponse("/guide", status_code=303)

    @app.post("/coach/{rid}/accept")
    def coach_accept(rid: int):
        try:
            coach.accept(conn, rid)
        except LookupError:
            raise HTTPException(404, "report not found") from None
        except ValueError as e:
            raise HTTPException(409, str(e)) from None
        return RedirectResponse("/coach", status_code=303)

    @app.get("/trophies", response_class=HTMLResponse)
    def trophy_page(request: Request):
        items = trophies.case(conn)
        return render(request, "trophies.html", items=items, nxt=trophies.next_within_reach(items))

    @app.post("/trophies/seen")
    def trophies_seen():
        trophies.mark_seen(conn)
        return RedirectResponse("/", status_code=303)


def after_write(app: FastAPI) -> None:
    """Hook run after every committed write: record trophy unlocks."""
    trophies.evaluate(app.state.conn, date.today())
