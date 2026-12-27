# Spec 32: Apple Mac-Page Layout

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `app` · Jinja2 templates, static CSS |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~10 files · ~350 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `31` |
| **Supersedes** | `31 §2` (layout was out of scope there; colors and tokens stay) |

---

## 1. Overview & Design

### TL;DR
Re-lay every page after apple.com/mac: a slim global bar, a sticky local bar with the page title and its actions, a large centered hero headline, a black canvas with a raised gray footer band, big rounded product-style tiles with oversized numbers, "Learn more ›" text links, and a multi-column footer. Behavior and data stay the same.

### Key Design Decisions
- **Page anatomy:** Global bar, local bar, hero, bands, footer, shared by all pages through `base.html`.
- **Hero per page:** The existing page title and subtitle become the centered hero; the dashboard hero adds the days-to-test count and one call to action.
- **Tiles, not boxes:** Cards become tiles with a small eyebrow label, a large figure or headline, and a text link.
- **Black canvas, gray footer band:** Content is centered at 1024 px on black; the footer is a full-width raised gray band.
- **Still local and light:** No external fonts, images or scripts; SF system stack only.

### Done Looks Like
- Every page shows global bar, local bar, centered hero, tiles and footer (`TC-001`, `TC-002`).
- Dashboard leads with the big test countdown and tiles (`TC-003`).
- No horizontal scroll at 390 px (`TC-004`); tests pass (`TC-005`).

---

## 2. Scope

### In Scope
- `base.html` structure (bars, footer), `style.css`, dashboard layout, hero treatment on all pages.

### Out of Scope (Non-Goals)
- Product photography, light mode, animation on scroll, route or data changes.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Global and local bars | Apple wayfinding | 44 px blurred global bar; sticky local bar with page title and page links |
| `REQ-02` | Centered hero | Apple first impression | Headline up to 64 px, 600 weight, subtitle 24 px muted, CTA pill plus text link |
| `REQ-03` | Tiles | Apple rhythm | 28 px radius tiles on black, eyebrow plus large figure, "Learn more ›" links |
| `REQ-04` | Footer | Apple closure | Multi-column links, fine print, copyright |
| `REQ-05` | Responsive | Phone use | Tiles stack, bars wrap, no horizontal scroll |

---

## 4. Contract & Blueprint

### 4.1 Page anatomy

| Layer | Behavior |
| :--- | :--- |
| Global bar | Brand, section links, account on the right |
| Local bar | Page title left, page actions right; appears sticky under the global bar |
| Hero | Centered headline, subtitle, optional actions |
| Content | Tiles centered at 1024 px |
| Footer | Link columns and fine print |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **No behavior change:** Routes, forms, field names and test hooks stay.
- **No external assets.**

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| No backdrop blur support | Solid dark bars | Readable |
| Very long page title | Wraps in hero | No overflow |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Open any page | Both bars present, local bar sticks |
| `TC-002` (`REQ-02`, `REQ-04`) | Open any page | Centered hero and footer present |
| `TC-003` (`REQ-03`) | Open dashboard | Countdown hero and stat tiles |
| `TC-004` (`REQ-05`) | 390 px viewport | No horizontal scroll |
| `TC-005` (`REQ-01`) | `uv run pytest` | All tests pass |
