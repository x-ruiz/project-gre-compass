# Spec 07: Weekly AI Coaching

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, Anthropic SDK, FastAPI |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~6 files · ~450 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `01`, `02`, `03`, `05`, `06` |

---

## 1. Overview & Design

### TL;DR
The plan must respond to results. This spec adds a weekly review: the app summarizes the week's data, asks the model to interpret trends and propose next week's changes tied to numbers, and lets the learner accept the changes. It also prompts for fresh numbers whenever data goes stale.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Db[("SQLite\nresults · errors · sessions")] ==>|"weekly snapshot"| Gen["Coach\nuser API key"]
    Gen ==>|"report + next week"| Val["Validator\nsame plan rules"]
    Val ==>|"stored report"| R[("coach_report")]
    R -->|"accept"| Plan[("Active plan")]
    Gen -.->|"HTTPS"| Api(["Claude API"])
    class Gen,Val core
    class Db,R,Plan store
    class Api external

    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Numbers in, numbers out:** The model receives computed metrics, and every proposed change must cite one.
- **Propose, then accept:** The plan only changes after the learner accepts.
- **Stale-data nudge:** A banner asks for scores when no result was logged in 5 days.

### Done Looks Like
['A report is generated, stored, and acceptable (`TC-001`–`TC-007`).', 'Tests pass offline with `uv run pytest`.']

---

## 2. Scope

### In Scope
- Weekly snapshot from metrics.
- Report with improved, regressed, changes, and verdict.
- Next-week day proposals validated like plans.
- Accept applies the proposal to the active plan.
- Stale-data banner on the dashboard.

### Out of Scope (Non-Goals)
- Autonomous plan edits without acceptance.
- Chat interface.
- Predicting scores with models beyond the verdict rules.

---

## 3. Functional Requirements

### Report

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Build a weekly snapshot | Grounds coaching in data | Metrics for the last 7 days plus the next 7 planned days |
| `REQ-02` | Generate report and proposal | Honest, actionable coaching | Streaming Claude call returning the §4.1 schema |
| `REQ-03` | Verdict on target pace | Realistic expectations | One of on track for 163+, on track for 160-162, or consider the retake path |

### Apply

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-04` | Validate and store the report | No broken proposals | Same day rules as plan validation; `coach_report` row |
| `REQ-05` | Accept applies proposed days | Plan stays current | Replaces the next 7 days in the active plan |

### Prompts

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-06` | Stale-data banner | Keeps numbers flowing | Shown on the dashboard when no result in 5 days |

---

## 4. Contract & Blueprint

### 4.1 Report Schema

| Field | Type | Meaning |
| :--- | :--- | :--- |
| `improved`, `regressed` | list of text | Each item cites a metric value |
| `changes` | list | Plan change with the number that justifies it |
| `verdict` | enum | `on_track_163`, `on_track_160_162`, `consider_retake` |
| `ask` | text | Request for the next numbers to log |
| `next_days` | list of plan days | Seven proposed days using the plan day schema |

### 4.2 Endpoints

| Endpoint | Auth | Idempotency | Errors |
| :--- | :--- | :--- | :--- |
| `POST /coach/weekly` | none (loopback) | not idempotent | `503` no key; `502` model failure; `409` no plan |
| `GET /coach` | none | safe | none |
| `POST /coach/{id}/accept` | none | idempotent | `404`; `409` if already superseded |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Accept-gated:** Reports never alter the plan by themselves.
- **Citations required:** A change with no number fails validation.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| No API key | `503` naming the variable | Nothing stored |
| Proposal invalid twice | `502` with violations | Plan unchanged |
| Accept after a newer plan | `409` | Plan unchanged |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`, `REQ-02`) | Fake client valid report | Report stored |
| `TC-002` (`REQ-04`) | Change without a number | Rejected by validation |
| `TC-003` (`REQ-05`) | Accept a report | Next 7 days replaced in the plan |
| `TC-004` (`REQ-05`) | Accept twice | Idempotent; plan unchanged on second |
| `TC-005` (`REQ-06`) | No result in 6 days | Banner shown |
| `TC-006` (`REQ-06`) | Result today | Banner hidden |
| `TC-007` (`REQ-03`) | Report verdict | One of the three allowed values |
