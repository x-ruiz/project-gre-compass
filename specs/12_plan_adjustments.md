# Spec 12: Plan Adjustments

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, Jinja2 |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~7 files · ~450 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `06`, `09`, `10`, `11` |
| **Supersedes** | `09 §3` |

---

## 1. Overview & Design

### TL;DR
Real days diverge from the plan. This spec lets the learner record what they actually did, or that they skipped, and replan the rest of the plan from tomorrow or today. The completed past stays untouched, and the replan sees the deviations and the learner's data.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Day(["Day panel\nI did something different"]) ==>|"outcome · note · minutes"| Log[("study_session\nactual")]
    Log ==>|"deviations + metrics"| Replan["Replan job\nfrom tomorrow or today"]
    Replan ==>|"future days only"| Plan[("Active plan\npast preserved")]
    class Replan core
    class Log,Plan store
    class Day external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Past is immutable:** A replan only rewrites days from the start date onward, so history and streaks stay true.
- **Deviations are data:** What was actually done feeds the replan prompt and still counts toward streaks and XP.
- **One generation path:** Full regeneration is a replan from today.

### Done Looks Like
- A deviation can be recorded and the remaining plan regenerated around it (`TC-001`–`TC-008`).

---

## 2. Scope

### In Scope
- Record an outcome for a day: did the plan, did something different, or skipped.
- Replan from tomorrow or from today, preserving earlier days.
- Replan prompts that include deviations and recent metrics.

### Out of Scope (Non-Goals)
- Editing individual blocks by hand.
- Replanning past days.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Record what was actually done | Plans must follow reality | Outcome, note, minutes, topic stored on the day's session |
| `REQ-02` | Different counts as studied; skipped does not | Fair streaks and XP | Completed flag follows the outcome |
| `REQ-03` | Show deviations on the calendar | Visible history | Distinct status marks |
| `REQ-04` | Replan from tomorrow or today | Change course mid-prep | One job path with a start date |
| `REQ-05` | Preserve days before the start date | History stays true | Merge old past days with new future days |
| `REQ-06` | Feed deviations and metrics to the replan | Adaptive plan | History text appended to prompts |
| `REQ-07` | Account for past practice tests | Keep the two-test rule satisfiable | Outline needs only the missing future tests |

---

## 4. Contract & Blueprint

### 4.1 Endpoints

| Endpoint | Auth | Idempotency | Errors |
| :--- | :--- | :--- | :--- |
| `POST /schedule/day/{date}/actual` | none (loopback) | upsert per date | `404` not in plan; `422` bad input or future date |
| `POST /plan/replan` | none | no-op while running | `409` no profile; `503` no key |

### 4.2 Actual Fields

| Field | Rule |
| :--- | :--- |
| `outcome` | `plan`, `different`, or `skipped` |
| `note` | Free text, up to 500 characters |
| `minutes` | 0–600 |
| `topic` | Optional, from the topic list |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Immutable past:** Days before the replan start are byte-identical after a replan.
- **Plan untouched on failure:** A failed replan keeps the active plan.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Future date or bad fields | `422` with field errors | Zero mutation |
| Replan fails | Job error on the schedule page | Previous plan intact |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Record a different day | Note, minutes, and topic stored |
| `TC-002` (`REQ-02`) | Different then skipped | Different counts toward the streak; skipped does not |
| `TC-003` (`REQ-03`) | Calendar data | Statuses show different and skipped |
| `TC-004` (`REQ-04`, `REQ-05`) | Replan from tomorrow | Today and earlier unchanged; later days regenerated |
| `TC-005` (`REQ-06`) | Inspect the prompts | The note and metrics appear |
| `TC-006` (`REQ-07`) | Past practice test exists | Outline needs fewer future tests |
| `TC-007` (`REQ-04`) | Replan from today | Today regenerated; earlier days unchanged |
| `TC-008` (`REQ-01`) | Future date or bad minutes | `422`; nothing stored |
