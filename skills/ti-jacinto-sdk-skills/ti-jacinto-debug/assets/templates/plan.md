# Plan: {{ISSUE_TITLE}}

- Opened: {{DATE}}
- Last revised: {{DATE}}
- Plan status: draft   <!-- draft | approved by user | revised (see section 9) | finished -->

> The plan is a working document. The agent writes it before the first experiment, shows it to the
> user, and revises it after every experiment (section 9 records each revision). A hypothesis is a
> guess until an experiment confirms or refutes it; keep the two apart.

## 0. Current state (read this first when resuming)

Kept true after every experiment, so another session can continue without re-deriving anything.

- State of the board right now (which files, which changes, powered or not): 
- Experiments that are invalid and why (do not build on them): 
- Next step: 

## 1. Goal and success criteria

- Goal: 
- Done when (copied from `issue.md` section 8): 

## 2. What is known so far

Only facts, each with where it came from: `(user)`, or `(observed, experiments/experiment_NNN/evidence/<file>:<line>)`.

| # | Fact | Source |
|---|---|---|
| F1 | | |

## 3. Hypotheses

Rank by (how likely) x (how cheap to test). Each hypothesis must make a prediction that an
experiment can prove wrong. If no experiment can tell two hypotheses apart, say so and split them.

| ID | Hypothesis (one cause, stated so it can be false) | Why it is plausible | Likelihood (H/M/L) | Cost to test (low/med/high) | Experiment that tests it | If true we see | If false we see | Status | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| H1 | | | | | | | | open | |

Status values: `open`, `testing`, `confirmed`, `refuted`, `parked` (needs something we do not have),
`merged into Hn`.

## 4. Order of experiments

The order and the reason for it. The first experiment is always a baseline: reproduce the problem
and capture the state with no change, enough times to estimate how often it happens.

| Order | Experiment | Tests | Changes (one variable only) | Needs permission | Stop or go criterion |
|---|---|---|---|---|---|
| 1 | experiment_001: baseline | | nothing | | |

## 5. Method for each experiment

1. State the hypothesis and the prediction in `experiment.md` before running anything.
2. Change one thing. If the experiment needs two changes, it is two experiments.
3. Run every command through the wrapper so it lands in `commands.md` and the logs.
4. Repeat enough times to tell a result from luck (intermittent problems: at least the number given in
   `issue.md`; a control run with the change reverted).
5. Write the result, the verdict and what it means for the hypotheses; update section 3 and 9.
6. Revert the change (or record the patch) and seal the evidence with `debug-ws.py seal`.

## 6. Tools and access in use

| What | How | Needs the user's permission? |
|---|---|---|
| Host build | `debug-run.py ... host -- make ...` | yes: `permissions.host_build` |
| Target shell | `debug-run.py ... target -- <command>` over SSH | read-only commands: no; anything that changes the board: yes (`target_write`) |
| UART log | `debug-uart.py capture` (read only) | no; sending text to the console: same rule as the target shell |
| Power cycle | `debug-power.py ... cycle` | yes: `permissions.power_cycle` |
| Registers and memory | `devmem` reads over SSH | reads: no; writes: yes (`target_write`) |

Permissions the user has granted (copy of `environment.md`, kept in step with it):

- power_cycle: 
- target_write: 
- host_build: 
- host_write: 

## 7. Risks and how to undo each step

| Step | What could go wrong | How to get back to the known state |
|---|---|---|
| | | |

## 8. Limits

- Maximum experiments before the agent stops and asks: 
- Maximum power cycles: 
- Time budget: 
- Stop and ask when: three experiments in a row are inconclusive; a result contradicts a fact in section 2;
  the next step needs a permission that was not granted; the board behaves differently from its baseline.

## 9. Revision log

| Date | After | What changed in the plan and why |
|---|---|---|
| {{DATE}} | start | First version |
