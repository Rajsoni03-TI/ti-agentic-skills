---
name: ti-jacinto-debug
description: >
  Investigate a problem on a Jacinto EVM over several experiments and keep an organized evidence trail:
  intake questions, hypotheses, one change per experiment, build, SSH and UART access, relay power cycling,
  repeated cold-boot trials, devmem and memory dumps, and a final conclusion with the reasoning. Use when the
  user asks to debug, root-cause or reproduce a crash, hang, intermittent failure, wrong data or boot problem,
  or to continue a Debugging/Issue_ folder. For a single read-only health report of a board use
  ti-jacinto-diagnostic. Covers j721e, j721s2, j722s, j742s2 and j784s4 (ADAS image).
license: BSD-3-Clause
metadata:
  socs: "j721e,j721s2,j722s,j742s2,j784s4"
  tracks: "release,cicd,dev"
  hlos: "linux,qnx"
---

# Debug a problem on a Jacinto EVM

You are running an investigation, not guessing a fix. Keep facts, inferences and hypotheses apart, change
one thing at a time, and leave a folder another engineer can follow. The scripts enforce the safety rules
and record every command; use them instead of raw `ssh`, `scp`, serial programs or relay calls.

## When to use

- "Debug", "root-cause", "why does it crash / hang / fail sometimes", "continue the investigation".
- Anything needing more than one experiment on the board, or a statistical result.

A one-off health check is `ti-jacinto-diagnostic`; a build error alone is `ti-jacinto-sdk-build` (if those
are not installed, use `scripts/target-diag.sh` and `scripts/build-log-summary.sh` here).

## Inputs

The user's description, the SoC, and as much of the setup as exists: board address (SSH), UART port, relay,
boot mode, SDK tree. **Ask; never guess an IP address, a port, a switch setting or a password.**

## The folder

`scripts/debug-ws.py init-issue <name> --soc <soc>` creates `Debugging/Issue_<name>/` (git-ignored):

```
issue.md             what is wrong, asked from the user
plan.md              hypotheses, order of experiments, current state (resume here)
environment.md       board, relay, addresses, boot mode, permissions
final_conclusion.md  outcome, evidence, reasoning and intuition
experiments/experiment_NNN/
  experiment.md      question, prediction, one change, observations, verdict
  commands.md        every command, added by the scripts
  evidence/          host_logs_NNN.txt, target_logs_NNN.txt, fix_NNN.patch, test_report.md, artifacts.sha256
```

To resume an issue, run `scripts/debug-ws.py status <issue>` and read `plan.md` section 0 first.

## Steps

### 1. Intake

Create the folder, then **interview the user**, a few questions at a time, and write the answers into
`issue.md`: exact symptom and message, expected behaviour, how often (N of M), cold or warm boot, how to
reproduce, last known good, what changed, what was tried, limits, what counts as fixed. Mark assumptions.
Then fill `environment.md` (see `references/access.md`): SSH address, UART, relay, boot switches, images,
who else uses the board, how to roll back.

### 2. Permissions

Everything that only reads is free. Before the first action of each kind, tell the user what it will do and
ask; set the matching `permissions.*` in `environment.md` only after a yes, and note the date:
`power_cycle` (relay), `target_write` (devmem writes, sysfs writes, running workloads, copying files,
reboot), `host_build` (make), `host_write` (other changes on the host). Destructive host commands also need
`--confirm` with the exact command the user agreed to. Storage-destroying commands on the board are refused.
The permissions guard against mistakes; you must not widen them yourself.

### 3. Plan

Write `plan.md`: known facts with sources, hypotheses (each falsifiable, ranked by likelihood against test
cost), the order of experiments, run budget and stop conditions. Read `references/method.md` first. Read the
release's docs for the subsystem (docs MCP, `references/mcp-usage.md`). Show the plan and get agreement.

### 4. Baseline (experiment_001)

Change nothing. `scripts/debug-ws.py new-experiment <issue> --title baseline`, then:

```
scripts/debug-run.py <issue> 1 target --batch assets/baseline-commands.txt
scripts/debug-uart.py <issue> 1 capture --seconds 60          # during a boot
```

