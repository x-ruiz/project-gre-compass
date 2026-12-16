"""Routes for dashboard, trophies, plan, schedule, coaching (registered by later specs)."""
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import profile as prof


def register(app: FastAPI) -> None:
    conn = app.state.conn
    render = app.state.render

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        if prof.get_profile(conn) is None:
            return RedirectResponse("/profile", status_code=303)
        return render(request, "home.html")


def after_write(app: FastAPI) -> None:
    """Hook run after every committed write (trophy evaluation lands here)."""
