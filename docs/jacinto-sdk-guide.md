# Jacinto SDK skills: guide

Skills (`ti-jacinto-sdk-skills`) and a docs MCP server (`ti-jacinto-sdk-docs`) for the TI Jacinto Processor
SDK: PSDK RTOS with Linux or QNX. This guide covers setup, then follows one path from an empty directory to a
demo running on an EVM and says which skill does each step. Each skill's `SKILL.md` has the detail.

Scope: the ADAS image on j721e, j721s2, j722s, j742s2 and j784s4. No EdgeAI image, no SK boards.

## Set up

```bash
git clone https://github.com/TexasInstruments/ti-agentic-skills.git
cd ti-agentic-skills

./setup-jacinto-sdk.sh --workspace ~/jacinto-ws --soc j784s4 --track release   # no SDK needed yet
./setup-jacinto-sdk.sh --workspace ~/jacinto-ws --soc j722s --sdk ~/Processor-SDK-TDA   # existing tree
cd ~/jacinto-ws && claude
```

Run the script with no arguments to choose between a fresh workarea and an existing dev (repo-tool) workarea.
It copies the skills into `<workspace>/.claude/skills`, writes `.claude/target-profile.yaml` and registers the
docs MCP server in `.mcp.json`. It does not download an SDK or run a build.

| Option | Meaning |
|---|---|
| `--workspace DIR` | Workspace to populate; created if missing |
| `--soc SOC` | `j721e`, `j721s2`, `j722s`, `j742s2` or `j784s4` |
| `--track T` | `release`, `cicd` or `dev`; detected when `--sdk` or a repo-tool workarea is given |
| `--series S` | Release flow: the series to pin, for example `10_01_00`; default the newest known |
| `--hlos H` | `linux` (default) or `qnx` |
| `--tag TAG` | CICD tag, for example `CICD.PSDK.ANALYTICS.12.01.00.01` |
| `--sdk DIR` | Existing SDK tree; checked read-only and recorded in the profile |
| `--no-mcp`, `--install-mcp-deps` | Skip the MCP server, or create a virtualenv for it (needs network) |
| `--force` | Replace existing skills, profile and `.mcp.json` (the old profile is saved as `.bak`) |

As a Claude Code plugin instead (skills, a routing hook and the docs MCP server):

```text
/plugin marketplace add TexasInstruments/ti-agentic-skills
/plugin install ti-jacinto-sdk-skills --marketplace TexasInstruments/ti-agentic-skills
```

## Three SDK flows

The flow follows **where the software was published, not its version number**. The skills never mix flows in
one workspace. The `track` field of the profile holds it.

