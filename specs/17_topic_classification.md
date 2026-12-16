# Spec 17: Topic Classification

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, Anthropic SDK |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~3 files · ~120 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `15`, `16` |
| **Supersedes** | `15 §4.1` |

---

## 1. Overview & Design

### TL;DR
Mixed practice sets have no single topic, and Smart Import was returning a catch-all "other" that the review step rejected. This spec has the model classify every question into a real topic using the visible content and what the app already knows, and treats unknowable topics as blank instead of an error.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Ctx[("Earlier analysis\nrecent sources · topic accuracy")] ==>|"context"| Ex["Extractor\nclassify each question"]
    Img(["Screenshot or PDF"]) ==> Ex
    Ex ==>|"topic counts or empty"| Rev["Review form"]
    Rev ==>|"blank allowed"| Db[("topic_result")]
    class Ex core
    class Ctx,Db store
    class Img,Rev external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **No catch-all topic in the schema:** The model must classify or return nothing, so analytics never see a fake topic.
- **Earlier analysis as context:** Recent sources with their topics and the current topic accuracy keep labels consistent across imports.
- **Blank beats wrong:** An unclassified set still counts toward scores and pacing; it just adds nothing to topic accuracy.

### Done Looks Like
- Mixed sets arrive with real topic breakdowns, and placeholder topics never block saving (`TC-001`–`TC-004`).

---

## 2. Scope

### In Scope
- Schema and prompt changes for per-question classification.
- Context passed to extraction.
- Tolerance for placeholder topics in the review form.

### Out of Scope (Non-Goals)
- Re-classifying already saved results.
- Guessing topics when nothing in the material indicates them.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Classify every question into an allowed topic | Mixed sets feed topic analytics | Closed topic enum; counts add up to the set total |
| `REQ-02` | Return an empty list when topics are unknowable | No fabricated data | Prompt rule; no catch-all value |
| `REQ-03` | Pass earlier analysis to extraction | Consistent labels | Recent sources with topics and topic accuracy appended to the request |
| `REQ-04` | Skip placeholder topics in review | Not an error for the learner | Names such as other, mixed, unknown are ignored |

---

## 4. Contract & Blueprint

### 4.1 Extraction Context

| Field | Meaning |
| :--- | :--- |
| `recent_sets` | Up to 8 recent sources with their topic counts |
| `topic_accuracy` | Up to 6 weakest topics with accuracy and question counts |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Real topics only:** Stored topic rows always come from the allowed topic list.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Topics unknowable | Set saves without topic rows | Scores and pacing still counted |
| Placeholder topic typed in review | Line ignored | No error |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`, `REQ-02`) | Inspect the schema and prompt | No catch-all topic; classify every question or return empty |
| `TC-002` (`REQ-03`) | Earlier sets exist | The request carries recent sources and topic accuracy |
| `TC-003` (`REQ-04`) | Review line `other 15/15` | Skipped; the set saves without topic rows |
| `TC-004` (`REQ-04`) | Unknown real text such as `astrology 1/2` | Still an error with guidance |
