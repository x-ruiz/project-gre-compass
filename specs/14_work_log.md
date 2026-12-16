# Spec 14: Work Log

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, FastAPI, Jinja2 |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~6 files · ~430 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `02`, `03` |
| **Supersedes** | `02 §3` |

---

## 1. Overview & Design

### TL;DR
Logging simple practice sets from the books should take seconds, and the log should read like a clear journal. This spec adds a quick practice-set form (source, topic, correct of total, minutes, misses by cause), a per-topic result table that analytics read, and a readable recent-work feed with delete.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Quick(["Quick practice set\nsource · topic · score"]) ==>|"validate"| Save["Save result\n+ topic rows + errors"]
    Save ==> Db[("result · topic_result\nerror_entry")]
    Db ==>|"feed"| Feed["Recent work\ncards with delete"]
    Db ==>|"per-topic accuracy"| Dash["Dashboard"]
    class Save,Feed core
    class Db store
    class Quick,Dash external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Topic results as a table:** Accuracy by topic no longer depends on one focus topic per result, so mixed sets can contribute to several topics.
- **Misses by cause at entry time:** Three small counts create the error rows, so no second form.
- **Feed over form clutter:** Seeing what you logged builds trust in the numbers.

### Done Looks Like
- A set logs in one short form and appears in the feed and analytics (`TC-001`–`TC-008`).

---

## 2. Scope

### In Scope
- Practice-set form with source label, topic, correct, total, minutes, and misses by cause.
- Topic result rows for every saved result.
- Recent work feed with delete.
- Backfill of existing focus-topic results.

### Out of Scope (Non-Goals)
- Editing saved entries.
- Screenshot or text import (next spec).

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Quick practice set form | Books are the main source | Fields in §4.1; type `practice_set` |
| `REQ-02` | Store per-topic results | Analytics need real topic counts | Table rows per result and topic |
| `REQ-03` | Create error rows from miss counts | One-step logging | Counts by cause map to error entries on the topic |
| `REQ-04` | Recent work feed | Readable history | Card per result with score, percent, pace, errors |
| `REQ-05` | Delete an entry | Fix mistakes | Removes the result and its rows; baseline protected |
| `REQ-06` | Analytics read topic results | Single source of truth | Topic accuracy sums topic result rows |

---

## 4. Contract & Blueprint

### 4.1 Quick Set Fields

| Field | Rule |
| :--- | :--- |
| `date` | Not in the future; default today |
| `section` | `quant` or `verbal` |
| `topic` | From the topic list |
| `source` | Free text such as the book and set; up to 120 characters |
| `total`, `correct` | Whole numbers; `total` ≥ 1; `correct` ≤ `total` |
| `minutes` | Optional, ≥ 0 |
| `miss_content`, `miss_careless`, `miss_time` | Optional counts; sum ≤ `total` − `correct` |

### 4.2 Endpoints

| Endpoint | Auth | Idempotency | Errors |
| :--- | :--- | :--- | :--- |
| `POST /log/set` | none (loopback) | not idempotent | `422` field errors |
| `POST /log/result/{id}/delete` | none | idempotent | `404`; `422` for the baseline |

### 4.3 Topic Result

| Field | Meaning |
| :--- | :--- |
| `result_id`, `topic` | Owner and topic |
| `correct`, `total` | Counts for that topic in that result |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Topic sums:** A result's topic rows never exceed its section totals.
- **Baseline protected:** The seeded baseline cannot be deleted from the feed.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Misses exceed wrong answers | `422` | Zero mutation |
| Unknown topic | `422` with the list | Zero mutation |
| Delete the baseline | `422` | No change |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Log 15 questions, 11 correct, geometry | Result, section, and topic rows stored |
| `TC-002` (`REQ-01`) | Source label | Stored and shown in the feed |
| `TC-003` (`REQ-02`) | Mixed sets over time | Topic accuracy sums topic rows |
| `TC-004` (`REQ-03`) | Misses: 2 careless, 2 content | Four error rows on the topic |
| `TC-005` (`REQ-03`) | Misses exceed wrong answers | `422`; nothing stored |
| `TC-006` (`REQ-04`) | Open the log page | Feed lists entries with score, percent, and pace |
| `TC-007` (`REQ-05`) | Delete an entry | Result, topic rows, and errors removed |
| `TC-008` (`REQ-05`) | Delete the baseline | `422` |
| `TC-009` (`REQ-06`) | Existing focus-topic results after migration | Topic rows backfilled |