For the health report, pipe the script over SSH. It only reads, and nothing is copied to the board (use the
address from `environment.md`; add this command to the experiment's `commands.md`):

```
ssh root@<ip> sh -s -- <soc> < scripts/target-diag.sh > <issue>/experiments/experiment_001/evidence/target_diag.txt
```

Also record the versions and checksums, and **measure how often it fails** (step 6). Without a measured
rate no fix can be judged.

### 5. One experiment per hypothesis

1. `new-experiment` with the hypothesis ID; fill in the question, the prediction (true / false / other) and
   the single change before running anything.
2. Make the change. Code: edit in the SDK tree, save it with `debug-ws.py save-patch`; a device tree or
   config change is a change too. Build with
   `debug-run.py <issue> N host --env SOC=<soc> --env TISDK_IMAGE=adas -- make -C <sdk>/sdk_builder <target>`.
3. **Prove the change is live** (`experiment.md` 3a): rebuilt, not only relinked; `debug-run.py ... push`
   it; `debug-run.py ... live <local> <board path>` must say SAME; then cold boot. A result from a board
   that did not run your change is worse than no result (see `references/method.md`).
4. Test with a trial (step 6). Collect before resetting.
5. Write observations (quote file and line), interpretation, verdict and what it does **not** show. Update
   the hypotheses and `plan.md` section 0. Revert or keep the patch. `debug-ws.py seal <issue> N`.

### 6. Reproduce and measure with trials

Copy `assets/templates/trial.yaml` into the experiment folder, set the workload, the pass and fail text and
the on-fail collectors, **check it on a known-good and a known-bad run**, then:

```
scripts/debug-trial.py <issue> N <spec.yaml> --runs 20 --baseline-rate 0.3
```

It power cycles (or reboots), waits for a fresh boot, starts the workload detached, polls, stops at the
first failure with the board untouched, and writes the rate and its confidence to `test_report.md`. An
intermittent problem is not fixed because a few runs pass; the report says how many passes are enough.
Boot-only problems: leave `workload.start` empty and judge the UART.

### 7. Look inside the board

`references/techniques.md` has the toolbox by symptom: boot stages, remote cores, IPC, memory map, caches,
`devmem`, `target-mem.py` (dump, watch for change, translation table walk) with `memdiff.py`, tracing, JTAG.
Copy `target-mem.py` over with `push` and run it with `target`. Take addresses from symbols, the memory map,
the device tree or `/proc/iomem`, never from memory. Capture state at the moment of failure first.

### 8. Conclude

Only when the success criteria in `issue.md` are met, or the budget is gone, write
`final_conclusion.md`: how it was debugged, the reasoning and the dead ends, the mechanism with evidence,
the fix, verification including the revert check and the statistics, what was ruled out and what is not
known. `debug-ws.py verify <issue>` checks the sealed evidence. Say "probable" when it is probable.

## Stop and ask

Board identity or ownership unclear; the board behaves differently from the baseline; recovery failed;
three inconclusive experiments in a row; a result contradicts an earlier fact; the run budget is spent; the
next step needs a permission you do not have, hardware you cannot reach, or a switch change (the user flips
switches, never you).

## SoC and track differences

The workflow is the same for all five SoCs and three flows. Remote core names, firmware link prefixes and
the console port differ: `references/soc-matrix.md`, `references/evm-boot.md`. j722s uses the MCU+ SDK and
its console is port 2; the others use port 0. The build needs `SOC` and `TISDK_IMAGE=adas`; how a firmware
gets to the board (card install, signed image, remoteproc link) depends on the SDK, so read its makefiles.

## Verify

Each experiment has a prediction written before its results, a `commands.md`, logs, a verdict and a sealed
`artifacts.sha256`; `final_conclusion.md` cites them.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `refused: ... permissions.target_write` | The command may change the board | Explain it to the user; set the permission only after a yes |
| SSH asks for a password or times out | Key or network not set up | `references/access.md`; use the UART meanwhile |
| Trial run `INCONCLUSIVE` | Harness could not tell (no boot, lost SSH) | Look at the run's UART log; fix the spec or set `on_timeout: fail` if a hang is the bug |
| `live` says DIFFERENT | The board loads another file (signed copy, other link) | Find the loader's file with `readlink -f` and deploy that one |
| Nothing on the UART | Port, cable, power or boot switches | `scripts/serial-ports.py --soc <soc>`; ask the user to check the switches |

## Docs

Release docs per SoC through the docs MCP (`jacinto_docs_search`, then `jacinto_docs_read`), see
`references/mcp-usage.md`; flows and versions in `references/version-rules.md`. For a CICD tree or a dev
workarea use the nearest release's docs and say so.
