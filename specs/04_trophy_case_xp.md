# Spec 04: Trophy Case and XP

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, FastAPI, Jinja2, CSS animation |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~7 files · ~520 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `01`, `02`, `03` |

---

## 1. Overview & Design

### TL;DR
A near-term goal keeps a long prep going. This spec adds trophies with progress toward each, an XP and level system, a trophy case page, a next-trophy-within-reach card, and a celebration when something unlocks.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Write(["Any logged entry"]) ==>|"after commit"| Eval["Trophy evaluator\nidempotent"]
    Eval ==>|"unlock rows"| Db[("SQLite\ntrophy_unlock")]
    Db -->|"unseen unlocks"| UI["Celebration + case\nCSS confetti"]
    class Eval,UI core
    class Db store
    class Write external

    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Registry in code, unlocks in the database:** Definitions can evolve without migrations; earned state is durable.
- **Evaluate after every write:** Unlocks appear immediately and the evaluator is safe to run repeatedly.
- **XP is derived:** Computed from sessions and questions answered, so it can never drift from the data.

### Done Looks Like
['Trophies unlock exactly once and celebrate once (`TC-001`–`TC-008`).', 'Tests pass with `uv run pytest`.']

---

## 2. Scope

### In Scope
- Trophy registry with progress per trophy.
- Evaluator that records unlocks idempotently.
- XP, levels, and progress bar.
- Trophy case page and next-trophy card.
- Unlock celebration shown once.

### Out of Scope (Non-Goals)
- Sharing, leaderboards, or social features.
- User-defined trophies.
- Sound effects.

---

## 3. Functional Requirements

### Trophies

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Define milestone trophies with progress | Always show a near goal | Registry of id, name, rule, and progress fraction (§4.1) |
| `REQ-02` | Evaluate after each write, unlock once | No duplicate celebrations | Unique unlock row per trophy id |
| `REQ-03` | Next trophy within reach | Motivation | Locked trophy with the highest progress fraction |

### XP & Levels

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-04` | XP from sessions and questions answered | Rewards effort, not just scores | Derived total from stored data (§4.2) |
| `REQ-05` | Level and progress bar | Visible momentum | Level thresholds from the XP curve in §4.2 |

### Celebration

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-06` | Celebrate unlocks once | Delight without nagging | Unseen unlocks render a confetti overlay, then are marked seen |
| `REQ-07` | Trophy case page | Earned, locked, and progress at a glance | Grid of trophies with earned date or progress bar |

---

## 4. Contract & Blueprint

### 4.1 Trophy Registry

| Trophy | Unlock rule | Progress shown |
| :--- | :--- | :--- |
| First week completed | 7 completed sessions in the first 7 days of logging | sessions / 7 |
| 7-day streak | Streak of 7 | streak / 7 |
| 30-day streak | Streak of 30 | streak / 30 |
| Zero unanswered | A timed quant section with 0 unanswered | best unanswered gap |
| Careless halved | Weekly careless errors ≤ half of the baseline week (needs 5+ logged) | ratio to target |
| Topic mastery | 80%+ accuracy on a topic across 20+ questions | questions / 20 and accuracy |
| First Q162 / Q163 / Q165 | Practice test quant at or above the value | best quant / value |
| Personal bests | New best quant score, fastest finished section, most questions in a week | current vs best |

### 4.2 XP and Levels

| Item | Rule |
| :--- | :--- |
| Session XP | 50 per completed session |
| Question XP | 2 per question answered (total minus unanswered) |
| Bonus | 100 per trophy earned |
| Level | Level n starts at 100 × n × (n - 1) ÷ 2 XP, so level 2 is 100 XP, level 3 is 300 XP |

### 4.3 Endpoints

| Endpoint | Auth | Idempotency | Errors |
| :--- | :--- | :--- | :--- |
| `GET /trophies` | none (loopback) | safe | none |
| `POST /trophies/seen` | none | idempotent | none |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Single unlock:** A trophy id has at most one unlock row.
- **Derived XP:** XP is always recomputed from stored data.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Evaluator error on one trophy | Other trophies still evaluate; error logged | No partial unlock rows for the failing trophy |
| Data deleted after unlock | Trophy stays earned | Unlocks are durable |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-02`) | Log a quant section with 0 unanswered | Zero-unanswered trophy unlocks |
| `TC-002` (`REQ-02`) | Run the evaluator twice | One unlock row only |
| `TC-003` (`REQ-03`) | 3-day streak | Next trophy is the 7-day streak |
| `TC-004` (`REQ-04`) | 2 sessions, 40 questions answered | XP = 100 + 80 |
| `TC-005` (`REQ-05`) | XP 300 | Level 3 with correct bar fraction |
| `TC-006` (`REQ-06`) | Unlock then reload twice | Celebration shows once |
| `TC-007` (`REQ-07`) | Open the trophy page | Earned and locked trophies with progress listed |
| `TC-008` (`REQ-01`) | Practice test Q=163 | First Q162 and Q163 unlock; Q165 shows 98% |
