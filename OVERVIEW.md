# GRE Compass: Project Overview

High-level picture of the project. It does not replace the specs: each feature's contract, requirements, and test cases live in `specs/`, and this file only explains why they exist and how they fit together.

## Purpose

A local-first web app that tracks one person's GRE prep and keeps them motivated until test day. It stores timed-set results, error logs, and daily sessions, shows whether scores are moving toward a target band, and rewards consistency. The app is AI-driven: when a learner uploads their profile, it generates a week-by-week plan and fills the schedule UI from it, then adjusts the plan weekly from the stored data.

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
| Prep plan | Week-by-week plan through test day, generated in the app by an AI model from the uploaded profile and stored as structured data | Spec 05 |
| Schedule UI | Calendar and daily-session views filled from the generated plan | Spec 06 |
| Coaching loop | Weekly AI read of the logged data, trend interpretation, and plan adjustment | Spec 07 |

The generator is instructed to schedule official or established prep material (ETS, GregMat, Manhattan Prep) and never to produce practice questions itself. AI is for planning, explanations, and error analysis.

## How It Fits Together

| Stage | What happens |
| :--- | :--- |
| 1. Profile in | The learner uploads their profile markdown; the app extracts baseline, targets, and test date and seeds the baseline result |
| 2. Plan out | The app sends the profile to an AI model, validates the structured plan it returns, stores it, and fills the schedule UI |
| 3. Daily logging | The learner logs sessions, timed sets, mini-checks, practice tests, and errors in the app |
| 4. Feedback | The dashboard shows trajectory, topic strengths, error and pacing trends, streaks, and the next trophy |
| 5. Weekly coaching | The app's AI reads the week's data, interprets trends, and proposes an adjusted next week that the learner accepts or edits |

## Feature Areas and Spec Roadmap

| Spec | Feature | Status |
| :--- | :--- | :--- |
| 01 | Local app foundation: one-command run, SQLite store, profile import and baseline seed | Implemented |
| 02 | Data entry: timed sets, error log with bulk entry, daily sessions, score report import | Implemented |
| 03 | Metrics and dashboard: score trajectory vs target band, topic accuracy, error and pacing trends, streak calendar | Implemented |
| 04 | Gamification: trophy case, XP and levels, next trophy, unlock celebration | Implemented |
| 05 | AI plan generation: uploaded profile to a validated, stored week-by-week plan | Implemented |
| 06 | Schedule UI: calendar and daily-session views filled from the plan | Implemented |
| 07 | Weekly coaching: AI reads logged data, interprets trends, proposes plan changes | Implemented |
| 08 | Plan generation progress: background job, live progress, on-page errors | Implemented |
| 09 | Fast plan generation: code builds the calendar, parallel per-week model calls | Implemented |
| 10 | Interactive schedule: month calendar, today card, action cards with done-when checklist | Implemented |
| 11 | Time-boxed plan: block minutes, derived question counts, code-added review and log blocks | Implemented |
| 12 | Plan adjustments: record what you actually did, replan the rest from tomorrow or today | Implemented |
| 13 | Database reset: backup first, then clear logs or everything | Implemented |
| 14 | Work log: quick practice sets, per-topic results, recent-work feed | Implemented |
| 15 | Smart import: screenshots and notes become structured sets with evidence kept | Implemented |
| 16 | PDF import and AI usage: one PDF of graded work, per-call usage and cost estimate | Implemented |
| 17 | Topic classification: classify every question, never a catch-all topic, earlier analysis as context | Implemented |
| 18 | Study guide: skill-driven root-cause analysis of missed questions from PDFs plus your lessons, ongoing test-day sheet | Implemented |
| 19 | Efficiency tips: faster methods from shown work, ranked by seconds saved on a timed test | Implemented |
| 20 | Unified upload: one analysis logs sets, topics, per-miss causes, tips, lessons and the guide | Implemented |
| 21 | Mistake causes and strengths: why I miss, what is going well | Implemented |
| 22 | Dashboard redesign; scores only from entered scaled scores | Implemented |
| 23 | Study guide leaves the Coach tab; lessons and rebuild live on the Guide page | Implemented |
| 24 | Correct a wrong miss analysis and have the agent re-assess it; corrections are remembered | Implemented |
| 25 | Google sign-in with a separate private database per account; opt-in, local mode unchanged | Implemented |
| 26 | Sign-in host redirect and specific callback error messages | Implemented |

## Metrics the App Tracks

Scores per timed check versus the target trajectory, accuracy by topic, error breakdown (content gap, careless, time-out), pacing (questions finished, unanswered, time per question), and study consistency (sessions completed vs planned, streak). Specs 02 and 03 define each one precisely.

## Constraints and Non-Goals

- Local-first: no accounts, no cloud sync, no social features. The only outbound calls are the AI plan and coaching requests, made with the learner's own API key; nothing else leaves the machine.
- No AI-generated practice questions inside the app.
- Not a general flashcard app; it is a tracking and morale tool for one test date, plus a possible retake.

## Tech Direction

Python 3.11+, FastAPI with server-rendered Jinja2 and HTMX, SQLite, run with `uv`, and the Claude API for plan generation and coaching (learner-supplied key). Dark, clean UI. Foundation details are in Spec 01.

## Risks and Open Questions

| Item | Why it matters |
| :--- | :--- |
| Profile format is strict | Free-form prose can fail extraction; mitigated by field-level errors and a documented format |
| Plan quality depends on honest data | Stale or missing logs weaken weekly coaching, so the loop asks for numbers constantly |
| AI plan quality and cost | Generated plans can be over-optimistic or cite wrong resources; mitigated by schema validation, a realism-focused prompt, and edit or regenerate |
| API key handling | The key must stay in the local environment, never in the repo or database |
| Retake path | Reduced-intensity plan variant if the first attempt misses the target; scoped in Spec 05 |

## Source Material

- Requirements and profile context supplied by the learner (kept outside the repo, since the profile is personal).
- The specs in `specs/` are the source of truth for behavior.
