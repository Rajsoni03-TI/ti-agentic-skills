---
name: ti-jacinto-remote-core-ipc
description: >
  Explain and check how the A-core and the remote cores (R5F, C66x, C7x) talk in the Jacinto SDK:
  the IPC CPU id table, which cores a build enables, the ENABLE_IPC macro and the firmware link each
  core needs, and the on-target IPC test apps. Includes a read-only checker that joins the id table, the
  build flags and the firmware rules per SoC. Use when IPC fails or hangs, a core is missing from the
  IPC list, or the user asks how the SDK's IPC and remote log work. Covers j721e, j721s2, j722s, j742s2, j784s4.
license: BSD-3-Clause
metadata:
  socs: "j721e,j721s2,j722s,j742s2,j784s4"
  tracks: "release,cicd,dev"
  hlos: "linux,qnx"
---

# Remote core IPC

Vision apps IPC is built into `app_utils` (`utils/ipc`) and the platform layer (`platform/utils/ipc`). A build enables a
core when `BUILD_CPU_<core>=yes`, which defines `ENABLE_IPC_<core>`; the id of each core comes from a per-SoC table in
`app_utils/utils/ipc/include/app_ipc.h`. On Linux the transport is rpmsg through `ti_rpmsg_char`
(`app_ipc_linux_rpmsg_char.c`). Verified here: the table, the build rules and `scripts/ipc-cores.py` on the CICD
12.01.00.00 checkout for all five SoCs, and on fake trees with each fault introduced in turn. The IPC test apps
were read, not run. No board was available, so nothing here shows IPC working on hardware.

## When to use

- `vx_app_arm_ipc.out` prints an error, or hangs waiting for echoes.
- A core is missing from the list of IPC cores, or the build and the board disagree on which cores exist.
- The user asks how the host talks to a core, which id a core has, or what `vx_app_arm_remote_log.out` does.

Not for memory regions (`ti-jacinto-memory-map`), for the firmware images and links (`ti-jacinto-firmware-build`) or
for the live core state (`ti-jacinto-diagnostic`).

## Inputs

SoC, SDK path. For a board problem: the console log (`ti-jacinto-serial-console`) and the output of
`ti-jacinto-diagnostic`.

## Steps

1. **Join the SDK's own tables** (read-only):
   `python3 scripts/ipc-cores.py --psdk-path <sdk> --soc <soc>`
   One row per core: IPC id, `BUILD_CPU_*` value, the `ENABLE_IPC_*` macro that value defines, and the Linux firmware
   link name. A PROBLEM line means a core is enabled in the build but has no IPC id for this SoC, or no firmware link
   rule. A core with an id and the flag off is listed, not failed: MCU1_0 and MCU1_1 are off by default
   (`MCU1_1` is kept off because the MCU R5F runs in lock-step; building `MCU2_1` forces `MCU2_0` on).
2. **Explain the test apps from their source.** `vx_app_arm_ipc.out` (`app_ipc/main_ipc.c`) sends five notify messages
   (`0xDEAD0000 | n`) to every enabled core except itself, waits 10 s for the echoes, then runs the remote service test
   against each core, and ends with `APP IPC: Done !!!`. Its error lines are `APP IPC: ERROR: Send msg N to CPU [...] failed`.
   `vx_app_arm_remote_log.out` (`app_remote_log`) prints remote-core log output on the host; `vision_apps_init.sh` starts it
   in the background. `vx_app_heap_stats.out` and `vx_app_arm_mem.out` report heap and memory use. Running any of them
   on the target is the user's step; `ti-jacinto-diagnostic` describes the on-target flow.
3. **Match the library's own messages to causes.** The Linux IPC code prints `IPC: ERROR: Unable to create TX channels for CPU
   [<name>]` when it cannot open the rpmsg channel to a core, `IPC: ERROR: Invalid cpu id in enabled_cpu_id_list @ index N`
   when the platform's list and the table disagree, `IPC: ERROR: Unable to mmap tiovx obj desc memory` or `... log rt memory`
   when the shared regions cannot be mapped, and `IPC: TX: FAILED: <src> -> <dst> (port N) msg = 0x...` on a failed send.
   These strings are from `app_ipc_linux.c` and `app_ipc_linux_rpmsg_char.c`; the causes below are inference.
4. **Report** the checker table, the log lines you matched, and what you could not see (the board's live state).

## Likely causes (inference, not observed)

| Symptom | Likely cause | Check |
|---|---|---|
| `Unable to create TX channels for CPU [C7x_1]` | That core's firmware is not running, or its rpmsg endpoint is not up | `ti-jacinto-diagnostic` (state and firmware link); `ti-jacinto-boot-flow` (`dorprocboot`) |
| Send fails to one core only | That core is off in the build, or crashed | `ipc-cores.py` flag column; remoteproc state |
| `Unable to mmap tiovx obj desc memory` | The shared region is not reserved or the map differs | `ti-jacinto-memory-map` |
| IPC works for R5F but not C7x (or the reverse) | One firmware family missing or from another build | `ti-jacinto-firmware-build` (`fw-plan.py --card-root`) |
| Echo wait hangs | Core running but not echoing, or firmware and Linux from different builds | Compare the boot partition `version` with the build |
| Build and board disagree on cores | `BUILD_CPU_*` changed after the firmware was installed | Rebuild and reinstall; the build touches `app_init.c` when the enabled-core list changes (`CHECK_IPC_CORES` in `platform/Makefile`) |

## SoC differences

The id table differs per SoC. From `app_ipc.h` on the CICD checkout:

| | j721e | j721s2 | j722s | j742s2 | j784s4 |
|---|---|---|---|---|---|
| Ids (after MPU1_0 = 0) | MCU1_0, MCU1_1, MCU2_0/1, MCU3_0/1, C6x_1/2, C7x_1 | MCU1_0, MCU1_1, MCU2_0/1, MCU3_0/1, C7x_1/2 | MCU1_0, MCU2_0, C7x_1/2, MCU_R5F | MCU1_0/1, MCU2_0/1, MCU3_0/1, MCU4_0/1, C7x_1 to 3 | MCU1_0/1, MCU2_0/1, MCU3_0/1, MCU4_0/1, C7x_1 to 4 |
| `APP_IPC_CPU_MAX` | 10 | 9 | 6 | 12 | 13 |

j722s lists `MCU_R5F` in the table with no `BUILD_CPU_` flag in this checkout; `ipc-cores.py` reports that. The
numbers are SoC-specific, so never reuse an id from another SoC.

## Verify

- `ipc-cores.py` ends with `no problems found` for the SoC.
- On the board (user): `./vx_app_arm_ipc.out` ends with `APP IPC: Done !!!` and no `ERROR` line.

## Docs

Use the docs MCP (`jacinto_docs_search`, then `jacinto_docs_read`) as set out in `references/mcp-usage.md` for the IPC
and remote-core pages of your release; that file also gives the hosted URL patterns for when the MCP is not installed.
