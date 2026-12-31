# How to investigate

## Before the first experiment

- Restate the symptom in one testable sentence: what, where, how often, under which conditions.
- Find the last known good and the first known bad. Between them lies the cause; if they can be bisected
  (builds, commits, manifest revisions, images), bisect before theorising.
- Find the earliest abnormal event, not the loudest one. A crash is often the last link; look for the first
  wrong value, the first missing message, the first timing difference.
- List competing explanations. Ask of each: what would I see that the others would not? If nothing, the
  experiment is not yet designed.

## Designing experiments

- One variable per experiment, with a control run that differs only in that variable.
- Prefer the cheapest experiment that splits the hypotheses in two. A read-only snapshot beats a rebuild.
- Find a deterministic or faster reproducer when you can (a smaller workload, a stressed build, a patched
  build that fails every time). A deterministic failure is far cheaper than a 5% one.
- Instrumentation changes timing. If adding a print makes it disappear, that is a finding.

## Traps that invalidate results

| Trap | What happens | Guard |
|---|---|---|
| The board runs an older file (signed image, another link, a card not reinstalled) | A "pass" or "fail" says nothing about your change | `debug-run.py ... live`; compare checksums; cold boot |
| The build only relinked | The source change is not in the image | Check the object, library timestamp, symbol size or a string |
| Staged git changes | `git checkout <file>` reverts nothing | `git restore --source=HEAD --staged --worktree <file>`; check `git diff HEAD` |
| The harness is wrong | Runs are inconclusive or falsely pass | Run it on a known-good and a known-bad case first |
| Power cycling destroys state | The interesting memory, registers and logs are gone | Collect first; let the trial stop on failure |
| Board clock not set | Timestamps mislead | Use `/proc/uptime`; confirm a fresh boot by it |
| Logs buffered or lost | The last lines before death never appear | Unbuffered output (`stdbuf -oL`), start log collectors before the workload |
| A process dies with the SSH session | Remote-core log or workload disappears | Start it detached (`setsid ... &`); never `pkill -f <name>` inside the ssh command that names it |

## Statistics for intermittent failures

- Measure the baseline rate on the unchanged system first, with enough runs (at least 10 failures-or-passes).
- A change is shown to help only if the passes are unlikely without it. With failure rate p, n passes in a
  row happen by chance (1-p)^n of the time. To get that below 5%: p=50% needs 5 runs, 33% needs 8, 26% needs
  10, 10% needs 29, 5% needs 59. `debug-trial.py --baseline-rate` prints this.
- Zero failures in n runs only shows the rate is below about 3/n.
- Then revert the fix and show the failure returns. That is the strongest evidence.
- Never count an inconclusive run as a pass.

## Keeping the record honest

- Write the prediction before the result.
- A later discovery that voids earlier experiments (stale firmware, wrong counter) is written as a
  correction, not by rewriting history.
- Say what each result does not prove. A root cause without a mechanism and a confirming experiment is
  "probable".
- Separate the root cause of this failure from other things found on the way; list the others as follow-ups.

## Ask a second pair of eyes

For a root cause that will be acted on, re-read the evidence as a sceptic: which other explanation fits all
the facts, and what single observation would disprove yours?
