# GRE Compass

> Graduated from `playground-software-engineering/gre-study-tool` with history preserved (formerly "GRE Study Tool", CLI `gre-tool`).

A local, AI-driven GRE prep tracker. Upload your profile markdown and the app seeds your baseline, analyzes every practice set you upload (scores, topics, why each miss happened), keeps a test-day study guide, and shows a dashboard of where you are, why you miss, and what is going well. The schedule and AI plan were removed in Spec 27 until a more reliable approach exists. See [OVERVIEW.md](./OVERVIEW.md) for the big picture and `specs/` for the contracts.

## Run it

```bash
cd project-gre-compass
export ANTHROPIC_API_KEY=sk-ant-...   # only needed for uploads, the study guide and weekly coaching
uv run gre-compass                        # http://127.0.0.1:8000  (use --port N to change)
```

Data lives in `data/gre.db` (gitignored; override with `GRE_DATA_DIR`). The server binds to loopback only. The only network call is the Claude API request when you analyze an upload, update the guide or run the weekly review. `GRE_AI_MODEL` overrides the model.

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
2. Open `/log` and upload a graded set (PDF or screenshots) with any lessons you learned; review the draft and save.
3. Watch the dashboard (accuracy, why you miss, what is going well) and keep the test-day sheet on `/guide` current.
4. Each Sunday: open `/coach`, press **Run weekly review**, read the verdict, and accept the proposed next week.

## Profile format

| Needed | Looks like |
| :--- | :--- |
| Test date | `Test date: Saturday, February 6, 2027` |
| Targets | `Aim: Quant 163–165, Verbal 157–160` |
| Baseline | A heading containing `Baseline` and a month and year, then `Verbal 156, Quant 160, Analytical Writing 4.0` |
| Optional section counts | `Quant section 1: 9/12 correct` (add `2 questions left unanswered` for blanks) |

Everything else in the file is kept as context only. Start from [`examples/profile.example.md`](./examples/profile.example.md).

## Coaching loop

The app's coach reads the week's data (scores, topic accuracy, errors, pacing, streak) and returns what improved, what regressed, a verdict (on track for 163+, on track for 160–162, or consider the retake path), and a proposed next 7 days. Every change must cite a number, and nothing changes until you press **Accept**. The dashboard nags you for new numbers when no result has been logged in 5 days.

The app owns the coaching loop, so a fresh Claude conversation is not needed; the stored profile and logs carry the context.

## Layout

```text
gre-compass/
├── OVERVIEW.md   # High-level project overview (specs hold the details)
├── AGENTS.md     # Agent rules and commands (CLAUDE.md imports it)
├── app/          # FastAPI app: profile, entry, metrics, trophies, ai, coach, auth, templates
├── examples/     # profile.example.md: a trimmed starter profile
├── tests/        # pytest suite (offline; AI is faked)
├── specs/        # SDD specs 01-30
└── notes/
```

## Logging work

- **Quick practice set** (`/log`): date, section, topic, source (for example "Official Guide Quant, Set 3"), correct of total, minutes, and misses by cause. Ten seconds per set.
- **Smart import**: upload screenshots (or one PDF of up to 30 pages) of graded sets and/or paste notes or a score table. The AI extracts sets, per-topic counts, misses by cause, and insights; you review and edit, then save. Originals are kept under `data/uploads/` and shown in the feed. Insights flow into weekly coaching and replans. Needs `ANTHROPIC_API_KEY`.
- The feed under the forms shows every entry with score, percent, pace, topics, and errors, and lets you delete one.

## Resetting

`uv run gre-compass reset` (logged work only; keeps the profile) or `uv run gre-compass reset --scope all`. Both write a backup to `data/backups/` first. The Profile page has the same two options behind a typed `RESET` confirmation.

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
| `2026-12-26` | Spec 30: three-step upload, facts-only review with topic rows (a topic breakdown that cannot fit its set is dropped instead of blocking), and Insights split into By set and All sets. |
| `2026-12-26` | Specs 28-29: question PDFs stored with each set (read in the same upload pass), question numbers per miss, and an Insights page (miss position, timing, pace, topic causes, back-to-back misses). |
| `2026-12-16` | Spec 27: schedule, AI plan generation and day cards removed; the coach review is analysis-only. |
