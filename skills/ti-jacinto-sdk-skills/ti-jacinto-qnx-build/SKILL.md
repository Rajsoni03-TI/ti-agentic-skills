---
name: ti-jacinto-qnx-build
description: >
  Prepare, build and install the Jacinto Processor SDK for QNX plus RTOS: check the QNX SDP and the
  PSDK QNX package before building, run make with BUILD_QNX_MPU=yes, then create and fill the
  three-partition QNX SD card (boot, rootfs, qnxfs) with explicit confirmation. Use when the user
  wants a QNX image, hits a QNX path or SDP error, or asks which QNX version and card layout to use.
  Covers j721e, j721s2, j722s, j742s2 and j784s4 (ADAS image), on a release, CICD or dev workarea tree.
license: BSD-3-Clause
metadata:
  socs: "j721e,j721s2,j722s,j742s2,j784s4"
  tracks: "release,cicd,dev"
  hlos: "qnx"
---

# Build the Jacinto PSDK for QNX

QNX needs the RTOS package, a user-installed **QNX SDP** and a separate **PSDK QNX package**. The agent
never downloads QNX: the SDP is licensed and the user installs it. Verified here: the path rules and
install targets from the CICD 12.01.00.00 makefiles, `scripts/qnx-plan.py` against a real QNX 8.0 and a
QNX 7.1 SDP on this host, and the card layout check on a real card that already had the QNX partitions.
Not verified: a QNX build, a QNX card write, or a boot, because the PSDK QNX package was not available.

## When to use

- The user wants QNX+RTOS instead of Linux+RTOS.
- A build fails with `psdk_qnx_build.mk: No such file`, `QNX_BASE ... not found` or a wrong compiler.
- The user asks how to make or fill a QNX SD card.

Not for the Linux flow (`ti-jacinto-sdk-build`, `ti-jacinto-deploy-sd`) or for a running QNX board.

## Inputs

`.claude/target-profile.yaml` (SoC, HLOS must be `qnx`, SDK path). Ask which SDP the user installed,
8.0 or 7.1, and where. Do not assume.

## Steps

1. **Check readiness** (read-only, builds and creates nothing):
   `python3 scripts/qnx-plan.py --psdk-path <sdk> --soc <soc> [QNX_SDP_VERSION=710] [QNX_BASE=<dir>] [PSDK_QNX_PATH=<dir>]`
   It resolves the paths with the SDK's `tools_path.mak`, then tests the SDP, its host tools and target
   sysroot, the cross compiler, the PSDK QNX package and `qnx/psdk_qnx_build.mk`. It exits 1 and says what is
   missing. Defaults: SDP 8.0 (`QNX_SDP_VERSION=800`) under `~/qnx800`; `710` means 7.1 under `~/qnx710`;
   the package under `<sdk>/psdkqa`. Pass the same overrides to every later `make`. Releases 9.0.0 and 9.1.0
   use SDP 7.1; 9.2.0 uses 7.1 except j722s (8.0); 10.0.0 and later use 8.0.
2. **Stop here if anything is missing.** Tell the user what to install and where. Do not fetch the SDP,
   and do not fetch the package unless the user gives the source. Without the package even
   `make sdk_show_config` fails with `psdk_qnx_build.mk: No such file`; that is expected.
3. **Show the configuration:** `SOC=<soc> bash scripts/show-config.sh --check-paths BUILD_LINUX_MPU=no BUILD_QNX_MPU=yes [NAME=value ...]`
   (the same helper `ti-jacinto-sdk-build` uses). Fix any path it names first.
4. **Confirm the plan** with the user: SoC, SDP version, `PROFILE`, cores, `-j`, log path. A QNX build is as
   long as the Linux one.
5. **Build** from `sdk_builder/`:
   `make sdk -j$(nproc) BUILD_LINUX_MPU=no BUILD_QNX_MPU=yes [overrides] 2>&1 | tee /tmp/qnx-build.log; echo "make exit: ${PIPESTATUS[0]}"`
   Then the QNX image step: `make qnx` with the same flags (`qnx_clean` and `qnx_scrub` exist; show what
   `scrub` removes and ask first). Triage with `bash scripts/build-log-summary.sh /tmp/qnx-build.log`.
