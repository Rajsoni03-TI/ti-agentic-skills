# Failure signatures

What each finding of `target-diag.sh` usually means. "Source" says where the claim comes from;
anything marked "inference" is a likely cause, not something checked on a board.

## Remote cores

| Finding | Likely cause | What to check next | Source |
|---|---|---|---|
| `/sys/class/remoteproc is missing` | Kernel without remoteproc, or the device tree has no remote core nodes, or the wrong image | `zcat /proc/config.gz \| grep REMOTEPROC`; `ls /proc/device-tree` | inference |
| `no remoteproc devices registered` | Drivers did not probe | `dmesg \| grep -i rproc` for a probe error | inference |
| `state=offline` for a core | Not started yet, or the start failed | `dmesg`; whether the firmware link exists and resolves | remoteproc ABI states |
| `state=crashed` | The core faulted after starting | Remote log (`vx_app_arm_remote_log.out`), `dmesg` | remoteproc ABI states |
| `dangling link to ...` | The firmware file the link points at is missing: the install did not copy that core's `.out`, or the SD card was updated partly | Rebuild with that core enabled and reinstall the card (`ti-jacinto-deploy-sd`) | install rules read from `makefile_linux_arm.mak` |
| Firmware link absent for a core | That core was not built (`BUILD_CPU_*=no`) | Compare with the build configuration | install rules |
| `SoC argument is X but the board model says Y` | Wrong `SOC` passed, or the wrong image on the card | Use the SoC the board model reports; reflash with the right image | script check |

## Kernel log

| Message | Meaning | Source |
|---|---|---|
| `failed to load` or `firmware ... not found` | Linux could not read the firmware file named in the remoteproc `firmware` entry | inference from the text |
| `rpmsg host is online` (virtio_rpmsg_bus) | A remote core booted and started its RPMsg endpoint | observed in kernel logs generally; not from this SDK |
| `Oops`, `Unable to handle kernel`, `BUG:` | A kernel fault | needs the full log |

## IPC and shared memory

| Symptom | Likely cause | What to check |
|---|---|---|
| `APP IPC: ERROR: Send msg N to CPU [...] failed` | That core is not running or has no IPC endpoint | Its remoteproc state; that the build and the target agree on enabled cores |
| IPC demo hangs waiting for echo | A core is running but not echoing, or an old firmware mismatches the Linux side | Same firmware and Linux versions from one build |
| Build enables a core the board does not run | `BUILD_CPU_<core>` and `ENABLE_IPC_<core>` disagree, or the firmware was not copied | `make sdk_show_config` (build skill); firmware links |
| Memory errors after changing the memory map | Linux device tree and RTOS memory map disagree | See the "Understanding and updating SDK memory map" developer note for the SoC |
| Demos fail on missing input files | `test_data` not installed | `/opt/vision_apps/test_data` |

## Mixed releases

The Linux image and the RTOS firmware must come from the same SDK build. A card assembled from
the TI.com Linux image and a CICD firmware build (or the reverse) can fail in ways that look
like memory or IPC errors. The boot partition holds a `version` file with a build tag (the local
j784s4 boot tarball's reads `20260826_adas`). Read it from the card on the host and compare it with
the build you installed; where it appears on the running target was not checked. See
`references/version-rules.md`.

## What this skill cannot see

Anything the board does before Linux starts: bootloader stage output, SBL or SPL messages, and
power or switch problems. Ask the user for the serial console log from power-on for those.
