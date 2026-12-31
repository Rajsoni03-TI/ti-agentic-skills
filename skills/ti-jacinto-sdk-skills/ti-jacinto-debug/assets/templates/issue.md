# Issue: {{ISSUE_TITLE}}

- Folder: `{{ISSUE_FOLDER}}`
- Opened: {{DATE}}
- Status: open   <!-- open | in progress | root cause found | fixed and verified | closed without a cause -->
- SoC / board: {{SOC}} / <EVM name>   <!-- details go in environment.md -->

> How this file is filled in: the agent asks the user the questions below, one short group at a time,
> and writes the answer under each. Anything the agent writes without having been told or having
> observed it is marked **(assumed)**. Facts from the user are **(user)**, facts the agent saw on the
> board or in a log are **(observed, <evidence path>)**. Do not delete a question: write `unknown`.

## 1. Symptom

What exactly goes wrong? Quote the message, the last log line, the LED or the behaviour.

- Observed symptom: 
- Exact error text or log excerpt (paste, or give the file): 
- Where it shows up (UART boot log, Linux console, a demo, a remote core log, the host build): 

## 2. Expected behaviour

- What should happen instead: 
- How do you know that is what should happen (a document, an older build that worked): 

## 3. How often and when

- Frequency: <always | N of M attempts | intermittent, no pattern | only after X>
- First time it was seen (date, build, change): 
- Last known good (SDK version or tag, commit, image build tag, date): 
- What changed between good and bad (SDK update, firmware, device tree, memory map, board, cable, power): 

## 4. How to reproduce

Numbered steps from a powered-off board, as exactly as you can.

1. 
2. 

- Does it need a cold power cycle, or does a warm reboot reproduce it: 
- Does it need a particular demo, input file, camera or display: 

## 5. Setup in one line

Board, boot mode, SDK flow and version, Linux or QNX. The full detail is in `environment.md`; check it
is filled in before the first experiment.

- 

## 6. What has been tried

| Attempt | Result | By whom / when |
|---|---|---|
| | | |

## 7. Constraints and limits

- Things that must not be touched (a shared board, a card that cannot be reflashed, a build that must stay as it is): 
- Time or hardware limits (the board is only free until ..., one power cycle per hour): 
- Anything the agent must ask about first: 

## 8. What counts as fixed

State it so it can be tested, for example "20 cold boots in a row reach the login prompt" or
"`vx_app_arm_ipc.out` prints `APP IPC: Done !!!` with no ERROR line, 10 runs".

- Success criteria: 
- How many repeats are enough: 

## 9. Attachments

Logs, photos, build ids the user supplied. Copy them into `attachments/` next to this file and list them.

- 

## 10. Agent intake notes

Open questions the agent still has, and any contradiction it found in the answers above.

- 
