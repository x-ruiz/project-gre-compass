# Spec 03: Progress Dashboard

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, FastAPI, Jinja2, server-rendered SVG |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~8 files · ~600 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `01`, `02` |

---

## 1. Overview & Design

### TL;DR
The home screen must answer "am I improving?" in five seconds. This spec turns logged results, errors, and sessions into a morale-first dashboard: score trajectory against the target band, topic strengths, error and pacing trends, a streak calendar, and days remaining.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Db[("SQLite\nresults · errors · sessions")] ==>|"queries"| M["Metrics module\npure functions"]
    M ==>|"view model"| Page["Dashboard\nserver-rendered SVG"]
    Page -->|"HTML"| User(["Browser"])
    class M,Page core
    class Db store
    class User external

    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Server-rendered SVG charts:** No JavaScript chart dependency, so the app stays local and offline.
- **Metrics are pure functions:** Easy to test against fixed fixtures.
- **Estimated score from accuracy:** Mini-checks have no scaled score, so a labeled estimate keeps the trajectory populated.

### Done Looks Like
['Dashboard renders for a fresh seeded profile and a populated one (`TC-001`–`TC-009`).', 'Tests pass with `uv run pytest`.']

---

## 2. Scope

### In Scope
- Best scores with trend arrows vs last week and vs baseline.
- Trajectory chart vs the target band to test day.
- Accuracy by topic with trend.
- Weekly error-type and pacing charts.
- Streak calendar and days remaining.

### Out of Scope (Non-Goals)
- Trophies, XP, and celebration (later spec).
- Plan and schedule display (later specs).
- Editing data from the dashboard.

---

## 3. Functional Requirements

### Scores

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Best Quant and Verbal with arrows | Immediate progress read | Latest scaled or estimated score vs 7 days ago and vs baseline |
| `REQ-02` | Trajectory chart vs target band | Shows if the pace reaches the target | Baseline to target-low line plus band, scores plotted by date |

### Diagnostics

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-03` | Accuracy by topic with trend | Directs study time | Per focus topic: correct/total, recent vs earlier; weakest flagged |
| `REQ-04` | Weekly error breakdown | Separates content gaps from carelessness | Counts and percentages by type per week |
| `REQ-05` | Pacing metrics | Unanswered to zero is a stated goal | Unanswered per section over time, average seconds per question, finish buffer |
| `REQ-06` | Accuracy on attempted questions | Shows skill vs speed | Correct / (total - unanswered) per section |

### Consistency

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-07` | Streak calendar and current streak | Habit visibility | Days with a completed session; consecutive run to today |
| `REQ-08` | Days remaining and weekly sessions done vs planned | Urgency and adherence | Test date minus today; planned is 7 until a plan exists |

---

## 4. Contract & Blueprint

### 4.1 Endpoints

| Endpoint | Auth | Idempotency | Errors |
| :--- | :--- | :--- | :--- |
| `GET /` | none (loopback) | safe | redirects to profile import when no profile |

### 4.2 Metric Definitions

| Metric | Definition |
| :--- | :--- |
| Estimated score | 130 + 40 × (correct ÷ total), labeled "est." when no scaled score was entered |
| Trajectory line | Straight line from baseline score to the target-low score at test date |
| Target band | Target low to high shown as a shaded range |
| Trend arrow | Up, flat, or down if the change is ≥ 1 point, within 1 point, or ≤ -1 point |
| Topic accuracy | Sum correct ÷ sum total over sections of results with that focus topic |
| Finish buffer | Section time limit minus seconds used; limits are 21 min (12 questions) and 26 min (15 questions) for quant |
| Streak | Consecutive calendar days ending today (or yesterday) with a completed session |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Read-only:** The dashboard never mutates data.
- **Empty-safe:** Every panel renders a helpful empty state with no data.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| No results beyond baseline | Panels show baseline and an empty-state prompt to log | No errors |
| Topic with no data | Listed as "no data yet", not 0% | Honest display |
| Division by zero in any rate | Treated as no data | No exception |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Baseline only | Best Q=160 V=156; arrows show flat |
| `TC-002` (`REQ-01`) | Add practice test Q=162 | Best Q=162; arrow up vs baseline |
| `TC-003` (`REQ-02`) | Seeded profile | Trajectory and band data points correct for the dates |
| `TC-004` (`REQ-03`) | Geometry set 8/10 | Geometry accuracy 80%; weakest flagged correctly |
| `TC-005` (`REQ-04`) | Mixed errors in one week | Counts and percentages match the log |
| `TC-006` (`REQ-05`) | Baseline with 2 unanswered | Unanswered series starts at 2; buffer computed |
| `TC-007` (`REQ-07`) | Sessions on 3 consecutive days | Streak is 3 |
| `TC-008` (`REQ-08`) | Test date in 30 days | Shows 30 days remaining |
| `TC-009` (`REQ-02`) | Fresh install | Empty states render with no exception |
