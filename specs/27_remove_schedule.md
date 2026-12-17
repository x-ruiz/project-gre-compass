# Spec 27: Remove the Schedule

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `app` · Python 3.11+, FastAPI |
| **Archetype / Tier** | HTTP Service · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~15 files · ~350 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `20`, `21`, `22`, `26` |
| **Supersedes** | `05`, `06`, `08`, `09`, `10`, `11`, `12` (plan and schedule); `07 §4` (proposed next days and accept) |

---

## 1. Overview & Design

### TL;DR
The generated plan and calendar were not reliable enough to follow, so they are removed. The app keeps the analysis: uploads, per-miss causes, the study guide, the dashboard and a coach review that reports and recommends without proposing a schedule. A better scheduling approach will be specified separately.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Up(["Upload"]) ==> An["Analysis\ncauses · topics · tips"]
    An ==> Db[("Results · guide")]
    Db ==> Da["Dashboard"]
    Db ==> Co["Coach review\nanalysis only"]
    Db ==> Gd["Guide"]
    class An core
    class Db store
    class Up,Da,Co,Gd external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Remove, don't hide:** Routes, templates, planner code and their tests are deleted so nothing half-works.
- **Data kept:** Existing plan and session tables stay in the database untouched; nothing is migrated or dropped.
- **Studied days from logged work:** Streaks and the weekly count treat any day with logged work or a recorded session as studied.
- **Coach keeps its analysis:** The review still reports what improved, regressed, recommended changes, a verdict and a question, but no longer proposes days or an accept step.

### Done Looks Like
- No schedule or plan anywhere in the app, and everything else works (`TC-001`–`TC-005`).

---

## 2. Scope

### In Scope
- Remove schedule and plan routes, pages, planner and plan storage code, and the Today card.
- Make the coach review analysis-only and drop its plan dependency.
- Count studied days from logged work.

### Out of Scope (Non-Goals)
- Dropping tables or deleting stored plans.
- A replacement scheduler.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | No schedule or plan features | Not reliable yet | Routes, templates, nav item and code removed |
| `REQ-02` | Dashboard without the plan | Keep the analysis | Today card removed; the week card counts studied days of 7 |
| `REQ-03` | Analysis-only coach review | Keep the useful part | No next days, no accept route, works without a plan |
| `REQ-04` | Streaks from logged work | Streaks need a source | Any logged result or completed session marks a day |
| `REQ-05` | Data preserved | Reversible | No migration; tables untouched |

---

## 4. Contract & Blueprint

### 4.1 Removed Routes

| Route | Replacement |
| :--- | :--- |
| `/schedule`, `/plan/*`, `/schedule/day/*` | None |
| `POST /coach/{id}/accept` | None |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **No stored data is deleted by this change.**

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Old bookmark to `/schedule` | 404 | Nothing else affected |
| Coach review without a profile | 409 message | Nothing stored |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Open `/schedule` and the nav | 404 and no Schedule link |
| `TC-002` (`REQ-02`) | Open the dashboard | No Today card; shows days studied out of 7 |
| `TC-003` (`REQ-03`) | Run the coach review with no plan | Report stored; no next days or accept control |
| `TC-004` (`REQ-04`) | Log a set today | Today counts as a studied day |
| `TC-005` (`REQ-05`) | Existing database with plan rows | App starts and the rows remain |