6. **Prepare the card** (destructive). The QNX card has **three** partitions made by `mk-qnx-card.sh`
   (from the PSDK QNX package; one copy was read here, so check yours): `boot` (FAT32, 128 MB), `rootfs`
   (ext4, 1 GB) and `qnxfs` (FAT32, the rest). It erases the whole device and needs `sudo`.
   - Run `python3 scripts/sd-check.py <device> --for format --layout qnx` and show the result.
   - Have the user type the device path back. Never use a device `sd-check.py` rejected, and never an
     NVMe or internal disk.
   - Run the script only after that, with the user's confirmation of this exact command.
7. **Mount and check the card:** the install targets expect the partitions mounted at
   `/media/$USER/boot`, `/media/$USER/rootfs` and `/media/$USER/qnxfs` (`tools_path.mak`).
   `python3 scripts/sd-check.py <device> --for install --layout qnx` checks labels, file systems and mounts.
8. **Install** (writes to the card; ask first), from `sdk_builder/` with the same flags as the build:
   `make qnx_fs_install_sd` for the default SPL and U-Boot flow. Other targets exist for SBL boot
   (`qnx_fs_install_sd_sbl`, `qnx_fs_install_sd_sbl_hs`, `qnx_fs_install_sd_sbl_combined`), OSPI
   (`qnx_fs_install_ospi`) and NFS (`qnx_fs_install_nfs`). `qnx_fs_install_sd` runs
   `qnx_fs_copy_spl_uboot`, `qnx_fs_install` and `qnx_fs_install_firmware`; it copies the firmware images
   to `<rootfs>/lib/firmware/<prefix>-*-fw`, removing the old ones for this SoC first. For test data:
   `make qnx_fs_install_sd_test_data`. `qnx_fs_create_sd` deletes everything on all three partitions
   (`sudo chmod` and `rm -rf` on each mount); do not run it unless the user asks for that.
9. **Boot is the user's step.** Boot switches and the serial port are in `references/evm-boot.md`. Only
   the SPL/U-Boot SD flow is described there; check the QNX docs for SBL boot.

## SoC and track differences

| | j721e | j721s2 | j722s | j742s2 | j784s4 |
|---|---|---|---|---|---|
| Firmware link prefix | `j7-` | `j721s2-` | `j722s-` | `j742s2-` | `j784s4-` |

QNX SDP default is 8.0 for all five SoCs in this makefile. The Vision Apps page still mentions 7.1, and the
PSDK QNX package version you have may expect one or the other. Ask the user, pass `QNX_SDP_VERSION`.
TDA54 uses different paths and is out of scope.

## Verify

- `qnx-plan.py` ends with `Ready to configure a QNX build.`
- `make` exit status 0, and the QNX outputs exist under `vision_apps/out/<TARGET_SOC>/<MPU_CPU>/QNX/<profile>`.
- `sd-check.py --for install --layout qnx` reports all three partitions as ok before installing.
- After install, `ls <rootfs>/lib/firmware` shows the `<prefix>-*-fw` links.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `psdkqa/qnx/psdk_qnx_build.mk: No such file` | PSDK QNX package not at `<sdk>/psdkqa` | Install it there or pass `PSDK_QNX_PATH=<dir>`; `qnx-plan.py` confirms |
| `QNX_BASE ... not found`, or `aarch64-unknown-nto-qnx8.0.0-gcc` missing | SDP not installed at the default path, or wrong version | Pass `QNX_BASE=<dir>` and the matching `QNX_SDP_VERSION` |
| Compiler is `qnx7.1.0` when you wanted 8.0 | `QNX_SDP_VERSION=710` set in the environment | Unset it or pass `800` |
| `sd-check.py` says "found N partition(s); install needs the 3" | Card was made with `mk-linux-card.sh` | Re-make it with `mk-qnx-card.sh` (erases it; ask) |
| Label is `root`, expected `rootfs` | Linux card used for QNX | Same |
| `qnx_fs_install_sd` copies nothing useful, or `cp` fails | Card not mounted at `/media/$USER/...` names | Mount at the names above, rerun the check |
| Old firmware stays on the card | Link prefix changed | `qnx_fs_install_firmware` removes `<prefix>-*-fw` for this SoC only |

## Docs

Use the docs MCP (`jacinto_docs_search`, then `jacinto_docs_read`) as set out in `references/mcp-usage.md`;
that file also gives the hosted URL patterns for when the MCP is not installed. The QNX Processor SDK docs
are a separate package; ask the user for it if the hosted pages do not cover QNX for this version.
