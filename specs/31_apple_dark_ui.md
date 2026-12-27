# Spec 31: Apple-Style Dark UI

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `app` · Jinja2 templates, static CSS |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~12 files · ~300 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `01`, `03`, `30` |
| **Supersedes** | Visual styling only; no earlier behavior changes |

---

## 1. Overview & Design

### TL;DR
Restyle every page to look like Apple's dark-mode web pages: true black canvas, SF system typography with large tight headings, a translucent blurred top bar, soft rounded surfaces, pill buttons, and a single blue accent. No routes, data, or behavior change.

### Key Design Decisions
- **One stylesheet, tokens first:** All colors, radii and type sizes are CSS variables in `app/static/style.css`; templates keep their existing class names.
- **System fonts only:** `-apple-system`, SF Pro stack with fallbacks; no web fonts or external requests (the app is local-first).
- **Blue accent replaces purple:** Charts and cause colors move to the same palette so inline SVG matches the page.
- **Responsive and accessible:** Works down to phone width; focus rings stay visible; `prefers-reduced-motion` disables animations.

### Done Looks Like
- Every page renders with the new theme and no horizontal scroll at 390 px width (`TC-001`, `TC-002`).
- Charts and cause colors use the new palette (`TC-003`).
- All existing tests pass (`TC-004`).

---

## 2. Scope

### In Scope
- Rewrite `style.css`; adjust `base.html`, `login.html` and inline styles that hard-code old colors.
- Update chart and cause colors in `charts.py`.

### Out of Scope (Non-Goals)
- Light mode, theme toggle, new pages, new JavaScript dependencies, layout or copy changes beyond the nav and headings.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Dark Apple theme tokens | One consistent look | Black background, near-white text, gray secondary, blue accent, red/green/amber status |
| `REQ-02` | Translucent sticky nav | Apple signature | Blurred dark bar, small centered-feel links, active state |
| `REQ-03` | Surfaces and controls | Consistent components | Rounded cards, pill buttons, filled inputs with blue focus ring |
| `REQ-04` | Charts match | No purple left behind | SVG strokes, fills and cause colors use the new palette |
| `REQ-05` | Mobile and motion | Usable anywhere | Fluid type, wrapped nav, reduced-motion respected |

---

## 4. Contract & Blueprint

### 4.1 Design tokens

| Token | Value |
| :--- | :--- |
| Background / surface / raised | `#000000` / `#1c1c1e` / `#2c2c2e` |
| Text / secondary | `#f5f5f7` / `#86868b` |
| Accent | `#2997ff` (links), `#0071e3` (buttons) |
| Status | green `#30d158`, amber `#ffd60a`, red `#ff453a` |
| Radii | cards 18 px, controls 12 px, pills 980 px |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **No behavior change:** Routes, forms, field names and class hooks used by tests stay as they are.
- **No external assets:** Styling loads only from `/static/style.css`.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Browser lacks backdrop blur | Nav falls back to a solid dark bar | Still readable |
| SF fonts missing | Falls back to system sans | Layout holds |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Open every page | Black canvas, tokens applied, no purple |
| `TC-002` (`REQ-05`) | 390 px viewport | No horizontal scroll, nav wraps |
| `TC-003` (`REQ-04`) | Dashboard charts | Blue trajectory, matching cause colors |
| `TC-004` (`REQ-01`) | `uv run pytest` | All tests pass |
| `TC-005` (`REQ-03`) | Focus an input | Visible blue ring |
