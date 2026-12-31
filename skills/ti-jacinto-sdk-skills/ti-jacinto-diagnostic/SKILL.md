---
name: ti-jacinto-diagnostic
description: >
  Diagnose a running Jacinto EVM booted with the PSDK Linux image: check remote core state
  (R5F and C7x via remoteproc), firmware links, kernel and RPMsg messages, reserved memory and
  the vision apps environment, then run the SDK's on-target tools (heap stats, IPC echo, remote
  log) and map symptoms to causes. Use when a board does not boot, a demo hangs or fails, a
  remote core is offline or crashed, or IPC times out. For an investigation over several
  experiments use ti-jacinto-debug. j721e, j721s2, j722s, j742s2, j784s4.
license: BSD-3-Clause
metadata:
  socs: "j721e,j721s2,j722s,j742s2,j784s4"
  tracks: "release,cicd,dev"
  hlos: "linux"
---

# Diagnose a running Jacinto target

Read-only first. Verified while writing this: the script was run on a PC and on fixture trees
(healthy, crashed core, dangling link, wrong SoC). No board was available, so none of the checks
has run against real hardware; treat the first board run as the real test.

## When to use

- The board does not reach a login prompt, a demo fails or hangs, or a remote core is not running.
- IPC or shared memory errors, or a mismatch between firmware and the Linux image.

Not for fixing a build (`ti-jacinto-sdk-build`) or card contents (`ti-jacinto-deploy-sd`).
Kernel, device tree and U-Boot problems are general Linux work: use the Linux docs through the
docs MCP.

## Inputs

The SoC, and a way to get a shell on the board: serial console (115200 8N1; ports in
`references/evm-boot.md`) or `ssh root@<ip>`. Ask the user to run commands there, or run them
over a connection the user has opened. Do not guess an IP address.

## Steps

1. **Get a shell and the report.** On the board, as root:
   `sh target-diag.sh <soc>` (copy it over, or `ssh root@<ip> sh -s -- <soc> < scripts/target-diag.sh`).
   It is read-only: it reads `/sys/class/remoteproc`, `/lib/firmware`, `/proc`, the kernel log
   and `/opt/vision_apps`, and writes nothing. Without root it says the kernel log is unreadable
   and skips those checks instead of passing them.
2. **Read the result by section**, using `references/failure-signatures.md`:
   - A PROBLEM line is a finding. A warning is context; absent firmware is normal for a core
     that was not built.
   - `no device-tree model` means the script ran on a PC, not a board; ignore the rest.
3. **If the board is up and a core is not running,** collect evidence before changing anything:
   the full `dmesg | grep -iE 'remoteproc|rproc|rpmsg'`, the firmware link targets, and
   `/sys/class/remoteproc/remoteproc*/{name,state,firmware}`. Compare the firmware names with
   the cores the build enabled (`BUILD_CPU_*`, see `ti-jacinto-sdk-build`).
4. **Run the SDK's own checks** (after `cd /opt/vision_apps && source ./vision_apps_init.sh`):
   - `./vx_app_arm_ipc.out`: sends a message to every enabled remote core and waits for the echo;
     prints `APP IPC: Done !!!` when done, and an `ERROR: Send msg ... failed` line per failure.
   - `./vx_app_heap_stats.out [-v]`: memory and OS object statistics for every enabled core; `-v`
     adds task stack statistics.
   - `./vx_app_arm_mem.out`: allocates and frees shared memory, prints physical addresses.
   - `./vx_app_load_test.out <core_id> <load_percent> <seconds>`: puts artificial load on one
     core and prints CPU load. The source requires `argc == 4`, which counts the program name,
     so it takes these three arguments; it rejects an unknown core id. This changes core load
     for the run, so ask before using it.
   These apps were read from the source, not run. The init script starts `vx_app_arm_remote_log.out`
   in the background, which prints remote core logs on the Linux console.
   Also present in the local j784s4 root file system listing (found, not run, usage not checked):
   `/usr/bin/k3conf` (TI's SoC configuration and status tool) and `/usr/bin/rpmsg_char_simple`
   (an RPMsg character-device example). Run either with `--help` first and tell the user what it
   does before using it.
5. **Report**: what failed, the evidence (quote the lines), the most likely cause from
   `references/failure-signatures.md`, and what you did not check. Do not restart cores or
   rewrite firmware links without asking; that changes the board's state.

## SoC and track differences

| | j721e | j721s2 | j722s | j742s2 | j784s4 |
|---|---|---|---|---|---|
| Firmware link prefix | `j7-` | `j721s2-` | `j722s-` | `j742s2-` | `j784s4-` |
| Link names | `mcu-r5f0_0`, `main-r5f0_0/1`, `main-r5f1_0/1`, `c66_0/1`, `c71_0` | `mcu-r5f0_0`, `main-r5f0_0/1`, `main-r5f1_0/1`, `c71_0/1` | `main-r5f0_0`, `c71_0/1` | `mcu-r5f0_0`, `main-r5f0_0/1`, `main-r5f1_0/1`, `main-r5f2_0/1`, `c71_0` to `c71_2` | same as j742s2 plus `c71_3` |
| Linux serial port | port 0 | port 0 | port 2 | port 0 | port 0 |

Link names are from a dry run of the SDK's install rules (`make -n linux_fs_stage`), not from a
board. The names the kernel sees under `/sys/class/remoteproc` come from the device tree and
differ from these; match them through the `firmware` file.

## Verify

`target-diag.sh` ends with `no problems found`, every enabled core shows `state=running`, and
`./vx_app_arm_ipc.out` ends with `APP IPC: Done !!!` with no `ERROR` line.

## Troubleshooting

See `references/failure-signatures.md`. If nothing matches, say so, give the evidence, and
ask for the full boot log from the serial console; do not invent a cause.

## Docs

Vision apps docs: "Run Instructions" and the developer notes on IPC design, bootloaders and the
memory map (`psdk_rtos/docs/user_guide`, release docs; nearest match for a CICD tree).

To look something up, use the docs MCP (`jacinto_docs_search`, then `jacinto_docs_read`) as set out in
`references/mcp-usage.md`; that file also gives the hosted URL patterns for when the MCP is not installed.
