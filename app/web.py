"""Routes for the dashboard, coaching review, study guide and trophies."""
from datetime import date

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse

from . import ai, charts, coach, entry, guide, metrics, profile as prof, tenancy, trophies, usage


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
                      cause_svg=charts.cause_bars_svg(d["cause_weeks"]), cause_colors=charts.CAUSE_COLORS)

    @app.get("/insights", response_class=HTMLResponse)
    def insights_page(request: Request):
        view = "sets" if request.query_params.get("view") == "sets" else "all"
        if view == "sets":
            sets = metrics.set_list(conn)
            try:
                want = int(request.query_params.get("set", ""))
            except ValueError:
                want = sets[0]["id"] if sets else 0
            detail = metrics.set_detail(conn, want) or (metrics.set_detail(conn, sets[0]["id"]) if sets else None)
            return render(request, "insights.html", view=view, sets=sets, s=detail, cause_colors=charts.CAUSE_COLORS, causes=entry.CAUSES)
        d = metrics.insights(conn)
        return render(request, "insights.html", view=view, d=d, pos_svg=charts.position_svg(d["position"]["buckets"]), cause_colors=charts.CAUSE_COLORS,
                      causes=entry.CAUSES, min_position=metrics.MIN_POSITION)

    def coach_ctx(error: str | None = None):
        row, rep = coach.latest(conn)
        return dict(row=row, rep=rep, error=error, stale=metrics.stale_days(conn, date.today()))

    @app.get("/coach", response_class=HTMLResponse)
    def coach_page(request: Request):
        return render(request, "coach.html", **coach_ctx())

    @app.post("/coach/weekly", response_class=HTMLResponse)
    def coach_weekly(request: Request):
        try:
            coach.generate_report(conn, app.state.ai_client())
        except LookupError:
            return render(request, "coach.html", status=409, **coach_ctx("Import a profile first."))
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

    @app.get("/sets", response_class=HTMLResponse)
    def sets_page(request: Request):
        return render(request, "sets.html", groups=metrics.grouped_cards(conn))

    @app.get("/sets/{rid}", response_class=HTMLResponse)
    def set_page(request: Request, rid: int):
        s = metrics.set_breakdown(conn, rid)
        if s is None:
            return RedirectResponse("/sets", status_code=303)
        return render(request, "set.html", s=s, cause_colors=charts.CAUSE_COLORS, causes=entry.CAUSES)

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

