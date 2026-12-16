# Spec 11: Time-Boxed Plan

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+ |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~6 files · ~420 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `05`, `07`, `09` |
| **Supersedes** | `09 §4.1` |

---

## 1. Overview & Design

### TL;DR
Plans overpacked days because the model chose question counts without knowing their cost in minutes. This spec makes every block a time box: the model picks a block type and minutes, and code derives the question count from a cost table, adds the error-review and logging blocks itself, and rejects any day whose blocks do not add up to the day's minutes.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Day["Day from code\nkind · minutes"] ==>|"focus minutes"| Model["Model writes\nfocus blocks"]
    Model ==>|"type · minutes · done when"| Check["Time check\nsum must match"]
    Check ==>|"expand"| Full["Full day\nfocus + error review + log"]
    Cost[("Cost table\nmin per question")] -.-> Full
    class Check,Full core
    class Cost store
    class Day,Model external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Minutes first, counts derived:** The model cannot over-schedule because it never chooses question counts.
- **Fixed session shape:** Every study day ends with error review and logging, since review is where the learning happens.
- **Code adds the review blocks:** Fewer model tokens and the shape cannot drift.

### Done Looks Like
- Every generated day's blocks sum to its minutes, with measurable finish lines (`TC-001`–`TC-008`).

---

## 2. Scope

### In Scope
- Block types with a minutes-per-question cost table.
- Focus-minute budgets per day kind and code-added review and log blocks.
- Validation of block sums, types, and finish lines for plans and coaching proposals.

### Out of Scope (Non-Goals)
- Learning the user's real pace (a later spec).
- A resource catalog.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Blocks carry a type and minutes | Time is the real constraint | Model returns type, minutes, resource, done-when per focus block |
| `REQ-02` | Derive question counts and timing in code | Prevent overpacking | Cost table in §4.1 |
| `REQ-03` | Budget focus minutes per day kind | Leave room for review | §4.2 |
| `REQ-04` | Code appends error review and log blocks | Protect review time | Fixed text and minutes in §4.2 |
| `REQ-05` | Reject days whose blocks do not sum correctly | Fits in the hour | Check focus sum equals the focus budget; one retry |
| `REQ-06` | Require measurable finish lines | Clear done criteria | Non-empty done-when containing a number |
| `REQ-07` | Coaching proposals use the same rules | One standard | Proposals give focus blocks; code expands them |

---

## 4. Contract & Blueprint

### 4.1 Block Types and Cost

| Type | Minutes per question | Timed |
| :--- | :--- | :--- |
| `timed_quant` | 1.75 | yes |
| `untimed_quant` | 3.5 (includes checking) | no |
| `verbal_set` | 1.25 | yes |
| `reading` | 7 per passage | yes |
| `drill` | 1.5 (pacing drill) | yes |
| `mini_check` | 1.75 (one section) | yes |
| `full_test` | no count | yes |
| `review` | no count (concept reading) | no |

### 4.2 Day Budgets

| Day kind | Focus minutes (model) | Added by code |
| :--- | :--- | :--- |
| `study` | 40 | error review 15, log 5 |
| `check` | 25, must include a `mini_check` | error review 30, log 5 |
| `practice_test` | 135, must be a `full_test` | error review 60, log 5 |
| `taper` | 30 | none |

### 4.3 Stored Block Fields

| Field | Meaning |
| :--- | :--- |
| `topic`, `resource`, `type` | What, from where, which type |
| `minutes` | Time box |
| `count`, `timed` | Derived from type and minutes |
| `done_when` | Finish line with a number |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Sums match:** Stored block minutes equal the day's minutes on study, check, and practice days.
- **No model counts:** Question counts never come from model text.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Focus blocks do not sum to the budget | Retry once with the violation, then job error | Previous plan intact |
| Wrong type for the day (no mini-check on a check day) | Same | Same |
| Finish line has no number | Same | Same |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-05`) | Study day with 30 focus minutes instead of 40 | Rejected with the sum violation |
| `TC-002` (`REQ-02`) | 35-minute `timed_quant` block | Count 20 and timed true, derived by code |
| `TC-003` (`REQ-04`) | Expand a study day | Focus, then error review 15, then log 5; total 60 |
| `TC-004` (`REQ-03`) | Expand check and practice days | Totals 60 and 200; required types enforced |
| `TC-005` (`REQ-03`) | Taper day | Focus only, no added blocks |
| `TC-006` (`REQ-06`) | Finish line without a number | Rejected |
| `TC-007` (`REQ-05`) | Overflow once, then fixed | One retry then stored |
| `TC-008` (`REQ-07`) | Coaching proposal | Expanded days validate under the same rules |
