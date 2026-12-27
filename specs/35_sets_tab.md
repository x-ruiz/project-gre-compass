# Spec 35: Sets Tab with Full Set Breakdown

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `app` · Python 3.11+, FastAPI, Jinja2 |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~8 files · ~330 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `30`, `32`, `33` |
| **Supersedes** | None (Insights "By set" stays) |

---

## 1. Overview & Design

### TL;DR
A new **Sets** tab lists every logged set, including the profile's baseline diagnostic, as cards grouped under headings. Clicking a card opens that set's full breakdown: score, section split, topic distribution, miss positions, causes, each miss's analysis, tips and files.

### Key Design Decisions
- **Groups by what the set is:** Tests and diagnostics, Quant, Verbal, Mixed. Newest first inside each group; empty groups are hidden.
- **Baseline included:** The seeded diagnostic appears with its section tallies; the page says question-level data is missing and points to Log.
- **Reuse the per-set data:** The breakdown builds on the Spec 30 per-set detail and adds section split, scaled scores and distributions.
- **Insights unchanged:** Its "By set" view keeps working and still lists only entered sets.

### Done Looks Like
- `/sets` shows grouped cards with score and a progress bar (`TC-001`, `TC-002`).
- A card opens `/sets/{id}` with the full breakdown (`TC-003`, `TC-004`).
- The baseline diagnostic opens with its sections and a clear missing-data note (`TC-005`).

---

## 2. Scope

### In Scope
- Nav entry, `/sets`, `/sets/{id}`, metrics helpers, templates.

### Out of Scope (Non-Goals)
- Editing sets, new analysis, schema changes, changing Insights.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Sets tab | Browse all work | Cards under group headings, each with date, score, percent bar, miss count |
| `REQ-02` | Group rule | Predictable sections | Type test or diagnostic: Tests and diagnostics; else sections all quant: Quant; all verbal: Verbal; otherwise Mixed |
| `REQ-03` | Full breakdown | See one set fully | Header, section split, topic distribution, position strip, cause distribution, misses, tips, files |
| `REQ-04` | Missing data is explicit | No silent blanks | Note and link to Log when no topics and no misses exist |
| `REQ-05` | Unknown id | No error page | Redirect to `/sets` |

---

## 4. Contract & Blueprint

### 4.1 Interfaces

| Interface | Result |
| :--- | :--- |
| `GET /sets` | Grouped cards |
| `GET /sets/{id}` | Breakdown for that set, or redirect to `/sets` |

### 4.2 Breakdown blocks

| Block | Content |
| :--- | :--- |
| Header tiles | Score, percent, minutes, seconds per question, scaled scores when present |
| Sections | Correct, total, blank and time per section |
| Topics | Per topic: correct/total, accuracy bar, share of the set's questions |
| Causes | Per cause: count and share of misses |
| Misses and tips | As on Insights, plus files |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Read-only:** No writes on either route.
- **Per account:** Uses the signed-in account's data via the connection proxy.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| No sets | Empty-state with link to Log | Page renders |
| Set id unknown | Redirect to `/sets` | No error page |
| Set has no topics or misses | Note explaining what to upload | Section tallies still shown |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Open `/sets` | Entered sets and the baseline listed as cards |
| `TC-002` (`REQ-02`) | Quant set, verbal set, diagnostic | Each under its group heading |
| `TC-003` (`REQ-03`) | Open a set with topics and misses | Topic and cause distributions and misses shown |
| `TC-004` (`REQ-05`) | Open an unknown id | Redirect to `/sets` |
| `TC-005` (`REQ-04`) | Open the baseline | Sections shown plus missing-data note |
