# Spec 19: Efficiency Tips

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, Anthropic SDK |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~7 files · ~120 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `18` |
| **Supersedes** | `18 §4.2`, `18 §4.3` |

---

## 1. Overview & Design

### TL;DR
The GRE is timed, so being right slowly still costs points. The study guide now also reads the work the learner shows, including correct answers, and records faster methods with the seconds each would save, plus a short "faster methods" block on the test-day sheet.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Wk(["Shown work · timing"]) ==> An["Analyze\n(skill: efficiency review)"]
    An ==>|"tips + seconds saved"| Tip[("guide_tip")]
    An ==>|"faster_methods"| Sh[("guide_sheet")]
    Tip ==> Pg["Guide page"]
    class An core
    class Tip,Sh store
    class Wk,Pg external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Seconds, not steps:** Tips are ranked against the per-question time budget (about 105 s Quant, 90 s Verbal) so they matter on a clock.
- **Only visible work:** With no scratch work in the upload, no tips are produced; nothing is guessed.
- **Correct answers included:** A slow right answer is a tip candidate; missed questions are still never advised to skip verification.

### Done Looks Like
- A run with visible work stores tips and a faster-methods block; one without stores none (`TC-001`–`TC-005`).

---

## 2. Scope

### In Scope
- Tip schema, validation, storage, guide-page list, delete, sheet block, markdown section.

### Out of Scope (Non-Goals)
- Measuring real timing from uploads beyond what the model can read.
- Editing tips in place.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Return tips from visible work | Timed test | Tool schema `tips`; empty when no work visible |
| `REQ-02` | Validate tips | Quality | Method and faster way required; seconds saved 1–300; one retry |
| `REQ-03` | Store and show tips | Review later | `guide_tip` table, list sorted by seconds saved, delete route |
| `REQ-04` | Sheet block | Test-day use | `faster_methods` at most 6; rendered and in markdown |

---

## 4. Contract & Blueprint

### 4.1 Tip

| Field | Meaning |
| :--- | :--- |
| `question_ref`, `topic` | Where from; allowed topic or empty |
| `what_you_did`, `faster_way` | Observed path; shorter method |
| `seconds_saved` | Estimate, 1–300 |

### 4.2 Routes

| Route | Behavior |
| :--- | :--- |
| `POST /guide/tip/{id}/delete` | Removes one tip |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **No tip without visible work.**
- **Nothing partial is stored,** as in Spec 18.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Tip missing a faster way or out-of-range seconds | Retry once, then error | Nothing stored |
| No work visible | Zero tips | Entries and sheet still saved |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Model returns a tip | Stored and listed with seconds saved |
| `TC-002` (`REQ-02`) | Tip with 0 seconds | Retried, then nothing stored |
| `TC-003` (`REQ-03`) | Delete a tip | Removed from the page |
| `TC-004` (`REQ-04`) | Sheet with faster methods | Shown on `/guide` and in `/guide.md` |
| `TC-005` (`REQ-01`) | Tool schema and skill | Schema has `tips`; skill mentions the time budget |
