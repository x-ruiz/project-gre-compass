# Spec 05: AI Plan Generation

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, Anthropic SDK, FastAPI |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~6 files · ~480 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `01` |

---

## 1. Overview & Design

### TL;DR
The learner uploads a profile and the app writes their prep plan. This spec builds the generation step: send the stored profile to a Claude model, require structured output, validate it against the learner's real constraints, and store it as the active plan.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Profile[("Stored profile\nmarkdown")] ==>|"prompt"| Gen["Plan generator\nuser API key · streaming"]
    Gen ==>|"JSON"| Val["Plan validator\nconstraints check"]
    Val ==>|"active plan"| Db[("SQLite\nplan")]
    Gen -.->|"HTTPS (only egress)"| Api(["Claude API"])
    class Gen,Val core
    class Db,Profile store
    class Api external

    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Validate, never trust:** The model output must satisfy hard constraints before it is saved, otherwise one retry then a clear error.
- **Official sources only:** The prompt forbids generated practice questions and requires named official or established resources.
- **User-supplied key, injected client:** `ANTHROPIC_API_KEY` stays in the environment; tests use a fake client.

### Done Looks Like
['A valid plan is generated, stored, and replaced on regenerate (`TC-001`–`TC-008`).', 'Tests pass offline with `uv run pytest`.']

---

## 2. Scope

### In Scope
- Prompt built from the profile and today's date.
- Structured plan schema and validator.
- Active-plan storage with history.
- Generate and regenerate endpoint with progress feedback.

### Out of Scope (Non-Goals)
- Rendering the plan as a schedule (later spec).
- Weekly adjustments from data (later spec).
- Generating practice questions.

---

## 3. Functional Requirements

### Generation

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Generate a plan from the stored profile | Core product promise | Streaming Claude call with profile text and today's date |
| `REQ-02` | Require structured output | Downstream UI needs data, not prose | JSON matching the §4.1 schema |
| `REQ-03` | Realism and sourcing rules in the prompt | Learner asked for honest plans | Prompt rules: ranges not promises, official resources, exact 60-minute weekday sessions |

### Validation & Storage

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-04` | Validate hard constraints | Prevent unusable plans | Checks in §4.2; one retry with the violations, then fail |
| `REQ-05` | Store as the active plan and keep history | Regenerate safely | New row active, older rows inactive |
| `REQ-06` | Clear errors for missing key or API failure | No silent failure | Message names the fix; nothing stored |

---

## 4. Contract & Blueprint

### 4.1 Plan Schema

| Field | Type | Meaning |
| :--- | :--- | :--- |
| `generated_for` | date | Date the plan starts |
| `assumptions` | list of text | Stated assumptions |
| `weeks` | list | Week records |
| `weeks[].start`, `theme`, `check_band` | date, text, text | Week start, focus, mini-check target band |
| `days` | list in each week | One per calendar day |
| `days[].date`, `kind`, `minutes` | date, enum, integer | `study`, `check`, `practice_test`, `rest`, `taper` |
| `days[].blocks` | list | Session blocks |
| `blocks[].topic`, `resource`, `count` | text, text, integer | What, from which official source, how many questions |
| `blocks[].timed`, `done_when` | bool, text | Timing and the finish criterion |
| `milestones` | list | Date and on-track decision rule |
| `contingency` | text | Retake plan outline |

### 4.2 Validation Rules

| Rule | Check |
| :--- | :--- |
| Coverage | Every date from the start through the test date appears once |
| Session length | Weekday study days total exactly 60 minutes; practice tests only on weekends |
| Practice tests | At least two before the test date; none within the final 3 days |
| Sources | Every block names a resource; none says generated or AI |
| Schema | All fields present with correct types |

### 4.3 Endpoints and Configuration

| Item | Contract |
| :--- | :--- |
| `POST /plan/generate` | Generates and activates a plan; `409` if no profile |
| `GET /plan/status` | Whether a plan and an API key are present |
| `ANTHROPIC_API_KEY` | Required environment variable for generation |
| `GRE_AI_MODEL` | Optional model override; default is a current Claude model |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Single egress:** Only the generator talks to the network, only to the Claude API, only on user action.
- **No partial plans:** A plan is stored only when fully valid.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| `ANTHROPIC_API_KEY` missing | `503` naming the variable | Nothing stored |
| Model output invalid twice | `502` with the violated rules | Previous plan stays active |
| API timeout or error | `502` with a retry hint | Previous plan stays active |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`, `REQ-02`) | Fake client returns a valid plan | Plan stored and active |
| `TC-002` (`REQ-04`) | Plan missing a date | Rejected; retry invoked once |
| `TC-003` (`REQ-04`) | Weekday day of 90 minutes | Rejected by validator |
| `TC-004` (`REQ-04`) | Only one practice test | Rejected by validator |
| `TC-005` (`REQ-05`) | Generate twice | Newest active, older inactive |
| `TC-006` (`REQ-06`) | No API key | `503`; nothing stored |
| `TC-007` (`REQ-06`) | Client raises | `502`; previous plan intact |
| `TC-008` (`REQ-03`) | Inspect the prompt | Contains profile, date, and the sourcing and realism rules |
