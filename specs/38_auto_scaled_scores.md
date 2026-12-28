# Spec 38: Read Scaled Scores from the Upload

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `app` · Python 3.11+, FastAPI, Jinja2 |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~6 files · ~120 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `37` |
| **Supersedes** | `37 §REQ-02` (prefill is now actively extracted and checked) |

---

## 1. Overview & Design

### TL;DR
When a full test is uploaded, the app reads the official scaled scores from the score report in the upload, or from a score report pasted into the notes, and prefills them in review. If none are found, review says so plainly instead of leaving the fields silently empty.

### Key Design Decisions
- **Two sources:** The model reads the score-report page among the files; a pasted report in the notes is parsed locally as a fallback.
- **Checked, not trusted:** Values outside 130–170 (Writing 0–6 in half steps) are dropped to blank, never saved.
- **Honest about gaps:** Section pages alone carry no scaled scores, so review shows a notice asking for the score-report page.

### Done Looks Like
- A score report in the upload fills the scaled fields (`TC-001`).
- A pasted report in the notes fills them when the model found none (`TC-002`).
- Invalid values are blank (`TC-003`) and a missing report shows a notice (`TC-004`).

---

## 2. Scope

### In Scope
- Prompt wording, post-analysis sanitizing and fallback, review notice, upload hint.

### Out of Scope (Non-Goals)
- Estimating scores from accuracy (Spec 22), automatic saving without review.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Extract from score report | No retyping | Prompt names the report layout: Verbal Reasoning, Quantitative Reasoning, Analytical Writing |
| `REQ-02` | Notes fallback | Pasted text works | `parse_report` on the notes fills blanks |
| `REQ-03` | Sanitize | Trustworthy trend | Out-of-range values cleared |
| `REQ-04` | Missing-report notice | No silent gap | Review text when a full test has no scores |
| `REQ-05` | Upload hint | Prevent the gap | Step 1 asks for the score-report page |

---

## 4. Contract & Blueprint

### 4.1 Rules

| Rule | Value |
| :--- | :--- |
| Quant, Verbal | whole numbers 130–170 |
| Writing | 0–6 in 0.5 steps |
| Precedence | Model value, else notes value, else blank |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Nothing is saved without review.**
- **Scores are only ever read, never computed.**

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Model returns 15 for Quant | Field left blank | Draft still reviewable |
| No score report anywhere | Notice shown | Scores can be added on the set page |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Model returns valid scaled scores | Review inputs prefilled |
| `TC-002` (`REQ-02`) | Notes contain a pasted report, model found none | Inputs prefilled from notes |
| `TC-003` (`REQ-03`) | Model returns Quant 15 | Input blank |
| `TC-004` (`REQ-04`) | Test sections, no scores | Notice shown |
