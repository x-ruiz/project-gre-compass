# Spec 29: Mistake Position and Insights

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `app` · Python 3.11+, FastAPI, SQLite |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~8 files · ~420 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `20`, `21`, `28` |
| **Supersedes** | None |

---

## 1. Overview & Design

### TL;DR
Each miss now records its question number. A new Insights page shows where in a set mistakes happen (early, middle, late) and why, plus timed versus untimed accuracy, pace versus accuracy, the dominant cause per weak topic, and how often a miss follows another miss.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    A["Upload analysis"] ==>|"question number"| E[("error_entry\nq_number, q_total")]
    E ==>|"thirds"| P["Position buckets"]
    E ==>|"adjacent"| B["Back-to-back misses"]
    T[("section_result")] ==>|"seconds, kind"| K["Timed vs untimed\nPace vs accuracy"]
    E ==>|"topic, cause"| C["Topic x cause"]
    P ==>|"rates"| I["Insights page"]
    B ==>|"share"| I
    K ==>|"accuracy"| I
    C ==>|"top topics"| I
    class A,P,B,K,C core
    class E,T store
    class I external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Thirds, not exact positions:** Early, middle and late thirds of each set give enough counts to say something.
- **Rates, not counts:** Miss rate per bucket divides by the questions in that bucket, so a long set does not look worse.
- **Honest sample sizes:** A sentence-level insight appears only past a minimum number of misses; below it the chart shows with a "not enough data" note.
- **Its own page:** The dashboard stays small; the new page is linked from it.

### Done Looks Like
- Misses carry a question number and set size; the Insights page charts miss rate by position with causes, and lists plain-language findings (`TC-001`–`TC-007`).

---

## 2. Scope

### In Scope
- Question number per miss from the analysis, editable in review.
- Position, timing, topic-by-cause and back-to-back metrics.
- An Insights page with charts and findings.

### Out of Scope (Non-Goals)
- Predicting scores or schedules from position.
- Backfilling position for past misses.
- Per-question timing.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Store question number and set size per miss | Locate mistakes within a set | `error_entry.q_number`, `q_total`; model returns the number, review can fix it |
| `REQ-02` | Miss rate by third, split by cause | See early versus late errors and why | Only sets whose misses all have numbers count |
| `REQ-03` | Timed versus untimed accuracy | Show whether the clock hurts | Group sets by kind |
| `REQ-04` | Pace versus accuracy | Show whether speed costs points | Seconds per question against the budget |
| `REQ-05` | Dominant cause per weak topic | Point at what to fix per topic | Top topics by misses with their most common cause |
| `REQ-06` | Back-to-back misses | Detect spirals after one error | Share of misses next to another miss in the same set |
| `REQ-07` | Plain findings with thresholds | Readable takeaways | Sentence only past the minimum sample |

---

## 4. Contract & Blueprint

### 4.1 Storage

| Name | Type | Rule |
| :--- | :--- | :--- |
| `error_entry.q_number` | integer, nullable | 1-based question number; null when unknown |
| `error_entry.q_total` | integer, nullable | Questions in that set section |

### 4.2 Metrics

| Metric | Definition |
| :--- | :--- |
| Position bucket | `floor(3 × (number − 1) ÷ total)`, capped at 2 |
| Miss rate | Misses in bucket ÷ questions in bucket, over eligible sets |
| Eligible set | Every recorded miss has a number |
| Back-to-back | Misses whose number is adjacent to another miss in the set |
| Minimum sample | 8 numbered misses for position; 5 for back-to-back; 3 per topic; 10 questions per accuracy group |

### 4.3 Interfaces

| Interface | Result |
| :--- | :--- |
| `GET /insights` | Charts and findings |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Unknown positions are excluded, never guessed.**
- **No finding is shown below its minimum sample.**

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| No misses with numbers | Empty-state note | No chart errors |
| Number above set size | Stored as unknown | Metrics ignore it |
| Model omits the number | Left blank in review | Row still saves |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Save misses with numbers | `q_number` and `q_total` stored |
| `TC-002` (`REQ-02`) | Misses concentrated late | Late bucket rate highest, cause split correct |
| `TC-003` (`REQ-02`) | A set with an unnumbered miss | Excluded from position rates |
| `TC-004` (`REQ-03`, `REQ-04`) | Timed and untimed sets | Accuracy per group and pace group correct |
| `TC-005` (`REQ-05`, `REQ-06`) | Adjacent misses | Back-to-back share and topic cause correct |
| `TC-006` (`REQ-07`) | Few misses | No sentence shown |
| `TC-007` (`REQ-07`) | Page request | `/insights` renders with and without data |
