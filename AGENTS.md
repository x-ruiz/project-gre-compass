# AGENTS.md

GRE study tool: a local, AI-driven web app that tracks GRE prep and generates the study plan from an uploaded profile. Read `OVERVIEW.md` before planning or speccing; specs in `specs/` are the source of truth for behavior.

## Rules

- Follow SDD: no application code without an `Approved` spec in `specs/` (`spec-driven-development`, then `spec-driven-implementation`).
- Keep this project self-contained (no imports from sibling projects) and public-safe (no personal profile data committed).
- No AI-generated practice questions inside the app.

## Commands

| Task | Command |
| :--- | :--- |
| Run the app | `uv run gre-compass` (needs `ANTHROPIC_API_KEY` only for plan and coaching) |
| Tests (offline) | `uv run pytest` |
| Reset data (backs up first) | `uv run gre-compass reset [--scope all]` |
| Spec lint | `python3 <playground-ai-engineering>/skills/spec-driven-development/scripts/check_spec.py specs` |
