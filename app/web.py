"""Routes for dashboard and trophies (and later plan, schedule, coaching)."""
from datetime import date

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import charts, metrics, profile as prof, trophies


def register(app: FastAPI) -> None:
    conn = app.state.conn
    render = app.state.render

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
                      today_plan=None)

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
