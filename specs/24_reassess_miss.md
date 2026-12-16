# Spec 24: Correct and Re-assess a Miss

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, Anthropic SDK |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~6 files · ~170 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `20`, `21`, `23` |

---

## 1. Overview & Design

### TL;DR
The analysis of a miss can be wrong. Each saved miss on the Guide page has a correction form: the learner says what actually happened (and optionally the cause), and the agent re-assesses that one miss with the correction as ground truth. The guide entry and the linked cause statistics update, and the correction is remembered so later analyses do not repeat the assumption.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Fix(["My correction\n+ optional cause"]) ==> Re["Re-assess one miss\n(skill, text only)"]
    En[("guide_entry")] ==>|"original"| Re
    Re ==> En
    Re ==> Er[("error_entry cause")]
    En ==>|"corrections as context"| Next["Future analyses"]
    class Re core
    class En,Er store
    class Fix,Next external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Your word is final:** The correction is authoritative; the model must drop assumptions it contradicts.
- **Small, text-only call:** Only the one miss and the note are sent, so a re-assessment costs a fraction of an upload.
- **Statistics follow the entry:** The linked error row takes the new topic and cause, so charts stay in step.
- **Sheet refresh is manual:** The page tells the learner to press Update guide, avoiding a second call.

### Done Looks Like
- Correct a miss, see the new reason, rule and cause, and a dashboard that reflects it (`TC-001`–`TC-006`).

---

## 2. Scope

### In Scope
- Correction form per saved miss, one re-assessment call, linked error update, remembered corrections.

### Out of Scope (Non-Goals)
- Correcting inside the review draft (its fields are already editable).
- Automatic sheet rebuild.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Re-assess one miss from a correction | Fix wrong analysis | One call with original analysis and note; same validation as Spec 18 |
| `REQ-02` | Optional learner-chosen cause | Override the AI | Cause field wins over the model |
| `REQ-03` | Update the linked error row | Charts stay right | Error rows link to the entry; older rows matched by result and topic |
| `REQ-04` | Remember corrections | Do not repeat mistakes | Note stored; sent as authoritative context in later analyses |
| `REQ-05` | Fail safely | No half updates | Invalid output after one retry changes nothing |

---

## 4. Contract & Blueprint

### 4.1 Route

| Route | Behavior |
| :--- | :--- |
| `POST /guide/entry/{id}/reassess` | Form `note` (required), `cause` (optional); redirects to `/guide` |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **One call per correction** (plus one retry).
- **Entry and error row change together or not at all.**

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Empty note | 422 on the Guide page | Unchanged |
| No key or AI failure | Banner on the Guide page | Unchanged |
| Shallow reason after retry | 502 banner | Unchanged |
| Unknown entry | 404 | Unchanged |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Correct a miss with a fake model | Entry shows new reason, rule, pattern and the note |
| `TC-002` (`REQ-02`) | Cause chosen by the learner | Error row has that cause even if the model says otherwise |
| `TC-003` (`REQ-03`) | Miss saved from an upload | Its error row changes cause and topic |
| `TC-004` (`REQ-04`) | Run another analysis | Request contains the correction text |
| `TC-005` (`REQ-05`) | Shallow reason twice | 502; entry and error row unchanged |
| `TC-006` (`REQ-01`) | Empty note | 422; no model call |
