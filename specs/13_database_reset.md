# Spec 13: Database Reset

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `gre-study-tool/app` · Python 3.11+, SQLite |
| **Archetype / Tier** | HTTP Service (local) · Mini-Spec (`5–10 TCs`) |
| **Footprint (est.)** | ~4 files · ~220 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `01` |

---

## 1. Overview & Design

### TL;DR
Starting over should be one safe step. This spec adds a reset that always backs up the database first, with two scopes: logged data only (profile and plan kept, baseline re-seeded) or everything. It is available from the command line and from the Profile page behind a typed confirmation.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Ask(["Reset request\nCLI or Profile page"]) ==>|"typed confirmation"| Guard["Guard\nscope + confirm"]
    Guard ==>|"first"| Bak[("backups/\ngre-timestamp.db")]
    Guard ==>|"then"| Wipe["Wipe by scope"]
    Wipe ==> Db[("gre.db")]
    class Guard,Wipe core
    class Bak,Db store
    class Ask external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **Backup before wipe:** A reset is never the only copy; the backup uses SQLite's online backup API so it is consistent.
- **Two scopes:** Most resets want clean logs but the same profile and plan.
- **Typed confirmation:** The UI needs the word RESET, so a stray click cannot erase data.

### Done Looks Like
- Reset logs or everything, with a backup file and clear messages (`TC-001`–`TC-007`).

---

## 2. Scope

### In Scope
- `gre-tool reset` with `--scope` and `--yes`.
- `POST /admin/reset` with typed confirmation.
- Consistent backup before every reset, including uploaded files.
- Baseline re-seed after a logs-only reset.

### Out of Scope (Non-Goals)
- Restoring from a backup in the UI.
- Deleting old backups.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Reset the database by scope | Start fresh safely | Scope `logs` or `all`; see §4 |
| `REQ-02` | Back up first | Never lose the only copy | Online backup into `backups/` named by timestamp; uploads moved alongside |
| `REQ-03` | Require confirmation | Prevent accidents | CLI `--yes` or prompt; UI field must equal RESET |
| `REQ-04` | Keep profile and plan on a logs reset | Common case | Clear log tables, re-import the stored profile to re-seed the baseline |
| `REQ-05` | Report what happened | Trust | Message names the backup path |

---

## 4. Contract & Blueprint

| Scope | Clears | Keeps |
| :--- | :--- | :--- |
| `logs` | results, sections, topic results, errors, sessions, trophies, artifacts, coach reports | profile (baseline re-seeded), plans |
| `all` | everything above plus profile and plans | schema |

| Endpoint | Auth | Idempotency | Errors |
| :--- | :--- | :--- | :--- |
| `POST /admin/reset` | none (loopback) | repeatable | `422` wrong scope or confirmation |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Backup precedes wipe:** If the backup fails, nothing is deleted.
- **Schema kept:** A reset never drops tables or lowers the schema version.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Backup cannot be written | Abort with the error | Nothing deleted |
| Wrong confirmation or scope | `422` | Nothing deleted |
| Logs reset without a profile | Only clears logs | No baseline re-seed |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Reset logs after logging data | Logs empty, profile and plan intact, baseline re-seeded |
| `TC-002` (`REQ-01`) | Reset everything | Profile, plans, and logs gone, schema intact |
| `TC-003` (`REQ-02`) | Inspect the backup | Backup file opens and holds the pre-reset rows |
| `TC-004` (`REQ-03`) | Wrong confirmation text | `422` and zero changes |
| `TC-005` (`REQ-02`) | Backup failure | Nothing deleted |
| `TC-006` (`REQ-04`) | Logs reset with a stored profile | Seed baseline matches the profile again |
| `TC-007` (`REQ-05`) | Run the CLI | Output names the backup path |
