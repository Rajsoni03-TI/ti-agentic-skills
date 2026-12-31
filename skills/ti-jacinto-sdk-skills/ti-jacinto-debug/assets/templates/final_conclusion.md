# Final conclusion: {{ISSUE_TITLE}}

- Opened: {{DATE}}
- Closed: <date>
- Outcome: <root cause confirmed | root cause probable | fixed, cause not understood | not solved>
- Confidence: <high | medium | low>, because <one sentence>

> Write this file last, from the evidence, not from memory. Every claim in sections 3 to 6 names the
> evidence file it rests on (`experiments/experiment_NNN/evidence/<file>`, with the line when it helps).
> If a statement has no evidence, label it **inference** or delete it.

## 1. Summary

Three to six sentences a person who was not there can act on: the symptom, the cause, the fix, how it
was verified, what is still uncertain.

## 2. The problem as stated

The symptom, expected behaviour, frequency and the success criteria (from `issue.md`), and the
environment in one line (details in `environment.md`).

## 3. How the problem was debugged

The path actually taken, in order. One row per experiment.

| Experiment | Hypothesis tested | What was changed | Result | Verdict (confirmed, refuted, inconclusive) | Evidence |
|---|---|---|---|---|---|
| experiment_001 | baseline | nothing | | | |

## 4. Reasoning and intuition

Why the agent looked where it did. This is the part a reader learns from.

- First impression of the symptom and which family of causes it suggested (boot stage, remote core,
  memory map or device tree, firmware and Linux mismatch, clocks or power, a race, a toolchain issue):
- Why the hypotheses were ranked as they were, and what made the first experiment the cheapest useful one:
- The result that changed the direction, and what the agent believed before and after it:
- Dead ends: what looked likely, why it was wrong, how much it cost:
- What the evidence could not tell apart, and how that was settled (or not):

## 5. Root cause

The mechanism, step by step, from the trigger to the visible symptom. Name the component, file and
line where it can be named. State what makes it intermittent, if it is.

- Mechanism: 
- Why it started when it did (the change between last good and first bad): 
- Evidence: 

## 6. Fix

| File or setting | Change | Why it works | Patch |
|---|---|---|---|
| | | | `experiments/experiment_NNN/evidence/fix_NNN.patch` |

## 7. Verification

How the fix was shown to work, against the success criteria in `issue.md`.

- Control run before the fix (same procedure, same board): 
- Failure rate before, passes in a row after, and the chance of that many passes with no fix, (1 - rate)^passes
  (20 passes at a 5% failure rate happen by chance 36% of the time): 
- Runs after the fix (count, pass rate, conditions): 
- A run with the fix reverted, to show the symptom comes back: 
- Other behaviour that was re-checked so the fix breaks nothing nearby: 

## 8. Ruled out

| Hypothesis | Why it was ruled out | Evidence |
|---|---|---|
| | | |

## 9. What is not known

Limits of the evidence: what was not measured, which board or build the result holds for, what was
inferred rather than seen, anything that needs hardware or access the agent did not have.

- 

## 10. Follow-ups

- Recommended changes beyond this fix (tests to add, a doc to correct, an upstream report):
- Open questions for the user or for TI:

## 11. Reproduce this result

The shortest sequence that reproduces the problem and then the fix on a fresh board, with the build
ids and image tags to use.

1. 

## 12. Corrections

Never rewrite an earlier result to fit a later theory. If something written before turns out wrong (a
count, an invalid experiment, a root cause), say so here with the date and what replaces it.

| Date | What was wrong | Correct statement and evidence |
|---|---|---|
| | | |

## 13. Artifacts and integrity

Each experiment's evidence folder has an `artifacts.sha256`. Check an experiment with:
`python3 scripts/debug-ws.py verify <issue-folder> <experiment>`

| Experiment | Sealed | Key files |
|---|---|---|
| | | |
