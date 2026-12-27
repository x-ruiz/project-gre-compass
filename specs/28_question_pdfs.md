# Spec 28: Question PDFs per Set

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `app` · Python 3.11+, FastAPI, SQLite |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~6 files · ~260 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `15`, `16`, `20` |
| **Supersedes** | None |

---

## 1. Overview & Design

### TL;DR
The upload form takes a second group of files: the question PDFs for the sets being logged. They are shown to the model in the same single call, so causes are judged against the real questions, and they are stored with each saved set. A logged set can also get question PDFs added later without any model call.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    W["Graded work\nfiles"] ==> A["One analysis call"]
    Q["Question PDFs"] ==> A
    A ==> R["Review and save"]
    Q -. stored .-> U[("uploads/")]
    R ==> S[("artifact\nquestion_path")]
    L["Add later\nno model call"] -.-> S
    class A,R core
    class S,U store
    class W,Q,L external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **One call, not two:** Question PDFs ride in the same request as the graded work; the prompt says which files are which.
- **Separate from graded work:** Stored in their own column so the feed can label them and the analysis never mistakes them for answers.
- **Attach later is free:** Adding a PDF to an old set stores the file only and never calls the model.
- **No copying into the guide:** Question content is never written into the sheet, tips or lessons; the existing reference-only rule stands.

### Done Looks Like
- Question PDFs uploaded with a set are stored, linked to every saved set from that upload, and shown as links on the set (`TC-001`–`TC-005`).

---

## 2. Scope

### In Scope
- A `Question PDFs` file input on the upload form, sent with the graded work.
- Same file limits as graded work, counted together.
- Stored files linked to each saved set and listed in Recent work.
- Add or remove question PDFs on an existing set (no model call).

### Out of Scope (Non-Goals)
- Reading question text into the database.
- Per-question page mapping.
- Question PDFs for seeded baseline rows.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Accept question PDFs with an upload | Judge misses against the real question | Second file field, PDF only, shared limits |
| `REQ-02` | Tell the model which files are questions | Avoid treating questions as graded work | Prompt names the count and order of each group |
| `REQ-03` | Store and link them to saved sets | Find the PDF for any set later | `artifact.question_path`; copied to each set from one upload |
| `REQ-04` | Show and manage them on a set | See and fix what is attached | Links in Recent work; add and remove routes, no model call |
| `REQ-05` | Clean up on delete | No orphan files | Deleting a set or discarding a draft removes its uploads unless another set from the same upload still uses them |

---

## 4. Contract & Blueprint

### 4.1 Interfaces

| Interface | Input | Result |
| :--- | :--- | :--- |
| `POST /log/smart` | Graded files plus `question_files` | Draft; question files stored with it |
| `POST /log/result/{id}/questions` | One or more PDFs | Files stored on that set; no model call |
| `POST /log/result/{id}/questions/{name}/delete` | File name | File removed from set and disk |

### 4.2 Storage

| Name | Type | Rule |
| :--- | :--- | :--- |
| `artifact.question_path` | newline-joined file names | Added by migration 13; empty when none |

### 4.3 Limits

| Limit | Value |
| :--- | :--- |
| Files per upload (both groups) | Existing import cap |
| Question files | PDF only; existing size and page caps |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Question PDFs are never sent as graded work** and never copied into guide text.
- **Nothing is stored when analysis fails.**

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| A question file is not a PDF | Rejected with a message | Nothing stored |
| Total files exceed the cap | Rejected | Nothing stored |
| Analysis fails | Error shown | No files kept |
| Add-later file invalid | Rejected | Set unchanged |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Upload graded work plus a question PDF | One model call; both groups sent |
| `TC-002` (`REQ-02`) | Inspect the prompt | Names how many files are questions |
| `TC-003` (`REQ-03`) | Save a two-set upload | Both sets list the question PDF |
| `TC-004` (`REQ-04`) | Add a PDF to a saved set | Linked, zero model calls |
| `TC-005` (`REQ-04`) | Non-PDF as question file | Rejected, nothing stored |
| `TC-006` (`REQ-05`) | Delete a set | Its uploads are removed from disk |
