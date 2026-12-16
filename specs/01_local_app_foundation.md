# Spec 01: Local App Foundation

| Field | Value |
| :--- | :--- |
| **Status** | `Draft (Pending Approval)` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, FastAPI, Jinja2 + HTMX, SQLite |
| **Archetype / Tier** | HTTP Service (local) · Full Spec (`10–15 TCs`) |
| **Footprint (est.)** | ~14 files · ~650 changed lines (budget: ≤ 15 files, ≤ 800 lines; excl. lockfiles/generated) |
| **Depends On** | none |

---

## 1. Overview & Design

### TL;DR
The GRE tool needs a runnable local shell before any tracking feature exists. This spec builds the one-command app, its SQLite store with a versioned schema, and the profile import that reads a person's markdown profile and seeds their baseline diagnostic. Every later spec (data entry, dashboard, gamification, AI plan generation, schedule UI, coaching) builds on this store and shell.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Md(["profile.md\nuser-supplied"]) -.->|"uploaded"| User
    User(["Browser\nlocalhost only"]) ==>|"HTTP form upload"| App["FastAPI app\n127.0.0.1 bind · no outbound calls"]
    App ==>|"validate + extract"| Parse["Profile parser\nall-or-nothing"]
    Parse ==>|"one transaction"| Db[("SQLite file\nversioned schema")]
    App -->|"startup migrate"| Db
    App -->|"server-rendered HTML"| User

    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
    class App,Parse core
    class Db store
    class User,Md external
```

### Key Design Decisions
- **SQLite over JSON file:** Later specs aggregate by topic and week, so SQL queries beat hand-rolled JSON scans; a single file is still trivially local.
- **Parse the profile, don't hardcode a person:** The app works for any profile that follows the documented format, and Xavier's file is just the first one.
- **Strict, all-or-nothing import:** A half-parsed baseline would silently corrupt every chart, so a bad profile is rejected whole with field-level errors.
- **Server-rendered HTML:** No Node toolchain; one Python process keeps "one command to run" honest.

### Done Looks Like
- `uv run gre-tool` starts the app and the profile page loads at the printed local URL.
- Importing the example profile seeds the September baseline (`TC-001`–`TC-011`).

---

## 2. Scope

### In Scope
- One-command local start bound to loopback only.
- SQLite data file with versioned, idempotent schema migrations.
- Profile markdown upload, validation, and field extraction.
- Atomic baseline seed from the profile, safe to re-import.
- Dark base layout, empty-state redirect, and health endpoint.

### Out of Scope (Non-Goals)
- Data entry forms, metrics, charts, and dashboard (owned by later specs).
- Trophies, XP, and celebrations (later spec).
- AI plan generation, the schedule UI, and coaching (later specs; this spec only stores the raw profile).
- Accounts and cloud sync; this spec makes no outbound network call (AI features are added by their own specs).

---

## 3. Functional Requirements

### Run & Storage

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Start the whole app with one command | Friction kills a daily habit tool | Package entry point launches the ASGI server (§4.3) |
| `REQ-02` | Bind to loopback only | Study data must never be reachable from the LAN | Fixed host, configurable port only |
| `REQ-03` | Keep all data in one local SQLite file | Local-first, easy to back up | Created on first run under the data directory (§4.1) |
| `REQ-04` | Apply schema migrations on every start | Later specs add tables without data loss | Ordered migrations, recorded version, idempotent |

### Profile Import

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-05` | Accept a profile markdown upload | The profile drives baseline, target, and later the plan | Multipart form on the profile page |
| `REQ-06` | Extract required fields by documented rules | Charts need real baseline and target numbers | Label-based extraction (§4.4) |
| `REQ-07` | Seed the baseline diagnostic as a result | Charts must start from real data | Insert one diagnostic result with section rows |
| `REQ-08` | Reject an invalid profile with field-level errors | Prevent silently wrong baselines | Validate fully, then write in one transaction |
| `REQ-09` | Make re-import idempotent | Profile edits are expected during prep | Replace profile and seeded rows only; user-entered rows stay |
| `REQ-10` | Store the raw profile text | Later specs and the coaching loop need the full context | Persist unmodified markdown beside parsed fields |

