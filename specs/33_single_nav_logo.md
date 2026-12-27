# Spec 33: Single Navigation Bar and Logo

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `app` · Jinja2 templates, static CSS and SVG |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~5 files · ~80 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `32` |
| **Supersedes** | `32 §4.1` (Global bar and Local bar rows) |

---

## 1. Overview & Design

### TL;DR
Replace the two stacked bars with one sticky translucent bar in the former local-bar style: a compass logo and "GRE Compass" on the left, the page links and account on the right. The page title is no longer repeated there because the hero already shows it.

### Key Design Decisions
- **One bar:** Brand left, links right, account at the far right, sticky at the top.
- **Logo is a static SVG:** `app/static/logo.svg`, also used as the favicon; no external assets.
- **Active page:** Marked in the links by weight and full-white text.

### Done Looks Like
- Every page has exactly one navigation bar (`TC-001`).
- The brand shows the logo and "GRE Compass" and links home (`TC-002`).
- The logo and favicon are served publicly, also on the sign-in page (`TC-003`).

---

## 2. Scope

### In Scope
- `base.html` bar, `login.html` favicon, `style.css`, `logo.svg`.

### Out of Scope (Non-Goals)
- Footer, hero, tiles, routes and behavior.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | One sticky bar | Remove duplication | Former local-bar styling, 52 px high |
| `REQ-02` | Branded left side | Identity | Logo image plus "GRE Compass" text linking to the dashboard |
| `REQ-03` | Links and account right | Wayfinding | Seven page links, sign-out when signed in; wraps or scrolls on phones |
| `REQ-04` | Logo asset | Identity | Compass SVG served from `/static`, set as favicon |

---

## 4. Contract & Blueprint

### 4.1 Interfaces

| Interface | Result |
| :--- | :--- |
| `GET /static/logo.svg` | Public SVG, no sign-in needed |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **No behavior change:** Routes and forms stay.
- **Print hides the bar.**

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Logo fails to load | Text "GRE Compass" still shows | Brand readable |
| Narrow screen | Links scroll horizontally inside the bar | No page overflow |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Open any page | One bar only |
| `TC-002` (`REQ-02`) | Open dashboard | Logo and brand text link home |
| `TC-003` (`REQ-04`) | Request `/static/logo.svg` signed out | 200 |
| `TC-004` (`REQ-03`) | `uv run pytest` | All tests pass |
