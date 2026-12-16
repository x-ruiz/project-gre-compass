# Spec 18: Study Guide

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, Anthropic SDK |
| **Archetype / Tier** | HTTP Service (local) · Full Spec (`10–15 TCs`) |
| **Footprint (est.)** | ~9 files · ~520 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `07`, `15`, `16` |

---

## 1. Overview & Design

### TL;DR
The coach tab accepts PDFs or screenshots of questions plus the learner's own written lessons. A reusable skill (`gre-study-guide`, in the AI playground repo) tells the model how to find the deep reason each question was missed, and the app stores the findings and an ongoing one-page test-day reference sheet.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    In(["PDFs · screenshots · my lessons"]) ==> Co["Coach tab\nanalyze"]
    Sk[["Skill: gre-study-guide\n(vendored copy)"]] ==>|"system prompt"| Co
    Old[("Stored entries")] ==>|"existing patterns"| Co
    Co ==>|"entries + lessons + sheet"| Db[("guide_entry\nguide_sheet")]
    Db ==> Pg["Guide page\nprintable · markdown"]
    class Co core
    class Old,Db store
    class In,Sk,Pg external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Skill is the source of truth for method:** The root-cause rules live in `skills/gre-study-guide/SKILL.md`; the app ships a vendored copy (projects stay self-contained) and a test fails if the two drift when both are present.
- **Patterns, not incidents:** Every entry carries a reusable pattern name; the model sees existing patterns and must reuse them, so counts show what really repeats.
- **Learner lessons are authoritative:** Typed lessons are stored verbatim and never rewritten by the model.
- **Sheet is rebuilt, entries are kept:** Each analysis regenerates the sheet from all stored entries, so deleting a wrong entry and rebuilding fixes the sheet.
- **Originals not kept:** Uploaded files are analyzed and discarded; entries cite a question reference instead.

### Done Looks Like
- Upload a PDF with notes, get root-cause entries and an updated sheet, then print or download it (`TC-001`–`TC-010`).

---

## 2. Scope

### In Scope
- Analysis of up to 4 files (images or PDF, existing limits) with optional lesson text.
- Entry and sheet storage, guide page, markdown download, entry delete, rebuild without new input.
- Coach tab form and link.

### Out of Scope (Non-Goals)
- Keeping the uploaded files.
- Generating practice questions or storing question text.
- Editing entries in place (delete and re-run instead).

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Analyze uploads and lessons with the skill | Deep causes, not symptoms | Skill body is the system prompt; structured output schema |
| `REQ-02` | Reject shallow causes | Surface reasons give no rule | Cause text such as "added wrong" or "careless" fails validation with one retry |
| `REQ-03` | Reuse existing patterns | Counts reveal repeats | Existing pattern names are sent with the request |
| `REQ-04` | Store lessons verbatim | The learner's words win | Lessons saved as entries of kind lesson |
| `REQ-09` | Capture lessons written inside the uploads | Learners annotate their PDFs | `lessons_found` returned verbatim and stored as lesson entries |
| `REQ-05` | Rebuild the sheet every run | Sheet stays consistent | Stored sheet versions; latest shown |
| `REQ-06` | Show and download the sheet | Test-day use | Guide page (print stylesheet) and markdown download |
| `REQ-07` | Delete an entry, rebuild without input | Fix wrong analysis | Delete route; analyze with empty input rebuilds from stored entries |
| `REQ-08` | Meter and bound the call | Cost and safety | Existing file limits; usage recorded under its own purpose |

---

## 4. Contract & Blueprint

### 4.1 Routes

| Route | Behavior |
| :--- | :--- |
| `POST /coach/guide` | Multipart `files`, `lessons`; analyzes and redirects to `/guide` |
| `GET /guide` | Sheet, pattern counts, entry list |
| `GET /guide.md` | Sheet as a markdown download |
| `POST /guide/entry/{id}/delete` | Removes one entry |

### 4.2 Entry

| Field | Meaning |
| :--- | :--- |
| `kind` | `mistake` or `lesson` |
| `question_ref`, `topic` | Where it came from; allowed topic or empty |
| `what_happened`, `deep_cause` | Observable behavior; the decision that failed |
| `pattern`, `trigger`, `rule` | Reusable name; what to notice; one imperative sentence |

### 4.3 Sheet

| Block | Limit |
| :--- | :--- |
| `top_rules` | At most 8 |
| `before_each_question` | At most 4 |
| `by_pattern` | Pattern, trigger, rule, example; counts added by the app |
| `formulas`, `pacing` | Short lines |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Stored topics are allowed topics** or empty.
- **Nothing partial is stored:** an entire analysis saves or none of it does.
- **Counts come from stored entries**, never from the model.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| No key | Clear message on the coach tab | Nothing stored |
| Shallow cause after retry | Error naming the offending entries | Nothing stored |
| No input and no entries | Message asking for a file or lessons | Nothing stored |
| Bad file type or size | Existing import errors | Nothing stored |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Upload with a fake model | Request carries the skill text and the file; entries and sheet stored |
| `TC-002` (`REQ-02`) | Cause "added wrong" | Retry with the problem listed; second failure stores nothing |
| `TC-003` (`REQ-03`) | Existing pattern `simplify-late` | Request lists it; counts show it twice after a second run |
| `TC-004` (`REQ-04`) | Lessons text with two lines | Two lesson entries with the same wording |
| `TC-005` (`REQ-05`) | Two runs | Two sheet rows; guide page shows the latest |
| `TC-006` (`REQ-06`) | `GET /guide.md` | Markdown with rules and pattern counts |
| `TC-007` (`REQ-07`) | Delete entry then rebuild with no input | Entry gone; new sheet built from the rest |
| `TC-008` (`REQ-07`) | No input, no entries | 422 with guidance; nothing stored |
| `TC-009` (`REQ-08`) | Run completes | Usage recorded as `submit_guide` |
| `TC-010` (`REQ-01`) | Skill drift | Vendored skill equals the AI playground copy when both exist |
| `TC-012` (`REQ-09`) | Model returns `lessons_found` | Stored as lesson entries, same wording |
| `TC-011` (`REQ-01`) | Missing key | 503 on the coach tab, nothing stored |
