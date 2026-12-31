# Experiment {{NUMBER}}: {{TITLE}}

- Issue: {{ISSUE_FOLDER}}
- Started: {{DATE}}
- Hypothesis tested: {{HYPOTHESIS}}   <!-- an ID from plan.md section 3; "baseline" for experiment_001 -->
- Verdict: pending   <!-- confirmed | refuted | inconclusive -->

> Fill in sections 1 to 4 before running anything. Fill in 5 to 8 after. Every command is run through
> the wrapper, so `commands.md` and the logs in `evidence/` are the record; this file is the
> reasoning. Facts only in section 5; opinions go in section 6.

## 1. Question and prediction

- The question this experiment answers: 
- If the hypothesis is true, we will see: 
- If it is false, we will see: 
- If we see something else, it means: 

## 2. The one change under test

Exactly one variable. For a baseline write "none". For a code change name the repository, the files and
the patch (`evidence/fix_NNN.patch`).

- Change: 
- Why only this: 

## 3. Starting state

| Item | Value |
|---|---|
| Build id or git revision under test | |
| Image on the board | |
| Boot mode and switches | |
| Power state at the start (cold, warm, running) | |
| Anything different from `environment.md` | |

## 3a. Proof the change is live

A result says nothing about a change the board is not running. Fill this before reading any result.

| Check | How | Result |
|---|---|---|
| The changed source was rebuilt (not only relinked) | timestamp, symbol, size or string in the output (`readelf`, `strings`) | |
| The board loads this file | `debug-run.py ... live <local> <board path>` says SAME | |
| The running system picked it up | restarted or cold booted after copying; version string or checksum seen at run time | |

## 4. Procedure

Numbered, each step pointing to its row in `commands.md`.

1. 
2. 

Number of repeats planned and why: 

## 5. Observations

What happened, as facts. Quote the lines and name the file: `evidence/target_logs_001.txt:120`.

- 

## 6. Interpretation

What the observations mean for the hypothesis. Alternative explanations that are still open.

- 

## 7. Result and what it does to the plan

- Verdict: <confirmed | refuted | inconclusive>, confidence <high | medium | low>
- What this result does **not** show: 
- Hypotheses updated in `plan.md` section 3: 
- Next experiment and why it is next: 

## 8. Cleanup

- Was the change reverted, or kept as a patch (`fix_NNN.patch`)? 
- State the board and the workarea were left in: 
- Evidence sealed (`debug-ws.py seal`): <yes | no>
