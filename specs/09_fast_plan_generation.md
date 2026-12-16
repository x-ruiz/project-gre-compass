# Spec 09: Fast Plan Generation

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, Anthropic SDK |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~6 files · ~350 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `05`, `08` |
| **Supersedes** | `05 §3`, `08 §3`, `08 §4.2` |

---

## 1. Overview & Design

### TL;DR
One call that writes every day of a 7-week plan streams thousands of tokens and takes minutes. This spec has the code build the calendar (dates, kinds, minutes) and asks the model only for what needs judgment: a small outline, then each week's session blocks, with weeks generated in parallel.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Prof[("Profile")] ==>|"1 call"| Out["Outline\nthemes · tests · milestones"]
    Out ==>|"calendar from code"| Cal["Day specs\nkind · minutes"]
    Cal ==>|"N parallel calls"| Wk["Week blocks\n1-2 per day"]
    Wk ==>|"assemble + validate"| Plan[("Active plan")]
    class Out,Cal,Wk core
    class Prof,Plan store
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
```

### Key Design Decisions
- **Code owns the calendar:** Dates, kinds, and minutes are deterministic, so the model cannot violate the 60-minute and practice-test rules.
- **Two stages, parallel weeks:** Wall-clock time becomes outline plus the slowest week, not the sum of all days.
- **Same stored plan:** The plan schema from Spec 05 is unchanged, so schedule, dashboard, and coaching are untouched.

### Done Looks Like
- A plan generates in a few short calls and validates (`TC-001`–`TC-007`).

---

## 2. Scope

### In Scope
- Outline call, calendar builder, and parallel per-week calls with one corrective retry each.
- Step-based progress in the job state.
- Trimmed example profile shipped in the repo.

### Out of Scope (Non-Goals)
- Changing the stored plan schema, coaching, or the schedule UI.
- Model selection beyond the existing override.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Build dates, kinds, and minutes in code | Remove tokens and rule violations | Weekday study and check 60, taper 30, practice test 200, test day rest |
| `REQ-02` | Ask the model for an outline first | Coherent sequencing across weeks | Themes, focus topics, check dates, weekend practice-test dates, milestones, contingency |
| `REQ-03` | Fill each week with blocks in parallel | Cut wall-clock time | Bounded worker pool, one call per week, outline passed as context |
| `REQ-04` | Validate each stage with one retry | Catch bad output cheaply | Outline and week checks; violations fed back once |
| `REQ-05` | Report progress as steps | Honest progress under parallelism | Job state exposes step and steps |
| `REQ-07` | Use structured JSON output, never forced tool choice | The model rejects forced `tool_choice` | `output_config.format` json_schema on every call; effort medium for the outline and low for weeks |
| `REQ-06` | Ship a trimmed example profile | Fewer input tokens and a clear format | `examples/profile.example.md`, kept parseable by a test |

---

## 4. Contract & Blueprint

### 4.1 Model Calls

| Call | Input | Output |
| :--- | :--- | :--- |
| `submit_outline` | Profile, today, test date, week starts | Per-week theme, band, check date, focus; practice-test dates; assumptions; milestones; contingency |
| `submit_week` | Profile, outline summary, that week's dates with kind and minutes | For each date, 1–2 blocks |

### 4.2 Job State

| Field | Meaning |
| :--- | :--- |
| `step`, `steps` | Completed calls and total calls |
| `status`, `error`, `elapsed` | As in Spec 08 |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Calendar from code:** Stored dates, kinds, and minutes never come from model text.
- **No partial plans:** A plan is saved only after every week validates.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Outline invalid twice | Job error with violations | Previous plan intact |
| Any week invalid twice | Job error with violations | Previous plan intact |
| Block names AI-generated material | Rejected and retried | Never stored |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-02`, `REQ-03`) | Fake model answers both stages | Valid plan stored and active |
| `TC-002` (`REQ-01`) | Inspect stored days | Test day rest, final days taper, two or more practice tests, weekday study 60 |
| `TC-003` (`REQ-03`) | Count calls | One outline call and at most one call per week |
| `TC-004` (`REQ-04`) | Outline without practice dates | One retry, then job error; nothing stored |
| `TC-005` (`REQ-04`) | A week block with no resource | Retried once, then accepted |
| `TC-006` (`REQ-06`) | Import the example profile | Parses and seeds the baseline |
| `TC-007` (`REQ-07`) | Inspect the request sent | `output_config.format` carries a closed schema; no `tool_choice` or `tools` |
