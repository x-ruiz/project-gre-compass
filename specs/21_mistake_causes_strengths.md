# Spec 21: Mistake Causes and Strengths

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, Anthropic SDK |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~6 files · ~260 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `14`, `20` |
| **Supersedes** | `03 §4.2` (error classes) |

---

## 1. Overview & Design

### TL;DR
Every miss is stored with a cause, not just a count. The dashboard shows how many misses come from each cause over time, and the flip side: topics you do well in, topics that are improving, and causes that are shrinking.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Er[("error_entry\n+ cause")] ==> M["Cause metrics"]
    Tr[("topic_result")] ==> S["Strength metrics"]
    M ==> D["Dashboard\nwhy I miss · what works"]
    S ==> D
    class M,S core
    class Er,Tr store
    class D external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Seven causes:** Didn't know how, slow or wrong method, misread, calculation slip, out of time, trap answer, unclear.
- **Legacy rows keep working:** Old content, careless and time-out rows map to a cause when none is stored.
- **Strengths are explicit:** Topics at 80% or better with enough questions, improving topics, and shrinking causes are listed by name.

### Done Looks Like
- A stacked weekly chart by cause, a share-of-misses list, and a short list of what is going well (`TC-001`–`TC-005`).

---

## 2. Scope

### In Scope
- Cause column, mapping, metrics, charts.
- Legacy shorthand and quick sets still produce causes.

### Out of Scope (Non-Goals)
- Cause analysis of old data beyond the legacy mapping.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Store a cause per miss | Show why, not just how many | `error_entry.cause`; legacy type mapped when empty |
| `REQ-02` | Cause counts per week and overall | Graph of mistakes by reason | Metrics over stored rows |
| `REQ-03` | Strengths list | Show what works | Topics ≥ 80% over ≥ 8 questions, improving topics, causes down week over week |
| `REQ-04` | Keep the old error type | Existing views and trophies | Cause maps back to content, careless or time-out |

---

## 4. Contract & Blueprint

### 4.1 Causes

| Cause | Legacy type |
| :--- | :--- |
| `concept_gap` | content_gap |
| `method_choice`, `trap`, `unclear` | content_gap |
| `misread`, `slip` | careless |
| `time_pressure` | time_out |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Every error row resolves to one cause.**

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Unknown cause value | Rejected in review | Nothing stored |
| No misses yet | Empty-state message | No chart errors |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Save misses with causes | Cause stored; legacy type derived |
| `TC-002` (`REQ-01`) | Legacy row without cause | Counted under its mapped cause |
| `TC-003` (`REQ-02`) | Two weeks of misses | Weekly counts per cause correct |
| `TC-004` (`REQ-03`) | Topic at 85% over 10 questions | Listed as a strength |
| `TC-005` (`REQ-03`) | Cause fell week over week | Listed as improving |
