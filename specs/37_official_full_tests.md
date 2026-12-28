# Spec 37: Official Full Tests as One Result with Scaled Scores

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `app` · Python 3.11+, FastAPI, Jinja2 |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~9 files · ~300 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `20`, `22`, `30`, `35` |
| **Supersedes** | `30 §review form` (adds a full-test block); `20 §one set per section` for full tests |

---

## 1. Overview & Design

### TL;DR
An official full practice test (for example POWERPREP) is saved as one result with all its sections and the official scaled scores, instead of one "set" per section with no score. The latest score and the score trend then update, because they read entered scaled scores (Spec 22). A test saved without scores can have them added later from its set page.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    U["Upload\nsections + score report"] ==>|"sections, full_test"| A["One analysis call"]
    A ==>|"sets of kind practice_test"| R["Review\nFull test block"]
    R ==>|"merge sections"| S[("one result,\nmany section rows,\nscaled scores")]
    S ==>|"scaled scores"| D["Latest score,\ntrend"]
    S ==>|"one card"| P["Sets tab"]
    class A,R core
    class S store
    class U,D,P external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **`practice_test` is the official full test kind:** No new type; everything else stays a practice set.
- **Merge at save:** Reviewed sets of kind `practice_test` become one result; sections are numbered per type, topics are summed, miss numbers continue across sections.
- **Scores are entered, never computed:** The review block is prefilled only from a visible score report; blank is allowed.
- **Fix later:** A set page form adds or corrects scaled scores on any entered full test.

### Done Looks Like
- A multi-section test upload saves one result and one Sets card (`TC-001`).
- Entered scaled scores change the latest score and trend (`TC-002`).
- Scores can be added afterwards (`TC-003`).

---

## 2. Scope

### In Scope
- Analysis schema and prompt for the full test, the review block, the merge at save, the scores form, scaled chips on cards.

### Out of Scope (Non-Goals)
- Converting accuracy to a scaled score, merging results already saved as separate sections, writing-section analysis.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Analysis flags a full test | Know what to merge | Sets of one official test use kind `practice_test`; optional `full_test` with name, date, scaled scores |
| `REQ-02` | Review shows a Full test block | Confirm facts | Name, date, scaled Quant, Verbal, Writing, prefilled when visible |
| `REQ-03` | Merge at save | One test, one result | All kept `practice_test` sets become one result |
| `REQ-04` | Scaled scores validated | Trustworthy trend | Quant and Verbal 130–170, Writing 0–6 in half steps |
| `REQ-05` | Add scores later | Score report arrives after | Set page form on entered tests |
| `REQ-06` | Cards show scores | At a glance | Sets card shows scaled chips when present |

---

## 4. Contract & Blueprint

### 4.1 Interfaces

| Interface | Result |
| :--- | :--- |
| `POST /log/smart/save` | Adds fields `ft_name`, `ft_date`, `ft_quant`, `ft_verbal`, `ft_writing` |
| `POST /sets/{id}/scores` | Saves scaled scores, 303 to the set page; 422 text on invalid values |

### 4.2 Merge rules

| Aspect | Rule |
| :--- | :--- |
| Sections | Numbered 1, 2, … per type in review order |
| Topics | Counts summed per topic |
| Miss numbers | Offset by the questions in earlier sections; total is the whole test |
| Label and date | From the Full test block, else the first section |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Accuracy is never turned into a scaled score.**
- **Non-test sets are saved exactly as before.**

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Scaled score out of range | Review re-renders with the error | Nothing saved |
| No scores entered | Test saved without scaled scores | Trend unchanged; add later |
| Baseline or non-test set | No scores form | Cannot be altered |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-03`) | Save two `practice_test` sections | One result, two-plus section rows, summed topics |
| `TC-002` (`REQ-04`) | Save with scaled 158 and 160 | Best scores and trend series include them |
| `TC-003` (`REQ-05`) | Post scores to a saved test | Scores stored; invalid value rejected |
| `TC-004` (`REQ-03`) | Save a practice set and a test together | Set unchanged, test merged |
| `TC-005` (`REQ-06`) | Open Sets | Card shows scaled chips |
