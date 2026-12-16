---
name: gre-study-guide
description: Use when the user shares GRE practice questions, graded sets, mistakes, or lessons learned and wants root-cause analysis of why they missed questions plus an ongoing test-day reference sheet. Also loaded by the gre-study-tool coach tab.
---

# GRE study guide

Turns graded questions and the learner's own lessons into (1) root-cause entries and (2) a one-page test-day reference sheet that grows over time. Contract and app integration: `playground-software-engineering/gre-study-tool/specs/18_study_guide.md`.

## 1. Analyze each missed question

For every question the learner got wrong (or guessed), write one entry:

| Field | Rule |
| :--- | :--- |
| `question_ref` | Where it came from (source, number) so the learner can find it |
| `topic` | One allowed topic from the input list |
| `what_happened` | One sentence of observable behavior ("expanded both brackets before noticing a common factor") |
| `deep_cause` | The decision that went wrong, not the symptom (see section 2) |
| `pattern` | Short reusable name for the cause, reused verbatim when it matches an existing pattern |
| `trigger` | What you will see on the page that should fire the rule ("two fractions with related denominators") |
| `rule` | One imperative sentence the learner can execute under time pressure |

## 2. Root cause, not symptom

Never accept "arithmetic error", "careless", "misread" or "ran out of time" as the cause. Ask what choice made the error likely, and name the choice. Typical deep causes:

| Pattern | Deep cause | Rule shape |
| :--- | :--- | :--- |
| `simplify-late` | Carried complex algebra instead of simplifying first | Factor, cancel, or substitute numbers before expanding |
| `method-mismatch` | Used algebra where plugging in numbers or back-solving was shorter | Pick the method after reading the answer choices |
| `question-drift` | Solved for a quantity that is not what was asked | Underline the asked quantity and its unit before solving |
| `unstated-assumption` | Treated a figure or variable as given when it was not | List what is given; mark everything else unknown |
| `no-sanity-check` | Accepted an answer without estimating | Estimate the size and sign first, compare after |
| `trap-attraction` | Chose the answer that matches the first, half-finished step | Finish the problem, then re-read the stem |
| `time-sunk` | Stayed past the budget on one question | Mark and move at the time cap |
| `concept-gap` | Missing formula or definition | Add to the formula list below |

Add new patterns when none fit. Group by the same cause across topics: one pattern should usually explain several entries. If the evidence cannot support a deep cause, say `unclear` and name the single detail that would settle it; do not invent one.

## 3. Efficiency review

Also read the work the learner shows (scratch work, steps, timing), including questions answered correctly. Where the path was longer than needed, add one tip: what they did, the faster method, and the seconds it saves. The GRE is timed: budget about 105 s per Quant and 90 s per Verbal question (Quant 12 in 21 min then 15 in 26; Verbal 12 in 18 then 15 in 23), so rank tips by seconds saved per question and include a triage rule (skip, guess, flag, return) for questions that exceed the cap. Typical faster methods: plug in numbers, back-solve from choices, estimate and eliminate, factor or cancel first, use symmetry or a diagram. Only comment on work you can actually see; with no visible work, return no tips. Never suggest skipping verification on questions that were missed.

## 4. Learner lessons

The learner's own written lessons are authoritative. Keep their wording where possible, attach each to a pattern or topic, and never contradict them. Lessons written inside the uploaded documents (margin notes, "lesson learned" lines) count the same: return them verbatim in `lessons_found`, never paraphrased and never inferred from the questions. If an analysis disagrees with a lesson, add the disagreement as a note instead of rewriting the lesson.

## 5. Reference sheet

Rebuild the sheet from all entries and lessons each time. It must fit on one printed page:

| Block | Content |
| :--- | :--- |
| `top_rules` | At most 8 imperative rules, ordered by how many misses the pattern caused |
| `before_each_question` | At most 4 checks to run on every question |
| `by_pattern` | Per pattern: count, trigger, rule, one example reference |
| `faster_methods` | At most 6 shortcuts, most time saved first |
| `formulas` | Only concept-gap items, one line each |
| `pacing` | Time caps and the mark-and-move rule |

Patterns with a single miss and no learner lesson go under `by_pattern` only. Never include practice questions, answers, or content copied from a test; refer to questions by reference only.

## 6. Output

When called from Claude Code interactively, write the sheet as Markdown. When called from the app, reply with JSON exactly matching the schema supplied in the request.
