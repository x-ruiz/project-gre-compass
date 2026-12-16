# Spec 16: PDF Import and AI Usage

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, Anthropic SDK |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~7 files · ~300 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `15` |

---

## 1. Overview & Design

### TL;DR
Graded work often arrives as one PDF, and AI calls cost money. This spec lets Smart Import accept a single PDF of graded work, and adds a usage meter that records tokens and an estimated cost for every AI call so spend is never a surprise.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Pdf(["PDF or images"]) ==>|"size and page caps"| Ex["Extractor\nuser API key"]
    Ex ==>|"tokens in and out"| Use[("ai_usage\nper call")]
    Use ==>|"totals + estimate"| UI["Profile page\nusage meter"]
    class Ex core
    class Use store
    class Pdf,UI external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Caps before spend:** A PDF over the page or size cap is rejected before any API call.
- **Estimate from real token counts:** The API reports tokens for each call; cost is computed locally from a price table, labeled an estimate.
- **No question text needed:** Extraction reads graded results; questions are not required.

### Done Looks Like
- A PDF imports like images, and every AI call appears in the usage meter (`TC-001`–`TC-007`).

---

## 2. Scope

### In Scope
- PDF acceptance in Smart Import with size and page caps.
- Per-call usage records and a summary on the Profile page.

### Out of Scope (Non-Goals)
- Spending limits or blocking calls by budget.
- Exact billing; the meter is an estimate.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Accept one PDF in Smart Import | Work often comes as a PDF | Detect by content; send as a document block |
| `REQ-02` | Cap PDF size and pages | Control cost | Reject over 10 MB or 30 pages before any call |
| `REQ-03` | Serve and show PDFs as evidence | Keep the original | Safe-name route; link in the feed |
| `REQ-04` | Record usage per AI call | Visible spend | Tokens in and out, model, and purpose stored |
| `REQ-05` | Estimate cost | Answer "how much" | Local price table; unknown models show no estimate |
| `REQ-06` | Show a usage summary | No surprises | Totals and by-purpose on the Profile page |

---

## 4. Contract & Blueprint

### 4.1 Limits

| Item | Limit |
| :--- | :--- |
| Image | 5 MB each, up to 4 per import |
| PDF | 10 MB and 30 pages, counted with images toward the 4-file limit |

### 4.2 Usage Record

| Field | Meaning |
| :--- | :--- |
| `created_at`, `purpose` | When, and which call (outline, week, import, coach) |
| `model` | Model used |
| `input_tokens`, `output_tokens` | From the API response |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Rejected files cost nothing:** Cap checks run before the API call.
- **Estimate only:** The meter never claims to be a bill.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| PDF over the caps | `422` naming the cap | No API call, nothing stored |
| Unknown model in the price table | Tokens shown without a cost | No error |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Upload a PDF | Sent as a document block; draft shown |
| `TC-002` (`REQ-02`) | PDF over 30 pages | `422`; no API call |
| `TC-003` (`REQ-03`) | Save a set from a PDF | Feed links the PDF and the file is served |
| `TC-004` (`REQ-04`) | One AI call | One usage row with token counts |
| `TC-005` (`REQ-05`) | Known and unknown models | Cost computed and omitted respectively |
| `TC-006` (`REQ-06`) | Open the Profile page | Totals and by-purpose rows shown |
| `TC-007` (`REQ-01`) | Mixed PDF and images | Both sent in one request |