### Shell

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-11` | Redirect to profile import when no profile exists | First run must be self-explanatory | Home route checks profile presence |
| `REQ-12` | Provide a dark, clean base layout | Morale-first UI is a product requirement | Shared template and stylesheet reused by later pages |
| `REQ-13` | Expose a health endpoint | Cheap check that the app and database are up | Returns schema version and profile presence |

---

## 4. Contract & Blueprint

### 4.1 Data Directory

```text
gre-study-tool/
├── data/            # gitignored; override with GRE_DATA_DIR
│   └── gre.db
└── app/
```

### 4.2 Endpoints

| Endpoint | Auth | Idempotency | Errors |
| :--- | :--- | :--- | :--- |
| `GET /` | none (loopback) | safe | none |
| `GET /profile` | none | safe | none |
| `POST /profile` | none | idempotent per file content | `422` with field errors; `413` over size limit |
| `GET /health` | none | safe | `503` if the database is unreachable |

### 4.3 Run Command

```bash
uv run gre-tool            # serves http://127.0.0.1:8000
uv run gre-tool --port 8100
```

### 4.4 Profile Format (extraction rules)

| Field | Required | Matched by |
| :--- | :--- | :--- |
| Test date | yes | Line labelled `Test date:` containing a calendar date |
| Target Quant range | yes | Line labelled `Aim:` with `Quant a–b` |
| Target Verbal range | yes | Same line with `Verbal c–d` |
| Baseline Verbal, Quant, Writing | yes | Line under a `Baseline` heading: `Verbal n, Quant n, Analytical Writing x.x` |
| Baseline month | yes | Month and year in the `Baseline` heading |
| Section correct counts | no | Lines `<Verbal or Quant> section N: X/Y correct` |
| Unanswered count | no | `N questions left unanswered` on a section line |

### 4.5 Stored Entities

| Table | Purpose | Key Columns |
| :--- | :--- | :--- |
| `schema_version` | Migration bookkeeping | version, applied_at |
| `profile` | Single active profile | raw_markdown, test_date, targets, imported_at |
| `result` | One timed set, mini-check, or test | id, date, type, source (`seed` or `entry`) |
| `section_result` | One section of a result | result_id, section, scaled_score, correct, total, unanswered, seconds |
| `error_entry` | Error log rows | result_id, topic, error_type, note |
| `study_session` | Daily session log | date, completed, minutes, focus_topic |

Later specs own writes to `error_entry` and `study_session`; this spec creates the tables only.

### 4.6 Seeded Baseline Payload (example)

```json
{
  "type": "diagnostic",
  "date": "2026-09-01",
  "date_precision": "month",
  "source": "seed",
  "sections": [
    {"section": "verbal", "n": 1, "correct": 7, "total": 12},
    {"section": "verbal", "n": 2, "correct": 10, "total": 15},
    {"section": "quant", "n": 1, "correct": 9, "total": 12},
    {"section": "quant", "n": 2, "correct": 11, "total": 15, "unanswered": 2}
  ],
  "scaled": {"verbal": 156, "quant": 160, "writing": 4.0}
}
```

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Loopback only:** The server never binds a non-loopback address, and this spec adds no outbound requests.
- **Atomic import:** A profile import either fully applies or leaves the database unchanged.
- **Seed isolation:** Re-import touches only `source=seed` rows, never user-entered data.
- **Raw preserved:** The stored markdown equals the uploaded bytes decoded as UTF-8.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Required field missing or unparseable | `422` listing each failing field by name | Zero mutation |
| Upload is not UTF-8 text or over the size limit | Rejected with a clear message | Zero mutation |
| Database schema newer than the app | Refuse to start with a version message | No downgrade or write |
| Port already in use | Exit non-zero naming the port and the `--port` flag | No partial start |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`, `REQ-03`) | Fresh clone, run the command | Server starts; data file is created under the data directory |
| `TC-002` (`REQ-02`) | Inspect the bound address | Only loopback is listening |
| `TC-003` (`REQ-04`) | Start twice | Second start applies zero migrations and keeps data |
| `TC-004` (`REQ-06`, `REQ-07`) | Import the example profile | Test date, targets, and the §4.6 baseline rows are stored exactly |
| `TC-005` (`REQ-10`) | Import then read back | Stored markdown equals the upload |
| `TC-006` (`REQ-08`) | Profile missing the `Aim:` line | `422` names the target fields; database unchanged |
| `TC-007` (`REQ-09`) | Import twice | One profile, one seeded diagnostic, no duplicates |
| `TC-008` (`REQ-09`) | Insert an `entry` result, re-import | Entry result untouched |
| `TC-009` (`REQ-08`) | Upload a binary file | Rejected; database unchanged |
| `TC-010` (`REQ-11`, `REQ-12`) | `GET /` with no profile | Redirects to the profile page, which renders in the dark layout |
| `TC-011` (`REQ-13`) | `GET /health` | Reports schema version and profile presence |
