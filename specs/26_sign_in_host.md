# Spec 26: Sign-In Host and Diagnostics

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `app` · Python 3.11+, FastAPI |
| **Archetype / Tier** | HTTP Service · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~3 files · ~40 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `25` |
| **Supersedes** | `25 §5` (failure modes for the callback) |

---

## 1. Overview & Design

### TL;DR
Sign-in cookies belong to one host, and `localhost` and `127.0.0.1` are different hosts. Opening the app on the wrong one made the Google callback arrive without its cookie and fail with a vague message. With sign-in on, the app now sends browsers to the registered host and says exactly why a callback failed.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    B(["Browser on localhost"]) ==>|"GET"| G["Gate"]
    G ==>|"307"| R(["Registered host\n127.0.0.1"])
    R ==> OK["Cookie and callback share a host"]
    class G core
    class OK store
    class B,R external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Redirect, don't reject:** A GET on another host is redirected (307) to the same path on the registered base URL.
- **Health stays open:** `/health` is exempt.
- **Plain reasons:** Missing cookie, state mismatch and Google errors each get their own message.

### Done Looks Like
- Opening the wrong host lands on the right one, and failures say why (`TC-001`, `TC-002`).

---

## 2. Scope

### In Scope
- Host redirect with sign-in on; specific callback messages.

### Out of Scope (Non-Goals)
- Multiple registered hosts.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Redirect other hosts to the base URL | Cookie and callback must share a host | Gate compares the Host header with the base URL |
| `REQ-02` | Specific callback errors | Faster fixes | Distinct text for Google error, missing cookie, state mismatch |

---

## 4. Contract & Blueprint

### 4.1 Messages

| Condition | Message gist |
| :--- | :--- |
| Google returned `error` | Names the error |
| No valid sign-in cookie | Open the app at the registered address |
| State differs | Start again from the login page |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Only GET requests are redirected;** local mode is untouched.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Wrong host | 307 to the registered host | No session created |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | GET with another Host header | 307 to the base URL path; `/health` stays 200 |
| `TC-002` (`REQ-02`) | Callback without cookie, wrong state, Google error | Each shows its own message |
