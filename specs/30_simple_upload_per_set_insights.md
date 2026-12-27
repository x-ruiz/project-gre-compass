# Spec 30: Simple Upload Review and Per-Set Insights

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `app` · Python 3.11+, FastAPI, Jinja2 |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~9 files · ~520 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `20`, `24`, `28`, `29` |
| **Supersedes** | `20 §review form`, `29 §4.3` |

---

## 1. Overview & Design

### TL;DR
Uploading is three labeled steps, and the review screen only asks you to confirm facts: set name, date, counts and the topic breakdown. Why each question was missed is decided by the model, saved without editing, and shown on the Insights page, which now has two tabs: one set at a time, and across all sets.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    U["Upload\n3 steps"] ==>|"files, notes"| A["One analysis call"]
    A ==>|"sets, topics, misses"| R["Review\nfacts only"]
    R ==>|"confirmed sets"| S[("result, error_entry,\nguide_entry")]
    S ==>|"one set"| P["Insights: By set"]
    S ==>|"all sets"| O["Insights: Overview"]
    class A,R core
    class S store
    class U,P,O external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Facts only in review:** Name, date, counts and topic rows are editable; the model's reasons are carried through unedited.
- **Reasons live on Insights:** Each miss's cause, what happened, deep reason and rule show under its set. Wrong analyses are still corrected through re-assess (Spec 24).
- **Topic counts never block a save by surprise:** A topic breakdown that cannot fit its set is dropped at analysis time, and review shows topics as rows with the totals beside them.
- **Manual entry stays, tucked away:** The hand-entry forms sit behind one collapsed section.

### Done Looks Like
- A topic list that does not add up no longer stops a normal upload (`TC-001`, `TC-002`).
- The review screen has no reason fields (`TC-003`, `TC-004`).
- Insights shows a per-set tab and an overview tab (`TC-005`–`TC-008`).

---

## 2. Scope

### In Scope
- Three-step upload form and a facts-only review screen with topic rows.
- Normalizing topic breakdowns at analysis time.
- Insights tabs: By set, Overview.

### Out of Scope (Non-Goals)
- Editing a miss's reasons in review (use re-assess).
- Changes to the analysis prompt or stored schema.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Drop an unusable topic breakdown | Do not block an upload on model arithmetic | Topics whose totals exceed the set, or whose correct exceeds total, are cleared with a note |
| `REQ-02` | Three labeled upload steps | Make the form obvious | Graded work, question PDFs, notes; lessons are optional and folded |
| `REQ-03` | Review shows facts only | Reasons belong to the model | Editable name, date, counts, topic rows; misses shown as read-only chips |
| `REQ-04` | Misses saved unedited | Keep the analysis intact | Hidden fields carry each miss through save |
| `REQ-05` | Insights tab per set | See what went wrong in one set | List of sets, then position strip, each miss with reasons, tips, files |
| `REQ-06` | Insights overview tab | Cross-set patterns | The existing overview content |
| `REQ-07` | Clear logged sets on request | Start clean | Reset with backup, then uploaded files removed |

---

## 4. Contract & Blueprint

### 4.1 Interfaces

| Interface | Result |
| :--- | :--- |
| `GET /insights` | Overview tab |
| `GET /insights?view=sets` | Newest set selected |
| `GET /insights?view=sets&set={id}` | That set's detail |

### 4.2 Per-set detail

| Block | Content |
| :--- | :--- |
| Header | Name, date, kind, score, minutes, seconds per question |
| Position strip | One cell per question; misses coloured by cause, numbered when known |
| Misses | Question, topic, cause, what happened, deep reason, rule |
| Tips and files | Efficiency tips for that set; graded and question PDF links |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Review never edits a miss's reasons.**
- **An empty topic breakdown is valid.**

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Topic totals exceed the set | Breakdown cleared at analysis | Draft still reviewable |
| Set id unknown | First set shown | No error page |
| No sets yet | Empty-state message | Overview still renders |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Model returns topics summing above the set | Draft built, topics empty |
| `TC-002` (`REQ-01`) | Valid topics | Kept as returned |
| `TC-003` (`REQ-03`) | Open a draft | No reason inputs, miss chips shown |
| `TC-004` (`REQ-04`) | Save a draft | Misses stored with the model's reasons |
| `TC-005` (`REQ-05`) | Open By set | Sets listed, newest detail shown |
| `TC-006` (`REQ-05`) | A set with numbered misses | Strip marks the right cells |
| `TC-007` (`REQ-06`) | Open the overview | Existing overview content shown |
| `TC-008` (`REQ-02`) | Open Log | Three upload steps present |
