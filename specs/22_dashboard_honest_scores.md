# Spec 22: Dashboard and Honest Scores

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, Anthropic SDK |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~5 files · ~240 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `03`, `21` |
| **Supersedes** | `03 §3` (dashboard layout and estimates) |

---

## 1. Overview & Design

### TL;DR
The dashboard is rebuilt around four questions: where am I, am I getting more accurate, why do I miss, and what is going well. Score cards use only entered scaled scores from full tests. Accuracy from practice sets is shown as accuracy, never converted into a predicted score.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart TB
    A["Where am I\nlatest scaled score vs target"] --- B["Accuracy\n14 days vs before"]
    B --- C["Today and this week"]
    C --- D["Why I miss\ncauses over time"]
    D --- E["What is going well"]
    class A,B,D core
    class C,E store
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **No predicted score from sets:** Book sets differ in difficulty and length, so accuracy cannot be turned into a scaled score. Only entered scaled scores count.
- **Less on screen:** Pacing tables, streak calendar and per-topic tables leave the dashboard; trophies stay on their own page.
- **Plain labels:** Each card says what it measures and from how much data.

### Done Looks Like
- The dashboard fits one screen of cards and every number says where it came from (`TC-001`–`TC-005`).

---

## 2. Scope

### In Scope
- New dashboard layout and copy.
- Removal of accuracy-to-score estimates from scores and the trajectory.

### Out of Scope (Non-Goals)
- Predicting a score from practice sets.
- Trophy changes.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Scores from scaled entries only | Honest numbers | Estimates removed from score series |
| `REQ-02` | Accuracy card | Progress signal that needs no test | Last 14 days vs the 14 before, with question count |
| `REQ-03` | Cause and strength panels | Spec 21 on the dashboard | Stacked chart and lists |
| `REQ-04` | Say when there is no score | No fake precision | Card explains scores come from full practice tests |

---

## 4. Contract & Blueprint

### 4.1 Cards

| Card | Source |
| :--- | :--- |
| Latest score | Newest entered scaled score per section, baseline, target |
| Accuracy | Practice sections in the last 14 days vs the prior 14 |
| This week | Sessions done vs planned, streak |
| Why I miss | Spec 21 cause metrics |
| Going well | Spec 21 strengths |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **No scaled score is ever derived from accuracy.**

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| No scaled score yet | Card shows baseline and an explanation | No estimate |
| No data | Empty states | Page renders |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Sets logged, no scaled score | Latest score shows baseline only |
| `TC-002` (`REQ-01`) | Scaled score entered | Shown with date |
| `TC-003` (`REQ-02`) | Two weeks of sets | Accuracy and delta correct with question count |
| `TC-004` (`REQ-03`) | Misses and strengths exist | Panels render with data |
| `TC-005` (`REQ-04`) | Fresh install | Dashboard renders empty states |
