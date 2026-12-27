# Spec 36: Remove Recent Work from Log

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `app` · Python 3.11+, FastAPI, Jinja2 |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~7 files · ~90 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `28`, `35` |
| **Supersedes** | `28 §question PDF controls on Log`, `14 §feed on Log` |

---

## 1. Overview & Design

### TL;DR
The Log page no longer lists recent work, since the Sets tab shows every set. The per-set controls that lived on those cards (delete the set, attach or remove question PDFs) move to the set page.

### Key Design Decisions
- **Controls follow the set:** A "Manage" block on `/sets/{id}` for entered sets; the baseline has none.
- **Same endpoints:** The existing POST routes are reused; a `?back=sets` query makes them return to the Sets pages.
- **Log stays for input:** Upload, hand entry and error forms remain.

### Done Looks Like
- Log shows no recent-work list (`TC-001`).
- A set page can delete the set and manage question PDFs (`TC-002`, `TC-003`).

---

## 2. Scope

### In Scope
- Remove the card and its data feed from Log; add Manage block and redirect option.

### Out of Scope (Non-Goals)
- New routes, schema changes, changes to the Sets cards.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | No recent-work card on Log | Sets tab replaces it | Remove card and feed query |
| `REQ-02` | Manage block on set page | Keep delete and PDF control | Forms posting to existing routes with `?back=sets` |
| `REQ-03` | Return to Sets after manage actions | Stay in context | Delete returns to `/sets`; PDF add or remove returns to `/sets/{id}` |

---

## 4. Contract & Blueprint

### 4.1 Interfaces

| Interface | Result |
| :--- | :--- |
| `POST /log/result/{id}/delete?back=sets` | 303 to `/sets` |
| `POST /log/result/{id}/questions?back=sets` | 303 to `/sets/{id}` |
| `POST /log/result/{id}/questions/{name}/delete?back=sets` | 303 to `/sets/{id}` |

Without `back=sets` the routes behave as before.

---

## 5. Invariants & Failure Modes

### Key Invariants
- **The baseline can never be deleted** (existing 422 rule).
- **`back` accepts only `sets`;** any other value is ignored.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Unknown set id | Existing 404 | No change |
| Baseline set page | No Manage block | Cannot be deleted from the UI |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Open Log | No "Recent work" |
| `TC-002` (`REQ-02`) | Entered set page | "Delete this set" present; baseline page has none |
| `TC-003` (`REQ-03`) | Delete with `?back=sets` | 303 to `/sets` |
