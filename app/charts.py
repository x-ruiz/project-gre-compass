"""Server-rendered SVG charts (no JS dependency, works offline)."""
from datetime import date

from markupsafe import Markup

W, H, PAD = 560, 220, 34


def _x(d: str, d0: date, d1: date) -> float:
    span = max(1, (d1 - d0).days)
    return PAD + (W - 2 * PAD) * ((date.fromisoformat(d) - d0).days / span)


def trajectory_svg(traj: dict) -> Markup:
    if not traj["start"]:
        return Markup("")
    d0, d1 = date.fromisoformat(traj["start"][0]), date.fromisoformat(traj["end_date"])
    lo, hi = traj["band"]
    vals = [p["score"] for p in traj["points"]] + [traj["start"][1], lo, hi]
    ymin, ymax = min(vals) - 3, max(vals) + 3
    y = lambda v: H - PAD - (H - 2 * PAD) * ((v - ymin) / (ymax - ymin))
    x = lambda d: _x(d, d0, d1)
    out = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Score trajectory">']
    out.append(f'<rect x="{PAD}" y="{y(hi):.1f}" width="{W-2*PAD}" height="{max(2,y(lo)-y(hi)):.1f}" fill="#b69cf6" opacity=".18"/>')
    out.append(f'<line x1="{x(traj["start"][0]):.1f}" y1="{y(traj["start"][1]):.1f}" x2="{x(traj["end_date"]):.1f}" y2="{y(lo):.1f}" stroke="#86868b" stroke-dasharray="5 4"/>')
    pts = sorted(traj["points"], key=lambda p: p["date"])
    if len(pts) > 1:
        poly = " ".join(f'{x(p["date"]):.1f},{y(p["score"]):.1f}' for p in pts)
        out.append(f'<polyline points="{poly}" fill="none" stroke="#b69cf6" stroke-width="2.5"/>')
    for p in pts:
        fill = "none" if p["est"] else "#b69cf6"
        out.append(f'<circle cx="{x(p["date"]):.1f}" cy="{y(p["score"]):.1f}" r="4.5" fill="{fill}" stroke="#d6c8ff" stroke-width="2"><title>{p["date"]}: {p["score"]}{" (est.)" if p["est"] else ""}</title></circle>')
    out.append(f'<text x="{PAD}" y="{H-8}">{d0.strftime("%b %d")}</text><text x="{W-PAD-40}" y="{H-8}">{d1.strftime("%b %d")}</text>')
    out.append(f'<text x="4" y="{y(hi):.1f}">{hi}</text><text x="4" y="{y(lo)+10:.1f}">{lo}</text></svg>')
    return Markup("".join(out))


def stacked_bars_svg(weeks: list[dict]) -> Markup:
    if not weeks:
        return Markup("")
    mx = max(w["total"] for w in weeks) or 1
    bw = min(46, (W - 2 * PAD) / len(weeks) - 8)
    out = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Errors per week">']
    colors = {"content_gap": "#b69cf6", "careless": "#ffd60a", "time_out": "#ff453a"}
    for i, w in enumerate(weeks):
        x0 = PAD + i * (bw + 8)
        yb = H - PAD
        for k, c in colors.items():
            h = (H - 2 * PAD) * w[k] / mx
            yb -= h
            out.append(f'<rect x="{x0:.1f}" y="{yb:.1f}" width="{bw:.1f}" height="{h:.1f}" fill="{c}"><title>{k.replace("_"," ")}: {w[k]}</title></rect>')
        out.append(f'<text x="{x0:.1f}" y="{H-12}">{w["week"][5:]}</text>')
    out.append("</svg>")
    return Markup("".join(out))


def line_svg(values: list[float | None], label: str, color: str = "#30d158") -> Markup:
    pts = [(i, v) for i, v in enumerate(values) if v is not None]
    if len(pts) < 1:
        return Markup("")
    mx = max(v for _, v in pts) or 1
    n = max(1, len(values) - 1)
    x = lambda i: PAD + (W - 2 * PAD) * (i / n)
    y = lambda v: H - PAD - (H - 2 * PAD) * (v / mx)
    out = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="{label}">']
    if len(pts) > 1:
        out.append(f'<polyline fill="none" stroke="{color}" stroke-width="2.5" points="{" ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in pts)}"/>')
    for i, v in pts:
        out.append(f'<circle cx="{x(i):.1f}" cy="{y(v):.1f}" r="4.5" fill="{color}"><title>{v}</title></circle>')
    out.append(f'<text x="4" y="{y(mx)+4:.1f}">{mx:g}</text><text x="4" y="{H-PAD+4}">0</text></svg>')
    return Markup("".join(out))


CAUSE_COLORS = {"concept_gap": "#ff7eb3", "method_choice": "#64d2ff", "misread": "#ffd60a", "slip": "#ff9f0a",
                "time_pressure": "#ff453a", "trap": "#30d158", "unclear": "#86868b"}


def cause_bars_svg(weeks: list[dict]) -> Markup:
    """Misses per week, stacked by cause (Spec 21)."""
    if not weeks:
        return Markup("")
    mx = max(w["total"] for w in weeks) or 1
    bw = min(46, (W - 2 * PAD) / len(weeks) - 8)
    out = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Misses per week by cause">']
    for i, w in enumerate(weeks):
        x0 = PAD + i * (bw + 8)
        yb = H - PAD
        for k, c in CAUSE_COLORS.items():
            h = (H - 2 * PAD) * w.get(k, 0) / mx
            if h:
                yb -= h
                out.append(f'<rect x="{x0:.1f}" y="{yb:.1f}" width="{bw:.1f}" height="{h:.1f}" fill="{c}"><title>{k.replace("_", " ")}: {w[k]}</title></rect>')
        out.append(f'<text x="{x0:.1f}" y="{H-12}">{w["week"][5:]}</text><text x="{x0:.1f}" y="{yb-4:.1f}">{w["total"]}</text>')
    out.append("</svg>")
    return Markup("".join(out))


def position_svg(buckets: list[dict]) -> Markup:
    """Miss rate per third of a set, stacked by cause (Spec 29)."""
    if not any(b["questions"] for b in buckets):
        return Markup("")
    mx = max((b["rate"] or 0) for b in buckets) or 1
    bw = 90
    out = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Miss rate by position in the set">']
    for i, b in enumerate(buckets):
        x0 = PAD + 40 + i * (bw + 70)
        yb = H - PAD
        full = (H - 2 * PAD) * (b["rate"] or 0) / mx
        for k, c in CAUSE_COLORS.items():
            n = b["causes"].get(k, 0)
            h = full * n / b["misses"] if b["misses"] else 0
            if h:
                yb -= h
                out.append(f'<rect x="{x0}" y="{yb:.1f}" width="{bw}" height="{h:.1f}" fill="{c}"><title>{k.replace("_", " ")}: {n}</title></rect>')
        out.append(f'<text x="{x0}" y="{H-12}">{b["label"]}</text><text x="{x0}" y="{yb-4:.1f}">{b["rate"] if b["rate"] is not None else "–"}%</text>')
    out.append("</svg>")
    return Markup("".join(out))
