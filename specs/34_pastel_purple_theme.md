# Spec 34: Pastel Purple Accent

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `app` · static CSS, SVG, chart colors |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~7 files · ~40 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `31`, `33` |
| **Supersedes** | `31 §4.1` (accent tokens) |

---

## 1. Overview & Design

### TL;DR
The accent color moves from Apple blue to a pastel purple everywhere it appears: links, buttons, focus rings, progress bars, charts, confetti and the logo. Layout and the black canvas stay.

### Key Design Decisions
- **Pastel needs dark text:** Filled buttons use a deep violet label for contrast on the light purple.
- **One accent family:** Links `#c4b0ff`, buttons `#b69cf6`, chart line `#b69cf6`.
- **Cause colors stay distinct:** The "concept gap" cause moves to pink so it does not blend with the accent.

### Done Looks Like
- No blue accent remains in styles, charts or the logo (`TC-001`, `TC-002`).
- Button labels stay readable (`TC-003`); tests pass (`TC-004`).

---

## 2. Scope

### In Scope
- Accent tokens, focus and shadow tints, chart and logo colors, confetti.

### Out of Scope (Non-Goals)
- Layout, black background, status colors (green, amber, red).

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Purple accent tokens | One theme | Update `--accent`, `--accent2`, add `--on-accent` |
| `REQ-02` | Purple charts and logo | Consistency | Trajectory chart, cause colors, SVG gradient |
| `REQ-03` | Readable buttons | Accessibility | Dark label on pastel fill |

---

## 4. Contract & Blueprint

### 4.1 Tokens

| Token | Value |
| :--- | :--- |
| `--accent` | `#c4b0ff` |
| `--accent2` | `#b69cf6` |
| `--on-accent` | `#1b1230` |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **No behavior change.**

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Cached old stylesheet | Versioned link `?v=34` forces reload | New theme shows |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Open any page | Links, buttons, focus ring purple |
| `TC-002` (`REQ-02`) | Dashboard chart and logo | Purple |
| `TC-003` (`REQ-03`) | Primary button | Dark label, readable |
| `TC-004` (`REQ-01`) | `uv run pytest` | All tests pass |
