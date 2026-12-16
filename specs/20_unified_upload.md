# Spec 20: Unified Upload

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, Anthropic SDK |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~8 files · ~420 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `15`, `16`, `18`, `19` |
| **Supersedes** | `15 §4.2`, `18 §4.1` (upload route) |

---

## 1. Overview & Design

### TL;DR
One upload of a practice set, test or any set of questions is analyzed once. The same model call extracts the sets and topics, explains every miss, finds faster methods and lessons, and rebuilds the study guide. After a short review, everything is stored together and the files are kept.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Up(["PDF · screenshots · notes · lessons"]) ==> An["One analysis call\nskill + extraction"]
    Ctx[("Earlier sets · patterns · tips")] ==>|"context"| An
    An ==> Rv["Review draft"]
    Rv ==>|"save"| Res[("results · topics · misses with cause")]
    Rv ==> Gd[("guide entries · tips · lessons · sheet")]
    Rv ==> Fl[("kept files")]
    class An core
    class Ctx,Res,Gd,Fl store
    class Up,Rv external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **One call, one bill:** Extraction and the study-guide analysis share one request, so files are read and billed once.
- **Review before saving:** Nothing is stored until the learner confirms; discarding costs nothing more.
- **Misses drive analytics:** Each miss carries a topic and a cause, so the error charts come from the same data as the guide entries.
- **Files are evidence:** Uploaded files are kept and linked to the saved sets.

### Done Looks Like
- Upload once on the Log page and find sets, per-miss causes, tips, lessons and the updated sheet (`TC-001`–`TC-008`).

---

## 2. Scope

### In Scope
- Log-page upload form with a lessons field; unified draft; save; delete cascade.
- Coach tab drops its file upload (lessons and rebuild stay).

### Out of Scope (Non-Goals)
- A second file upload anywhere else.
- Re-analyzing saved sets.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Single analysis for sets and guide | No double upload or token spend | One tool schema with sets, misses, tips, lessons, sheet |
| `REQ-02` | Per-miss cause and deep reason | Feeds charts and guide | Each miss has topic, cause, pattern, rule; shallow reasons retried once |
| `REQ-03` | Review draft before saving | Fix model mistakes | Sets and misses editable; keep boxes |
| `REQ-04` | Store files, sets, topics, misses, guide data together | One record of the work | Rows linked by result id; deleting a set removes its guide rows |
| `REQ-05` | Learner lessons stored verbatim | Authoritative | Typed lessons and lessons found in files saved as lesson entries |
| `REQ-06` | Tolerate sparse replies | Older shape still works | Missing misses, tips or sheet are treated as empty |

---

## 4. Contract & Blueprint

### 4.1 Miss

| Field | Meaning |
| :--- | :--- |
| `topic`, `cause` | Allowed topic; one of seven causes (concept gap, method choice, misread, slip, time pressure, trap, unclear) |
| `question_ref`, `what_happened`, `deep_cause` | Where, what, the decision that failed |
| `pattern`, `trigger`, `rule` | Reusable name, cue, one-line rule |

### 4.2 Routes

| Route | Behavior |
| :--- | :--- |
| `POST /log/smart` | Files, notes, lessons; one analysis; shows the draft |
| `POST /log/smart/save` | Stores kept sets, misses, guide data and files |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Nothing stored before confirmation.**
- **One model call per upload** (plus one retry on invalid output).
- **Guide rows carry the result id** of their set.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| No key or AI failure | Message on the Log page | Nothing stored |
| Shallow reasons after retry | Error naming the misses | Nothing stored |
| Set unticked in review | Its misses are not saved | Others saved |
| Result deleted | Its misses, entries and tips removed | No orphans |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Upload with a fake model | One call; draft shows sets, misses, tips |
| `TC-002` (`REQ-02`) | Save the draft | Results, topics, error rows with causes, guide entries and sheet stored |
| `TC-003` (`REQ-03`) | Draft with files | Files linked to the saved sets |
| `TC-004` (`REQ-04`) | Typed and found lessons | Stored verbatim as lesson entries |
| `TC-005` (`REQ-05`) | Shallow reason twice | 502; nothing stored |
| `TC-006` (`REQ-06`) | Untick a set | Its misses and rows absent |
| `TC-007` (`REQ-07`) | Delete a result | Its error, entry and tip rows removed |
| `TC-008` (`REQ-03`) | Reply without misses or sheet | Draft and save still work |