| | `release` | `cicd` | `dev` |
|---|---|---|---|
| Where | ti.com download pages | [Processor-SDK-TDA](https://github.com/TexasInstruments/Processor-SDK-TDA) | An existing folder fetched with the `repo` tool |
| Versions | 9.x, 10.x, 11.x pinned per SoC; later series as they ship | Tags such as `CICD.PSDK.ANALYTICS.12.01.00.01` | The manifest's revision |
| Docs | Hosted on software-dl.ti.com | Not hosted; docs tarballs or `make sdk_docs` | Nearest release, or `make sdk_docs` |
| Pick it for | Production, qualification, QNX, a named older release | Latest features and fixes | Working in a multi-repository workarea |

RTOS, Linux and QNX packages of one release have different version numbers, so each is resolved on its own.

## Prompts to try

| Ask | Skill that answers |
|---|---|
| "Which SDK version should I use for a J784S4 production program?" | `sdk-select` |
| "I have a Processor-SDK-TDA checkout. Is it ready to build?" | `sdk-quick-start` |
| "Set up the 11.02.02 release for J722S on this machine." | `sdk-setup-release` |
| "I have a repo workarea for J784S4. Which repositories have local changes?" | `sdk-setup-dev` |
| "Build for J721S2 without C7x_2 and show me the flags first." | `sdk-build` |
| "Flash an SD card with this build. Show me what it will change first." | `deploy-sd` |
| "The C7x core shows crashed on my EVM. What should I check?" | `diagnostic` |
| "My board faults on about 1 in 3 cold boots. Debug it." | `debug` |

## The map

```
sdk-select ──> sdk-setup-release ─┐                         generate-kb   (any time, read-only)
          ├──> sdk-setup-cicd ────┼──> sdk-build
          └──> sdk-setup-dev ─────┘ ──┬──> firmware-build
                                                   ├──> qnx-build ──────────────┐
                                                   └──> deploy-sd ──> (boot) ───┴──> boot-flow
                                                                         │
sdk-quick-start (any time)      serial-console ──> diagnostic ──> remote-core-ipc, memory-map
                                                   vision-apps ──> tidl-deploy, tiovx-kernel
```

| Phase | Skill | Reads or writes |
|---|---|---|
| Decide | `ti-jacinto-sdk-select` | Writes `.claude/target-profile.yaml` after confirmation |
| Install | `ti-jacinto-sdk-setup-release`, `ti-jacinto-sdk-setup-cicd`, `ti-jacinto-sdk-setup-dev` | Release and CICD: downloads and runs the setup scripts after confirmation. Dev workarea: reads the workarea and marks the flow; fetching or syncing repositories only on request |
| Orient | `ti-jacinto-sdk-quick-start`, `ti-jacinto-generate-kb` | Read-only (`generate-kb` writes one file only when asked) |
| Build | `ti-jacinto-sdk-build`, `ti-jacinto-firmware-build`, `ti-jacinto-qnx-build` | Builds after confirmation |
| Put on a card | `ti-jacinto-deploy-sd`, `ti-jacinto-qnx-build` | Erases and writes the card after the user types the device back |
| Boot | `ti-jacinto-boot-flow`, `ti-jacinto-serial-console` | Read-only (`serial-console` creates a capture file) |
| Run | `ti-jacinto-vision-apps`, `ti-jacinto-tidl-deploy` | Read-only checks; copies models only after confirmation |
| Debug | `ti-jacinto-diagnostic`, `ti-jacinto-remote-core-ipc`, `ti-jacinto-memory-map` | Read-only |
| Investigate | `ti-jacinto-debug` | Records experiments; changes and power cycles only after you allow them |
| Extend | `ti-jacinto-tiovx-kernel` | Read-only wiring check |

## Step by step

1. **Choose the flow and versions** with `sdk-select`. Production, qualification, QNX, a need for hosted docs
   or a named older release (9.x, 10.x, 11.x) means a **release** from ti.com. Latest features and fixes means
   **CICD** from github.com. An existing multi-repository workarea fetched with the repo tool is the **dev**
   flow (`sdk-setup-dev`). The flow follows where the software was published, not the version number. Do not
   mix packages across flows. The skill resolves versions with `resolve-versions.py`; it does
   not guess them.
2. **Install the SDK** with the matching setup skill. The release and CICD skills verify downloads against a SHA-256 and plan the setup
   script before running it. Afterwards `verify-setup.sh` reports what is present.
3. **Orient** with `sdk-quick-start` (what is this tree?) and `generate-kb` (a fact sheet: resolved flags, enabled
   cores, firmware link names, memory regions, component versions).
4. **Build** with `sdk-build` (`make sdk`; show the configuration first). Use `firmware-build` when only the remote
   cores changed, and `qnx-build` for QNX. Both ask before a long build.
5. **Write the card** with `deploy-sd` (Linux) or `qnx-build` (QNX, three partitions). Every card step runs
   `sd-check.py` first, refuses partitions, NVMe and internal disks, and waits for the user to type the device path.
6. **Boot.** `boot-flow` classifies the boot files (U-Boot or SBL, GP or HS, `uEnv.txt`, overlays). `serial-console`
   finds the right one of the four UART ports and captures output without writing to it. The user sets switches and
   power.
7. **Run a demo** with `vision-apps` (which demo needs what) and check its models with `tidl-deploy`.
8. **When something fails,** `diagnostic` reads the running board, `remote-core-ipc` joins the IPC id table with the
   build flags and firmware links, and `memory-map` compares the generated header with the Linux overlay. For a
   problem that needs several experiments (intermittent crashes, hangs), `debug` runs the investigation: hypotheses,
   one change per experiment, repeated cold boots, evidence and a written conclusion.
9. **Add your own kernel** with `tiovx-kernel`, and check its nine wiring links per SoC.

## Safety rules the skills follow

- A destructive step (erasing a card, `make sdk_scrub`, overwriting a file) is marked in the skill and needs an
  explicit confirmation in a separate reply.
- The agent never flips switches, powers a board, or types into a console.
- Licensed software (the QNX SDP) is never downloaded. Signing keys are never read.
- A script that reads a file says what it could not see. Several skills report "missing" or "does not exist yet"
  where an SDK has not been built; that is a fact about the tree, not an error to work around.

## Debugging an issue

`ti-jacinto-debug` runs an investigation over SSH, UART and a power relay, and keeps it in a folder another
engineer can follow: `Debugging/Issue_<name>/` with `issue.md`, `plan.md`, `environment.md`,
`final_conclusion.md` and one folder per experiment (commands, logs, patches, test report). Read-only commands
run freely; anything else needs a permission the agent sets only after you say yes. Those flags catch
mistakes; they are not a sandbox.

## Docs MCP server

`mcp/jacinto-sdk-docs/` searches and reads the hosted PSDK RTOS, Linux and QNX docs for releases 9.x and
later. CICD docs are not hosted; a CICD or dev tree gets the nearest release's docs and the skills say so.
It is separate from `ti-processor-sdk-docs`, which serves the Processor SDK Linux docs. Details and manual
registration: [mcp/jacinto-sdk-docs](../mcp/jacinto-sdk-docs/README.md).

## Checking the skills

```bash
python3 tools/sync_shared.py && python3 tools/build.py && python3 tools/validate.py
for t in tests/ti-jacinto-sdk-skills/test_*.sh; do bash "$t"; done
for t in tests/ti-jacinto-sdk-skills/test_*.py; do python3 "$t"; done
python3 tools/run_evals.py --check       # eval files only; no model
```

`test_real_sdk.sh` and parts of other tests read a real SDK tree when `PSDK_TEST_PATH` is set, and skip
otherwise. `tools/run_evals.py` without `--check` calls a model and costs money. It needs `bwrap`: each run is
sandboxed so that it cannot write to the host.

Rules for these skills, in addition to [skill-spec.md](skill-spec.md):

- Scope is the ADAS SDK on the five SoCs above.
- Read `target-profile.yaml` first and ask only for what is missing.
- Never mix the `release`, `cicd` and `dev` flows, and do not call the dev flow internal: the skills are public.
- Never assume the RTOS, Linux and QNX versions match, and do not hardcode build-flag defaults.

## What has been checked

| Area | Status |
|---|---|
| Scripts | Offline regression tests with fake SDK trees and a fake board; read-only checks on a real CICD 12.01 tree and a real dev workarea |
| Evals (63) | 51 passed on an open-weight model; the other 12 passed on a second model after three fixes in the evals. Not re-run on Claude Haiku |
| SDK build, SD card writing | Not run |
| EVM boot, serial console, debug skill, on-board diagnostic | Not run on hardware |
| Releases 9.x to 11.x | Versions, file names and QNX SDP read from the ti.com download pages; none downloaded or built |

Known gaps: the CICD README names some data set files that the 12.01.00.01 release does not carry (the skills
list a tag's real assets), and the QNX build and QNX card flow have not been exercised.
