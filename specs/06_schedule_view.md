# Spec 06: Schedule View

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, FastAPI, Jinja2 |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~6 files · ~420 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `01`, `02`, `03`, `05` |

---

## 1. Overview & Design

### TL;DR
A plan is only useful when it shows today's task. This spec renders the active plan as a week-by-week schedule with a today card, lets the learner mark days done, and feeds planned-versus-completed into the dashboard.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Plan[("Active plan")] ==>|"read"| View["Schedule view\nweeks · today card"]
    View -->|"mark done"| Db[("study_session")]
    Db -->|"planned vs done"| Dash["Dashboard consistency"]
    class View core
    class Plan,Db store
    class Dash external

    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Plan is read-only here:** Completion writes sessions, never the plan.
- **Today first:** The home page links to the day's blocks so a session starts in one click.

### Done Looks Like
['Plan renders and completion updates the dashboard (`TC-001`–`TC-006`).', 'Tests pass with `uv run pytest`.']

---

## 2. Scope

### In Scope
- Week list and day cards with blocks.
- Today card with blocks and a Done button.
- Mark done and undo creates or clears the session.
- Planned minutes feed weekly consistency.

### Out of Scope (Non-Goals)
- Editing the plan by hand.
- Plan generation and adjustment.

---

## 3. Functional Requirements

### Display

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Week-by-week schedule from the active plan | Plan visibility | Weeks, day cards, block details |
| `REQ-02` | Today card | One-click start | Highlights today's blocks and kind |
| `REQ-03` | Empty state with generate prompt | Self-explanatory first run | Links to plan generation when no plan |

### Completion

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-04` | Mark a day done or undo | Streak and XP inputs | Upserts the day's session with planned minutes |
| `REQ-05` | Planned vs done in consistency | Honest adherence | Planned counts come from the plan days |

---

## 4. Contract & Blueprint

### 4.1 Endpoints

| Endpoint | Auth | Idempotency | Errors |
| :--- | :--- | :--- | :--- |
| `GET /schedule` | none (loopback) | safe | none |
| `POST /schedule/day/{date}/done` | none | idempotent | `404` if date not in plan |
| `POST /schedule/day/{date}/undo` | none | idempotent | `404` if date not in plan |

### 4.2 Day Card Content

| Element | Source |
| :--- | :--- |
| Kind badge | `days[].kind` |
| Blocks | topic, resource, count, timed, done criterion |
| Status | done, missed (past and not done), upcoming |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Idempotent completion:** Marking done twice leaves one session row.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| No active plan | Empty state with generate link | No error |
| Date outside the plan | `404` | No session written |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Active plan loaded | All weeks and days render |
| `TC-002` (`REQ-02`) | Today in plan | Today card shows its blocks |
| `TC-003` (`REQ-03`) | No plan | Empty state with link |
| `TC-004` (`REQ-04`) | Mark done twice | One session row |
| `TC-005` (`REQ-04`) | Undo | Session cleared |
| `TC-006` (`REQ-05`) | 3 planned days, 2 done | Consistency shows 2 of 3 |
