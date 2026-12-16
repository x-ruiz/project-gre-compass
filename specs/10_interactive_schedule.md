# Spec 10: Interactive Schedule

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Jinja2, vanilla JavaScript, CSS |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~5 files · ~380 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `06`, `09` |
| **Supersedes** | `06 §4.2` |

---

## 1. Overview & Design

### TL;DR
The text-heavy week list made it hard to see what to do today. This spec replaces it with a month calendar and a day panel of modular action cards, each showing the task, the resource, and a "done when" checklist, so the next action and its finish line are clear at a glance.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Plan[("Active plan\n+ sessions")] ==>|"embedded JSON"| Page["Schedule page"]
    Page --> Cal["Month calendar\nstatus per day"]
    Cal -->|"select day"| Panel["Day panel\naction cards"]
    Panel -->|"mark done / undo"| Server["POST routes\nredirect to same day"]
    Server ==> Plan
    class Page,Cal,Panel core
    class Plan store
    class Server external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Data embedded once, rendered in the browser:** Switching days and months needs no round trip.
- **Checklist progress stays in the browser:** Block ticks are a per-viewer convenience; only day completion is stored on the server.
- **Cards over prose:** Each block is a card with chips and a finish line instead of a sentence.

### Done Looks Like
- The calendar shows each day's kind and status, and selecting a day shows its cards (`TC-001`–`TC-007`).

---

## 2. Scope

### In Scope
- Month calendar with status, today, and milestone markers.
- Today hero card and day panel with modular block cards and a done-when checklist.
- Mark done and undo that return to the selected day.
- Collapsed plan notes (assumptions, milestones, retake plan).

### Out of Scope (Non-Goals)
- Editing the plan, drag and drop, or server-stored checklist ticks.
- Calendar export.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Month calendar with prev and next | See the whole prep at once | Grid built from embedded plan data; months limited to the plan range |
| `REQ-02` | Per-day kind and status | Know what each day is without reading | Colored kind badge, done check, missed and today markers |
| `REQ-03` | Today hero card | The next action is obvious | Shows today's cards first, with a one-click done |
| `REQ-04` | Block cards with done-when checklist | Clear actions and finish line | Topic, resource, count and timing chips, checkbox for the criterion |
| `REQ-05` | Select any day | Plan ahead or review | Click a cell or use `?d=YYYY-MM-DD` |
| `REQ-06` | Mark done and undo keep the selected day | No context loss | Redirect back with the date |
| `REQ-07` | Milestones and week theme visible | Know what the week is for | Marker on the milestone date; theme and check band in the panel header |
| `REQ-08` | Plan notes collapsed | Less text by default | Native details element |

---

## 4. Contract & Blueprint

### 4.1 Page Data

| Field | Meaning |
| :--- | :--- |
| `days[date]` | kind, minutes, status, blocks, week theme, check band |
| `milestones[date]` | Rule text for a marker |
| `today`, `selected` | Highlighted and opened dates |

### 4.2 Endpoints

| Endpoint | Auth | Idempotency | Errors |
| :--- | :--- | :--- | :--- |
| `GET /schedule` | none (loopback) | safe | none; optional `d` query selects a day |
| `POST /schedule/day/{date}/done` | none | idempotent | `404` not in plan; redirects to `/schedule?d=` |
| `POST /schedule/day/{date}/undo` | none | idempotent | `404` not in plan; redirects to `/schedule?d=` |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Server owns completion:** Done state always comes from stored sessions, never from the checklist.
- **Escaped data:** Plan text is embedded as JSON and rendered as text, never as markup.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| No plan | Empty state with the generate action | No error |
| Selected date not in plan | Falls back to today or the first plan day | No error |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`, `REQ-02`) | Open the page with a plan | Embedded data lists every plan day with kind and status |
| `TC-002` (`REQ-03`) | Plan contains today | Today is marked and the hero card container is present |
| `TC-003` (`REQ-04`) | Inspect a study day | Blocks carry topic, resource, count, timed flag, and done-when |
| `TC-004` (`REQ-05`) | Request `?d=` a future day | That date is the selected one |
| `TC-005` (`REQ-06`) | Mark done | Redirect target keeps the date; day status becomes done |
| `TC-006` (`REQ-07`) | Plan with milestones | Milestone dates and week themes are in the data |
| `TC-007` (`REQ-08`) | Open the page | Assumptions and retake plan are inside a collapsed details element |
