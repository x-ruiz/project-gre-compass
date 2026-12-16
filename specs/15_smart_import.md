# Spec 15: Smart Import

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, Anthropic SDK, FastAPI |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~7 files · ~600 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `14`, `07` |

---

## 1. Overview & Design

### TL;DR
Graded sets come as screenshots, tables, and messy notes. This spec lets you upload screenshots and paste text, has the model extract structured sets (counts, per-topic breakdown, misses by cause, and insights), shows an editable review, and then saves the data and the original evidence so analytics and coaching can use it.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    In(["Screenshots\n+ pasted notes"]) ==>|"store files"| Art[("artifact\nuploads/")]
    In ==>|"vision + text"| Ex["Extractor\nuser API key · schema"]
    Ex ==>|"draft sets"| Rev["Review form\neditable"]
    Rev ==>|"confirm"| Db[("result · topic_result\nerror_entry")]
    Ex -.->|"insights"| Art
    Art -.->|"recent notes"| Ctx["Coach and replan context"]
    class Ex,Rev core
    class Art,Db store
    class In,Ctx external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Review before save:** Extraction is fuzzy, so a human confirms every number.
- **Keep the evidence:** The image, raw text, and extracted JSON are stored and linked to the result.
- **Unstructured insights feed coaching:** Notes such as "ran out of time on the last three" reach the coach and replan prompts.

### Done Looks Like
- A screenshot or note turns into saved results with topic data and stored evidence (`TC-001`–`TC-009`).

---

## 2. Scope

### In Scope
- Image upload and text paste form.
- Model extraction into sets with per-topic counts, misses by cause, and insights.
- Editable review and confirm.
- Evidence storage and serving, linked to results.
- Insights in coach and replan context.

### Out of Scope (Non-Goals)
- Handwriting-quality guarantees.
- Importing from PDFs.
- Automatic saves without review.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Accept screenshots and text | Real inputs are messy | PNG, JPEG, WebP, or GIF up to 5 MB each, up to 4 per import; type from file content |
| `REQ-02` | Extract with a closed schema | Reliable structure | Structured output with the §4.1 fields; unknown values use blanks or zero |
| `REQ-03` | Review and edit | Trust | Prefilled form per set; invalid rows flagged |
| `REQ-04` | Save the data | Feed analytics | Same save path as the quick set: result, section, topic rows, errors |
| `REQ-05` | Store the evidence | Audit and re-reading | Files under the data directory with an artifact row |
| `REQ-06` | Use insights in coaching | Unstructured data matters | Recent insights added to coach snapshot and replan history |
| `REQ-07` | Fail clearly without a key or on bad files | No silent failure | Messages and zero mutation |

---

## 4. Contract & Blueprint

### 4.1 Extracted Set

| Field | Meaning |
| :--- | :--- |
| `source` | Book, test, or set name as shown |
| `date` | Date or blank for today |
| `section` | `quant` or `verbal` |
| `kind` | `practice_set`, `timed_set`, `mini_check`, `practice_test` |
| `total`, `correct`, `unanswered` | Counts; zero when unknown |
| `minutes` | Time used, or zero |
| `topics` | Rows of topic, correct, total from the topic list |
| `errors` | Rows of topic and cause (`content_gap`, `careless`, `time_out`) |
| `insights` | Short free-text observations |

### 4.2 Endpoints

| Endpoint | Auth | Idempotency | Errors |
| :--- | :--- | :--- | :--- |
| `POST /log/smart` | none (loopback) | stores evidence once per call | `503` no key; `422` bad files or nothing found; `502` model failure |
| `POST /log/smart/save` | none | not idempotent | `422` field errors; `404` unknown draft |
| `POST /log/smart/discard` | none | idempotent | none |
| `GET /uploads/{name}` | none | safe | `404` unknown or unsafe name |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Files stay local:** Evidence lives under the data directory and is served only by safe names.
- **No save without confirmation:** Extraction alone never creates results.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| No API key | `503` naming the variable | Nothing stored |
| Unsupported or oversize file | `422` | Nothing stored |
| Nothing recognized | `422` suggesting the quick form | Evidence discarded |
| Model error or refusal | `502` | Nothing saved |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Upload a PNG | Evidence stored and a draft shown |
| `TC-002` (`REQ-01`) | Upload a text file as an image | `422`; nothing stored |
| `TC-003` (`REQ-02`) | Fake model returns two sets | Review lists both |
| `TC-004` (`REQ-03`) | Edit a number in review | Saved value is the edited one |
| `TC-005` (`REQ-04`) | Confirm a set with topics and errors | Result, topic rows, and errors saved |
| `TC-006` (`REQ-05`) | Confirm | Artifact linked to the result; file served |
| `TC-007` (`REQ-06`) | Insights stored then coach snapshot | Snapshot includes recent insights |
| `TC-008` (`REQ-07`) | No key | `503`; nothing stored |
| `TC-009` (`REQ-07`) | Unsafe upload name | `404` |
