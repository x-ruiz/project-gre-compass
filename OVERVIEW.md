# GRE Study Tool: Project Overview

High-level picture of the project. It does not replace the specs: each feature's contract, requirements, and test cases live in `specs/`, and this file only explains why they exist and how they fit together.

## Purpose

A local-first web app that tracks one person's GRE prep and keeps them motivated until test day. It stores timed-set results, error logs, and daily sessions, shows whether scores are moving toward a target band, and rewards consistency. A weekly coaching loop with Claude Code turns the stored data into plan adjustments.

## Who It Is For

The tool serves one learner at a time and is driven by a markdown **profile** that the learner supplies: baseline diagnostic, target scores, test date, schedule, and constraints. The first profile is the author's, and any profile in the documented format works.

## Goals

| Goal | What success looks like |
| :--- | :--- |
| Show progress at a glance | The home screen answers "am I improving?" in five seconds |
| Make logging effortless | A timed set, error batch, or daily session logs in under a minute |
| Keep morale high | Streaks, trophies, XP, and a visible next goal |
| Drive better decisions | Weekly trends tie every plan change to a number |
| Stay simple and private | One command to run, all data on the local machine |

## Deliverables

| Deliverable | Description | Owner |
| :--- | :--- | :--- |
| Tracking app | Local web app: data entry, dashboard, gamification | Specs 01-04 |
| Prep plan | Week-by-week plan through test day, generated from the profile by Claude Code | Spec 05 |
| Coaching loop | Weekly read of the app's data, trend interpretation, and plan adjustment | Spec 05 |

The plan uses official or established prep material (ETS, GregMat, Manhattan Prep), never AI-generated practice questions. AI is for planning, explanations, and error analysis.

## How It Fits Together

| Stage | What happens |
| :--- | :--- |
| 1. Profile in | The learner uploads their profile markdown; the app extracts baseline, targets, and test date and seeds the baseline result |
| 2. Plan out | Claude Code reads the profile and writes the week-by-week plan |
| 3. Daily logging | The learner logs sessions, timed sets, mini-checks, practice tests, and errors in the app |
| 4. Feedback | The dashboard shows trajectory, topic strengths, error and pacing trends, streaks, and the next trophy |
| 5. Weekly coaching | Claude Code reads the exported data, interprets the week, and adjusts the next week's plan |

## Feature Areas and Spec Roadmap

| Spec | Feature | Status |
| :--- | :--- | :--- |
| 01 | Local app foundation: one-command run, SQLite store, profile import and baseline seed | Draft |
| 02 | Data entry: timed sets, error log with bulk entry, daily sessions, score report import | Planned |
| 03 | Metrics and dashboard: score trajectory vs target band, topic accuracy, error and pacing trends, streak calendar | Planned |
| 04 | Gamification: trophy case, XP and levels, next trophy, unlock celebration | Planned |
| 05 | Plan generation and coaching loop: stored profile to plan, data export, weekly workflow | Planned |

## Metrics the App Tracks

Scores per timed check versus the target trajectory, accuracy by topic, error breakdown (content gap, careless, time-out), pacing (questions finished, unanswered, time per question), and study consistency (sessions completed vs planned, streak). Specs 02 and 03 define each one precisely.

## Constraints and Non-Goals

- Local only: no accounts, no cloud sync, no social features, no outbound network calls.
- No AI-generated practice questions inside the app.
- Not a general flashcard app; it is a tracking and morale tool for one test date, plus a possible retake.

## Tech Direction

Python 3.11+, FastAPI with server-rendered Jinja2 and HTMX, SQLite, run with `uv`. Dark, clean UI. Details and rationale are in Spec 01.

## Risks and Open Questions

| Item | Why it matters |
| :--- | :--- |
| Profile format is strict | Free-form prose can fail extraction; mitigated by field-level errors and a documented format |
| Plan quality depends on honest data | Stale or missing logs weaken weekly coaching, so the loop asks for numbers constantly |
| Export format for coaching | Decided in Spec 05 |
| Retake path | Reduced-intensity plan variant if the first attempt misses the target; scoped in Spec 05 |

## Source Material

- Requirements and profile context supplied by the learner (kept outside the repo, since the profile is personal).
- The specs in `specs/` are the source of truth for behavior.
