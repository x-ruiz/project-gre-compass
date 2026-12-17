# AGENTS.md

GRE study tool: a local, AI-driven web app that analyzes GRE practice sets and keeps a study guide (scheduling removed, Spec 27). Read `OVERVIEW.md` before planning or speccing; specs in `specs/` are the source of truth for behavior.

## Rules

- Follow SDD: no application code without an `Approved` spec in `specs/` (`spec-driven-development`, then `spec-driven-implementation`).
- Keep this project self-contained (no imports from sibling projects) and public-safe (no personal profile data committed).
- No AI-generated practice questions inside the app.

## Commands

| Task | Command |
| :--- | :--- |
| Run the app | `uv run gre-compass` (needs `ANTHROPIC_API_KEY` only for uploads, the guide and coaching) |
| Tests (offline) | `uv run pytest` |
| Reset data (backs up first) | `uv run gre-compass reset [--scope all] [--email you@gmail.com]` |
| Spec lint | `python3 <playground-ai-engineering>/skills/spec-driven-development/scripts/check_spec.py specs` |

## Sign-in

Google sign-in is on only when `GOOGLE_CLIENT_ID` is set (Spec 25); data is one SQLite database per account under `data/users/`. Routes and modules use the `conn` and `data_dir` proxies from `app/tenancy.py`; worker threads must be handed the real connection explicitly. Never commit `data/` or client secrets.
