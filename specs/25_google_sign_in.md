# Spec 25: Google Sign-In and Per-User Data

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `app` · Python 3.11+, FastAPI, SQLite, Google OAuth 2.0 / OpenID Connect |
| **Archetype / Tier** | HTTP Service · Full Spec (`10–15 TCs`) |
| **Footprint (est.)** | ~10 files · ~600 changed lines (budget: ≤ 15 files, ≤ 800 lines) |
| **Depends On** | `01`, `13`, `16` |
| **Supersedes** | `01 §3` (single anonymous user) |

---

## 1. Overview & Design

### TL;DR
People sign in with Google. Each Google account gets its own private database, uploads and backups, so profiles, plans, logs, guide entries and AI usage never mix. With no Google client configured, the app runs exactly as before as a single local user.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    B(["Browser"]) ==>|"sign in"| G[["Google\nOAuth / OIDC"]]
    G ==>|"code"| Cb["Callback\nverify state · claims"]
    Cb ==> Ss["Signed session cookie"]
    Ss ==> Mw["Request gate\nresolve account"]
    Mw ==> Ta[("Account A\ngre.db · uploads")]
    Mw ==> Tb[("Account B\ngre.db · uploads")]
    Reg[("accounts.db")] -.-> Mw
    class Cb,Mw core
    class Ta,Tb,Reg store
    class B,G,Ss external
    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
```

### Key Design Decisions
- **One database per account:** Isolation is physical, not a `user_id` column, so no query can leak across accounts and existing code and migrations stay unchanged.
- **Standard code flow, no new auth library:** The authorization code flow with `state` and `nonce`; the ID token comes straight from Google's token endpoint over TLS and its issuer, audience, expiry, nonce and verified email are checked.
- **Stateless signed session:** An HMAC-signed, HttpOnly, SameSite=Lax cookie holds the account id; the signing key is generated once and stored with mode 600.
- **Opt-in:** Sign-in turns on only when a Google client ID is configured, so local single-user use keeps working.
- **Optional allowlist:** A list of emails can restrict who may create an account.
- **Adopt, never move:** The first account to sign in receives a copy of any pre-login data; the originals stay in place.

### Done Looks Like
- Two Google accounts see separate data, and nobody gets in without signing in (`TC-001`–`TC-013`).

---

## 2. Scope

### In Scope
- Login page, Google redirect and callback, session cookie, logout, request gate.
- Account registry, per-account data directory and database, legacy adoption, allowlist.
- Per-account background plan job and AI usage metering.
- CLI reset for a chosen account.

### Out of Scope (Non-Goals)
- Other identity providers, passwords, roles, sharing between accounts.
- Hosting on a public network (the server stays on loopback).
- Deleting accounts or their data.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Require sign-in when configured | Protect data | Gate redirects unauthenticated page requests to `/login`; `/health`, `/static` and auth routes stay public |
| `REQ-02` | Start Google sign-in safely | Prevent login CSRF | Random `state` and `nonce` kept in a short-lived signed cookie |
| `REQ-03` | Verify the callback | Trust only Google | State match, code exchange, then issuer, audience, expiry, nonce, verified email checks |
| `REQ-04` | Separate data per account | Privacy | Account id maps to its own directory with `gre.db`, uploads, backups |
| `REQ-05` | Sign out and reject tampering | Session safety | Logout clears the cookie; a bad signature means signed out |
| `REQ-06` | Optional email allowlist | Limit access | Emails not listed get 403 and no account |
| `REQ-07` | Adopt pre-login data once | Keep existing work | Copy legacy data into the first account only |
| `REQ-08` | Keep jobs and metering per account | No cross-talk | Plan job state and usage sink resolve to the starting account |
| `REQ-09` | Local mode unchanged | No forced setup | No client ID means no login and the original data directory |
| `REQ-10` | Reset a chosen account from the CLI | Maintenance | `reset --email` selects the account directory |

---

## 4. Contract & Blueprint

### 4.1 Configuration

| Variable | Meaning |
| :--- | :--- |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | OAuth web client; presence turns sign-in on |
| `GRE_BASE_URL` | Public base URL for the redirect (default `http://127.0.0.1:` + port) |
| `GRE_ALLOWED_EMAILS` | Optional comma-separated allowlist |

### 4.2 Routes

| Route | Behavior |
| :--- | :--- |
| `GET /login` | Page with the Google button |
| `GET /auth/google` | Redirect to Google (scopes `openid email profile`) |
| `GET /auth/callback` | Verifies and signs in, then redirects to `/` |
| `POST /auth/logout` | Clears the session |

### 4.3 Account Registry

| Column | Meaning |
| :--- | :--- |
| `sub` | Google subject, primary key |
| `email`, `name` | Display only |
| `dir` | Directory name derived from a hash of `sub` |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Every request resolves to exactly one account or is rejected** when sign-in is on.
- **An account's code paths only open its own directory.**
- **Secrets stay out of git:** client secret from the environment, signing key under `data/`.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| State missing or wrong | 400, no session | Nothing created |
| Claims invalid or email unverified | 403 | Nothing created |
| Email not allowed | 403 | No account |
| Google unreachable | 502 message on the login page | No session |
| Tampered or expired cookie | Treated as signed out | Redirect to login |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Sign-in on, no session | `/` redirects to `/login`; `/health` is 200 |
| `TC-002` (`REQ-02`) | `GET /auth/google` | Redirect to Google with state, nonce, client id, redirect URI, scopes; signed cookie set |
| `TC-003` (`REQ-03`) | Valid state and claims | Session set, account created, redirect to `/` |
| `TC-004` (`REQ-03`) | Wrong state | 400, no session |
| `TC-005` (`REQ-03`) | Wrong audience, expired, bad nonce, or unverified email | 403 each, no account |
| `TC-006` (`REQ-06`) | Email outside the allowlist | 403, no account |
| `TC-007` (`REQ-04`) | Account A imports a profile; account B opens `/` | B has no profile; A's data untouched |
| `TC-008` (`REQ-05`) | Logout | Session cleared; `/` redirects again |
| `TC-009` (`REQ-05`) | Tampered cookie | Signed out |
| `TC-010` (`REQ-07`) | Legacy data exists | First account gets a copy; second account starts empty; originals remain |
| `TC-011` (`REQ-09`) | No client id | No login needed; data in the original directory |
| `TC-012` (`REQ-08`) | A runs a plan job; B reads usage | Usage recorded in A's database only |
| `TC-013` (`REQ-04`) | B requests A's upload name | 404 |
