# Spec 08: Plan Generation Progress

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, FastAPI, Jinja2 |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~5 files · ~150 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `05`, `06` |
| **Supersedes** | `05 §4.3` |

---

## 1. Overview & Design

### TL;DR
Generating a plan takes minutes, and a blocking request looked like a hang with no feedback. This spec runs generation as a background job, shows live progress on the schedule page, and reports failures on the page instead of failing a long-held request.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Click(["Generate click"]) ==>|"POST, returns at once"| Job["Background job\nsingle at a time"]
    Job -.->|"streamed text"| Api(["Claude API"])
    Job ==>|"progress chars"| State[("Job state\nin memory")]
    Page["Schedule page\nauto-refresh 3s"] -->|"reads"| State
    class Job core
    class State store
    class Click,Api,Page external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **In-memory job state:** One learner, one process, so no queue or table is needed.
- **Compact output instruction:** The prompt caps blocks per day and string length, which shortens the wait.

### Done Looks Like
- A click returns immediately and the page shows elapsed time and progress (`TC-001`–`TC-007`).

---

## 2. Scope

### In Scope
- Background plan generation with a single-job guard.
- Progress and error display on the schedule page, plus a job status endpoint.
- Compact-output prompt rule.

### Out of Scope (Non-Goals)
- Persisting job state across restarts.
- Background execution of weekly coaching.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Return immediately from the generate action | A multi-minute request looks hung | Start a background job, redirect to the schedule |
| `REQ-02` | Show elapsed time and progress | Users need proof of life | Stream character count into job state; page auto-refreshes while running |
| `REQ-03` | Allow only one running job | Avoid duplicate API spend | Ignore new starts while running |
| `REQ-04` | Surface failures on the page | No silent spinner | Job state holds the error; any unexpected exception is captured |
| `REQ-05` | Keep generation output compact | Shorter wait | Prompt limits blocks per day and string length |
| `REQ-06` | Receive plans and reports as forced tool calls | Hand-parsed text broke on one stray quote | API returns structured input matching the schema; truncation raises a clear error |

---

## 4. Contract & Blueprint

### 4.1 Endpoints

| Endpoint | Auth | Idempotency | Errors |
| :--- | :--- | :--- | :--- |
| `POST /plan/generate` | none (loopback) | no-op while running | `409` no profile; `503` no key |
| `GET /plan/job` | none | safe | none |

### 4.2 Job State

| Field | Meaning |
| :--- | :--- |
| `status` | `idle`, `running`, `done`, `error` |
| `chars` | Characters streamed so far |
| `elapsed` | Seconds since start while running |
| `error` | Human-readable failure, if any |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Plan untouched on failure:** A failed job never changes the active plan.
- **One job:** At most one job runs at a time.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| API error or timeout | Job ends in `error` with the message | Previous plan intact |
| Invalid plan twice | Job ends in `error` listing violations | Previous plan intact |
| Unexpected exception | Job ends in `error` | Page stops spinning |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-02`) | Job running with 3000 chars | Page shows progress, refresh tag, and the status endpoint reports it |
| `TC-002` (`REQ-03`) | Click while running | No second API call |
| `TC-003` (`REQ-04`) | Unexpected exception in the job | Status `error` with the message |
| `TC-004` (`REQ-01`) | Click generate | Redirect returned and the plan appears when the job finishes |
| `TC-005` (`REQ-04`) | API error | Error shown on the schedule page; previous plan stays active |
| `TC-006` (`REQ-06`) | Streamed tool call | Structured input returned and progress counts its characters |
| `TC-007` (`REQ-06`) | Reply stops at the token limit | Clear "cut off" error; nothing stored |
