"""Routes for dashboard and trophies (and later plan, schedule, coaching)."""
import os
from datetime import date

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from . import ai, charts, coach, entry, metrics, plan_store, profile as prof, trophies


def today_day(conn):
    d = plan_store.days(plan_store.get_active(conn)).get(date.today().isoformat())
    if d is None:
        return None
    return {**d, "status": "done" if d["date"] in metrics.completed_dates(conn) else "today"}


def register(app: FastAPI) -> None:
    conn = app.state.conn
    render = app.state.render
    app.state.ai_client = ai.default_client  # tests inject a fake factory

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        p = prof.get_profile(conn)
        if p is None:
            return RedirectResponse("/profile", status_code=303)
        d = metrics.dashboard(conn, p, date.today())
        items = trophies.case(conn)
        return render(request, "home.html", d=d, nxt=trophies.next_within_reach(items),
                      traj_svg=charts.trajectory_svg(d["traj"]), err_svg=charts.stacked_bars_svg(d["errors"]),
                      unans_svg=charts.line_svg([x["unanswered"] for x in d["pacing"]], "Unanswered per quant section", "#f87171"),
                      today_day=today_day(conn))

    def day_status(day: dict, done: set[str], today: str) -> str:
        if day["date"] in done:
            return "done"
        if day["date"] == today:
            return "today"
        return "missed" if day["date"] < today and day.get("kind") != "rest" else "upcoming"

    def schedule_ctx(error: str | None = None):
        plan = plan_store.get_active(conn)
        done = metrics.completed_dates(conn)
        today = date.today().isoformat()
        weeks = []
        for w in (plan or {}).get("weeks", []):
            weeks.append({**w, "days": [{**d, "status": day_status(d, done, today)} for d in w["days"]]})
        return dict(plan=plan, weeks=weeks, error=error, has_key=bool(os.environ.get("ANTHROPIC_API_KEY")))

    @app.get("/schedule", response_class=HTMLResponse)
    def schedule(request: Request):
        return render(request, "schedule.html", **schedule_ctx())

    @app.post("/plan/generate", response_class=HTMLResponse)
    def plan_generate(request: Request):
        if prof.get_profile(conn) is None:
            return render(request, "schedule.html", status=409, **schedule_ctx("Import a profile first."))
        try:
            ai.generate_plan(conn, app.state.ai_client())
        except ai.MissingKey as e:
            return render(request, "schedule.html", status=503, **schedule_ctx(str(e)))
        except ai.AIError as e:
            return render(request, "schedule.html", status=502, **schedule_ctx(f"The AI request failed: {e}. Try again."))
        except ai.PlanInvalid as e:
            return render(request, "schedule.html", status=502,
                          **schedule_ctx("The model's plan broke these rules twice, so nothing was changed: " + "; ".join(e.violations[:6])))
        return RedirectResponse("/schedule", status_code=303)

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
                         " ON CONFLICT(date) DO UPDATE SET completed=1, planned_minutes=excluded.planned_minutes",
                         (d, day.get("minutes", 60), topic, day.get("minutes", 60)))
        after_write(app)
        return RedirectResponse("/schedule", status_code=303)

    @app.post("/schedule/day/{d}/undo")
    def day_undo(d: str):
        _plan_day(d)
        with conn:
            conn.execute("DELETE FROM study_session WHERE date=?", (d,))
        return RedirectResponse("/schedule", status_code=303)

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
