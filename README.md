# GRE Compass

> Graduated from `playground-software-engineering/gre-study-tool` with history preserved (formerly "GRE Study Tool", CLI `gre-tool`).

A local, AI-driven GRE prep tracker. Upload your profile markdown and the app seeds your baseline, generates a week-by-week plan, fills the schedule, tracks your timed sets, errors, and sessions, and shows a morale-first dashboard with trophies and XP. See [OVERVIEW.md](./OVERVIEW.md) for the big picture and `specs/` for the contracts.

## Run it

```bash
cd project-gre-compass
export ANTHROPIC_API_KEY=sk-ant-...   # only needed for plan generation and weekly coaching
uv run gre-compass                        # http://127.0.0.1:8000  (use --port N to change)
```

Data lives in `data/gre.db` (gitignored; override with `GRE_DATA_DIR`). The server binds to loopback only. The only network call is the Claude API request when you generate a plan or run the weekly review. `GRE_AI_MODEL` overrides the model.

## Sign in with Google (optional, separate data per account)

Without any setup the app is a single local user. To let several people use it, each with their own private data, create a Google OAuth client (Google Cloud Console → APIs & Services → Credentials → Create credentials → OAuth client ID → *Web application*), add `http://127.0.0.1:8000/auth/callback` as an authorized redirect URI, then:

```bash
export GOOGLE_CLIENT_ID=...apps.googleusercontent.com
export GOOGLE_CLIENT_SECRET=...
export GRE_ALLOWED_EMAILS=you@gmail.com,friend@gmail.com   # optional allowlist
uv run gre-compass
```

Each Google account gets its own database, uploads and backups under `data/users/`. The first account to sign in receives a copy of any data you had before enabling sign-in (originals stay in `data/`). Reset one account with `uv run gre-compass reset --email you@gmail.com`. A different `--port` needs `GRE_BASE_URL` to match the redirect URI you registered.

## First-day flow

1. Open the app and upload your profile on `/profile` (format below).
2. Open `/schedule` (an interactive calendar: pick a day, work the cards, tick each finish line) and press **Generate my plan**; it runs in the background with a step counter and usually takes under a minute.
3. Each day: mark the session done (or, if you did something else, open the day and use **I did something different**, then **Replan from tomorrow**) on the dashboard or schedule, log timed sets and errors on `/log`.
4. Each Sunday: open `/coach`, press **Run weekly review**, read the verdict, and accept the proposed next week.

## Profile format

| Needed | Looks like |
| :--- | :--- |
| Test date | `Test date: Saturday, February 6, 2027` |
| Targets | `Aim: Quant 163–165, Verbal 157–160` |
| Baseline | A heading containing `Baseline` and a month and year, then `Verbal 156, Quant 160, Analytical Writing 4.0` |
| Optional section counts | `Quant section 1: 9/12 correct` (add `2 questions left unanswered` for blanks) |

Everything else in the file (schedule, constraints, goals) is passed to the plan generator as context, so keep it short: fewer tokens means a faster plan. Start from [`examples/profile.example.md`](./examples/profile.example.md).

## Coaching loop

The app's coach reads the week's data (scores, topic accuracy, errors, pacing, streak) and returns what improved, what regressed, a verdict (on track for 163+, on track for 160–162, or consider the retake path), and a proposed next 7 days. Every change must cite a number, and nothing changes until you press **Accept**. The dashboard nags you for new numbers when no result has been logged in 5 days.

The app owns the coaching loop, so a fresh Claude conversation is not needed; the stored profile, plan, and logs carry the context.

## Layout

```text
gre-compass/
├── OVERVIEW.md   # High-level project overview (specs hold the details)
├── AGENTS.md     # Agent rules and commands (CLAUDE.md imports it)
├── app/          # FastAPI app: profile, entry, metrics, trophies, ai, coach, auth, templates
├── examples/     # profile.example.md: a trimmed starter profile
├── tests/        # pytest suite (offline; AI is faked)
├── specs/        # SDD specs 01-25
└── notes/
```

## Logging work

- **Quick practice set** (`/log`): date, section, topic, source (for example "Official Guide Quant, Set 3"), correct of total, minutes, and misses by cause. Ten seconds per set.
- **Smart import**: upload screenshots (or one PDF of up to 30 pages) of graded sets and/or paste notes or a score table. The AI extracts sets, per-topic counts, misses by cause, and insights; you review and edit, then save. Originals are kept under `data/uploads/` and shown in the feed. Insights flow into weekly coaching and replans. Needs `ANTHROPIC_API_KEY`.
- The feed under the forms shows every entry with score, percent, pace, topics, and errors, and lets you delete one.

## Resetting

`uv run gre-compass reset` (logged work only; keeps profile and plan) or `uv run gre-compass reset --scope all`. Both write a backup to `data/backups/` first. The Profile page has the same two options behind a typed `RESET` confirmation.

## Development

```bash
uv run pytest      # offline test suite
```

## Changelog

| Date | Change |
| :--- | :--- |
| `2026-12-16` | Implemented Specs 01-07: foundation and profile import, data entry, dashboard, trophies and XP, AI plan generation, schedule view, weekly AI coaching. |
| `2026-12-16` | Spec 08: plan generation runs as a background job with live progress and on-page errors. |
| `2026-12-16` | Spec 09: faster generation (code builds the calendar, parallel per-week calls) and a trimmed example profile. |
| `2026-12-16` | Spec 10: interactive month calendar with a today card and modular action cards with done-when checklists. |
| `2026-12-16` | Spec 11: time-boxed blocks (minutes in, question counts derived), code-added error review and log blocks, sums enforced. |
| `2026-12-16` | Spec 16: Smart Import accepts a PDF (10 MB, 30 pages); every AI call is metered and the Profile page shows an estimated cost. |
| `2026-12-16` | Spec 13-15: database reset with backup; quick practice-set logging with a recent-work feed and per-topic results; smart import of screenshots and notes with evidence kept. |
| `2026-12-16` | Spec 12: record what you actually did or skipped on a day and replan from tomorrow or today; past days are preserved. |
