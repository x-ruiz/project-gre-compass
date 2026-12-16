# Spec 23: Guide Out of Coach

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+ |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~4 files · ~40 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `18`, `20` |
| **Supersedes** | `20 §2` (coach tab keeps lessons and rebuild) |

---

## 1. Overview & Design

### TL;DR
Uploads now happen only on the Log page, so the Coach tab no longer carries any study-guide controls. Adding lessons by hand and rebuilding the sheet move to the Guide page, which gets its own navigation item.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Log["Log page\nupload"] ==> G[("Study guide")]
    Gp["Guide page\nlessons · rebuild · print"] ==> G
    Co["Coach tab\nweekly review only"]
    class G store
    class Log,Gp core
    class Co external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **One home per feature:** The guide lives on its own page; the coach tab only runs the weekly review.
- **Errors stay local:** Failures from the guide form show on the Guide page.

### Done Looks Like
- No guide controls on Coach; the Guide page holds lessons, rebuild and the sheet (`TC-001`–`TC-003`).

---

## 2. Scope

### In Scope
- Remove the guide card from the Coach tab; add a Guide nav item; move the lessons form.

### Out of Scope (Non-Goals)
- Changing the analysis or storage.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Coach tab has no guide controls | Single upload path | Card removed |
| `REQ-02` | Guide page has lessons and rebuild | Manual lessons still possible | Form posts to the existing route |
| `REQ-03` | Guide errors render on the Guide page | Right context | Error banner on the page |

---

## 4. Contract & Blueprint

### 4.1 Navigation

| Item | Route |
| :--- | :--- |
| Guide | `/guide` |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Storage and analysis are unchanged.**

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Lessons form fails | Banner on the Guide page | Nothing stored |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Open `/coach` | No study guide card |
| `TC-002` (`REQ-02`) | Post a lesson from `/guide` | Stored; sheet rebuilt |
| `TC-003` (`REQ-03`) | Missing key | Banner on the Guide page, status 503 |
