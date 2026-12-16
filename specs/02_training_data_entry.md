# Spec 02: Training Data Entry

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, FastAPI, Jinja2, SQLite |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~7 files · ~480 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `01` |

---

## 1. Overview & Design

### TL;DR
Logging is the habit that feeds every chart, so it must take under a minute. This spec adds keyboard-friendly forms for timed sets, mini-checks and practice tests, a shorthand bulk error log, daily sessions, and a paste-to-prefill score report import.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Form(["Log page\nforms with defaults"]) ==>|"POST"| Val["Validators\nreject whole entry"]
    Paste(["Pasted score report"]) -.->|"parse to prefill"| Form
    Val ==>|"one transaction"| Db[("SQLite\nresult · section_result\nerror_entry · study_session")]
    class Val core
    class Db store
    class Form,Paste external

    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Shorthand error log:** One line like `3 geometry careless, 2 data interpretation content` beats five form rows after a set.
- **Import prefills, never saves:** Report parsing is fuzzy, so a human confirms the numbers before anything is stored.
- **Topic taxonomy is fixed:** A closed topic list keeps accuracy-by-topic charts clean.

### Done Looks Like
['Every entry type stores correctly and rejects bad input (`TC-001`–`TC-008`).', 'Tests pass with `uv run pytest`.']

---

## 2. Scope

### In Scope
- Result form for timed set, mini-check, and practice test with per-section counts, time, and optional scaled scores.
- Bulk error log with shorthand parsing.
- Daily session form.
- Score report paste that prefills the result form.
- Fixed topic and error-type vocabulary.

### Out of Scope (Non-Goals)
- Charts, metrics, trophies, and XP (later specs).
- Editing or deleting past entries beyond a single delete per row.
- Parsing report formats other than the ETS POWERPREP summary text.

---

## 3. Functional Requirements

### Result Entry

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Log a result with per-section counts and time | Core data for every metric | Form to `result` plus `section_result` rows (§4.2) |
| `REQ-02` | Optional focus topic per result | Enables accuracy by topic | Stored on the result; sections count toward that topic |
| `REQ-03` | Validate counts, dates, and scores | Bad numbers poison charts | Reject the whole entry with field errors |

### Errors & Sessions

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-04` | Bulk error log from shorthand | Logging must take under a minute | Grammar in §4.3 expands to one row per error |
| `REQ-05` | Link errors to a result optionally | Attributes errors to a specific set | Optional result selector, default latest |
| `REQ-06` | Log a daily session | Streak and consistency inputs | Date, completed flag, minutes, focus topic |

### Import

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-07` | Parse a pasted score report into the form | Skips retyping numbers | Extract scaled scores and section counts; prefill only |
| `REQ-08` | Defaults and keyboard flow | Speed under a minute | Today's date, last used type, autofocus, Enter submits |

---

## 4. Contract & Blueprint

### 4.1 Endpoints

| Endpoint | Auth | Idempotency | Errors |
| :--- | :--- | :--- | :--- |
| `GET /log` | none (loopback) | safe | none |
| `POST /log/result` | none | not idempotent | `422` field errors |
| `POST /log/errors` | none | not idempotent | `422` with unparsed lines |
| `POST /log/session` | none | one row per date, upsert | `422` field errors |
| `POST /log/import` | none | safe, stores nothing | `422` if nothing parsed |

### 4.2 Result Fields

| Field | Type | Rule |
| :--- | :--- | :--- |
| `date` | date | Not in the future; default today |
| `type` | enum | `timed_set`, `mini_check`, `practice_test` |
| `focus_topic` | topic | Optional; from the topic list |
| `section` | enum | `quant` or `verbal`; one to four section rows per result (n = 1 or 2 per section type) |
| `correct`, `total`, `unanswered` | integers | `total` > 0 and `correct` + `unanswered` ≤ `total` |
| `seconds` | integer | ≥ 0 time used for the section |
| `scaled_quant`, `scaled_verbal` | integer | Optional, 130–170 |
| `scaled_writing` | decimal | Optional, 0–6 in 0.5 steps |

### 4.3 Error Shorthand and Vocabulary

| Element | Rule |
| :--- | :--- |
| Entry | `<count> <topic words> <type word>`, entries separated by commas or newlines |
| Type words | `content`, `careless`, `time` (also `timeout`, `time-out`) mapped to `content_gap`, `careless`, `time_out` |
| Quant topics | arithmetic, number properties, algebra, geometry, word problems, data interpretation, quantitative comparison |
| Verbal topics | reading comprehension, text completion, sentence equivalence, vocabulary |

### 4.4 Score Report Import

| Recognized text | Extracted |
| :--- | :--- |
| `Verbal Reasoning <n>`, `Quantitative Reasoning <n>` | Scaled scores |
| `Analytical Writing <x.x>` | Writing score |
| `Section <n>: <x>/<y>` with a section name | Correct and total for that section |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **All-or-nothing:** An entry either stores every row or none.
- **Vocabulary closed:** Only listed topics and error types are stored.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Count math invalid (correct + unanswered > total) | `422` naming the section | Zero mutation |
| Shorthand line unparseable | `422` listing each bad line | No rows from that submission |
| Unknown topic | `422` with the topic list | Zero mutation |
| Report text has no recognizable numbers | `422` suggesting the manual form | Nothing stored |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Log a quant timed set | Result and section rows stored with given counts |
| `TC-002` (`REQ-03`) | correct + unanswered > total | `422`; no rows written |
| `TC-003` (`REQ-02`) | Result with focus topic | Topic stored and returned on read |
| `TC-004` (`REQ-04`) | `3 geometry careless, 2 data interpretation content` | Five error rows with correct topics and types |
| `TC-005` (`REQ-04`) | Unknown shorthand line | `422` lists the line; nothing stored |
| `TC-006` (`REQ-06`) | Log the same date twice | One session row, second values win |
| `TC-007` (`REQ-07`) | Paste a POWERPREP-style summary | Form prefilled with scores and counts; nothing stored |
| `TC-008` (`REQ-08`) | Open the log page | Date defaults to today and first field has focus |
