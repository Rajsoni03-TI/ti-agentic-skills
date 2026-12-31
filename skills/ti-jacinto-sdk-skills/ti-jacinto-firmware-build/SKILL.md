---
name: ti-jacinto-firmware-build
description: >
  Check the remote-core firmware state of a Jacinto Processor SDK: which firmware images are built, staged and
  on an SD card (R5F, C66x, C7x), and whether the Linux firmware links are current; use fw-plan.py to report
  it. Also rebuild the firmware with make firmware when only remote cores changed, or explain what make firmware
  does and which names Linux expects. Covers j721e, j721s2, j722s, j742s2 and j784s4 (ADAS image), Linux HLOS,
  on a release, CICD or dev workarea tree.
license: BSD-3-Clause
metadata:
  socs: "j721e,j721s2,j722s,j742s2,j784s4"
  tracks: "release,cicd,dev"
  hlos: "linux"
---

# Build and check remote-core firmware

`make firmware` in `sdk_builder/` builds the SDK for Linux in release and copies the stripped
firmware images to `<sdk>/psdk_fw/<soc>/<FIRMWARE_SUBFOLDER>/`. Verified here: the target's
recipe (`make -n`), the install rules, and `scripts/fw-plan.py` on a CICD 12.01.00.00 checkout
for all five SoCs and on a fake tree with built images. A real firmware build was not run.

## When to use

- Only the remote-core code changed and the user wants new firmware images.
- An image or its link under `/usr/lib/firmware` is missing, stale or points nowhere.
- The user asks which images and link names Linux expects for a core.

Not for a full or QNX build (`ti-jacinto-sdk-build`), for writing the SD card
(`ti-jacinto-deploy-sd`) or for a running board (`ti-jacinto-diagnostic`).

## What `make firmware` really does

From `sdk_builder/makerules/makefile_linux_arm.mak`:

1. `PROFILE=release BUILD_EMULATION_MODE=no BUILD_QNX_MPU=no BUILD_APP_RTOS_LINUX=yes make sdk`
2. `make update_fw`, which runs `linux_fs_stage` and then copies
   `/tmp/tivision_apps_targetfs_stage/usr/lib/firmware/<FIRMWARE_SUBFOLDER>/*` to `psdk_fw/`.

So it is not a firmware-only compile: step 1 is the whole SDK build in release, only faster when
objects from an earlier build are still there. `linux_fs_stage` deletes and recreates
`/tmp/tivision_apps_targetfs_stage` and its boot-file counterpart, so tell the user before running it
if another build or install may be using that staging directory.

`sdk_builder/make_firmware.sh` wraps it with `-j<cpus>`, but it **exits 0 even when make fails**
(checked by running it with a make that fails). Do not trust its exit code. Check the log, and run
`scripts/fw-plan.py` afterwards.

## Inputs

`.claude/target-profile.yaml` (SoC, SDK path). The SDK must be set up and `sdk_check_paths` must pass
(`ti-jacinto-sdk-build` step 1). `SOC` lowercase, `TISDK_IMAGE=adas`.

## Steps

1. **Report the current state** (read-only):
   `python3 scripts/fw-plan.py --psdk-path <sdk> --soc <soc>`
   For each enabled core it shows the image name, whether a built image and a staged copy exist, and
   their size and time. Add `--card-root <mounted root partition>` to compare with a card: it reports
   whether the image on the card matches the staged one (SHA-256) and whether the link exists, points
   to the image, or is broken. Cores that are off, or have no flag on this SoC, are listed as not
   shown with the reason.
2. **Decide what to change.** Core on/off flags are in `ti-jacinto-sdk-build`
   (`BUILD_CPU_*`). Turning `BUILD_CPU_MCU1_0` on or off changes the boot files, so a firmware-only
   refresh is not enough; hand over to `ti-jacinto-sdk-build` and `ti-jacinto-deploy-sd`.
3. **Confirm with the user:** SoC, cores, that profile is forced to release, `-j` value, log path, and
   the staging directory note above.
4. **Build** from `sdk_builder/`, with a log you can read afterwards:
   `make firmware -j$(nproc) [NAME=value ...] 2>&1 | tee /tmp/fw-build.log; echo "make exit: ${PIPESTATUS[0]}"`
   Use the make exit status shown, not the wrapper's. `FIRMWARE_VARS` sets `PROFILE=release`,
   `BUILD_EMULATION_MODE=no`, `BUILD_QNX_MPU=no` and `BUILD_APP_RTOS_LINUX=yes` in the environment of the
   sub-makes. A value exported in the shell is therefore overridden, but a `NAME=value` on the `make`
   command line is passed down and wins (checked with a small makefile, and with
   `make -n update_fw PROFILE=debug`, which switches the source directory to `.../debug`; the full sdk
   step with a command-line override was not run). So `make firmware PROFILE=debug` should build debug
   images; check with `fw-plan.py --profile debug`. The default and the wrapper give release.
5. **Check the result:** `python3 scripts/fw-plan.py ...` again. Every enabled core should show a built
   image and a staged copy with a new time. If not, `bash scripts/build-log-summary.sh /tmp/fw-build.log`
   names the first error.
6. **Install is a separate step.** Copying to a card or target file system is done by
   `make linux_fs_install_sd` (see `ti-jacinto-deploy-sd`), which also deletes old firmware links
   first (`CLEAN_COPY_FROM_STAGE`), or `make linux_fs_install_nfs` for an NFS root. The makefile also has
   `linux_fs_install_sd_ip`, which mounts the running board's root over sshfs with `J7_IP_ADDRESS`; it
   was read but not run here. Ask before any of them. Then rerun step 1 with `--card-root`.

## Firmware names

Image names are `vx_app_rtos_linux_<core>.out`. Linux loads them through links named
`<prefix>-<name>-fw` in `/usr/lib/firmware`, where the prefix is `j7` for j721e and the SoC name for
the others. The core-to-name table, for example `mcu2_0` to `main-r5f0_0`, `c7x_1` to `c71_0`, is in
`ti-jacinto-diagnostic` and is printed per SoC by `ti-jacinto-generate-kb`. On HS devices (`HS=1`) a
signed `.signed` image and a `-fw-sec` link are made too; `fw-plan.py` does not check those.

## SoC differences

| | j721e | j721s2 | j722s | j742s2 | j784s4 |
|---|---|---|---|---|---|
| Enabled cores by default | C66x 1-2, C7x 1, MCU2 0-1, MCU3 0-1 | C7x 1-2, MCU2 0-1, MCU3 0-1 | C7x 1-2, MCU2 0 | C7x 1-3, MCU2-4 0-1 | C7x 1-4, MCU2-4 0-1 |
| MCU1_0 image copied | no (default off) | no (default off) | never (prebuilt) | no (default off) | no (default off) |

From `make sdk_show_config` and the makefile on the CICD checkout; a release package may differ, so run
step 1 on the installed tree.

## Verify

- `fw-plan.py` shows no "missing" for an enabled core and prints no "no built image" line.
- With `--card-root`, every enabled core reads `image matches staged` and a link that points to the image.
- The `make` exit status you printed is 0.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Wrapper script ends normally but images are old | `make_firmware.sh` exits 0 on failure | Read `/tmp/fw-build.log`; use `build-log-summary.sh` |
| `sdk_check_paths` errors first | Setup incomplete | `ti-jacinto-sdk-setup-*`, then `ti-jacinto-sdk-build` step 1 |
| Built image exists, staged copy missing | `update_fw` did not run or failed | Run `make update_fw` with the same flags; check the log |
| Card image `DIFFERS from staged` | Card has an older build | Install again (step 6), after asking |
| Link `is broken` on the card | Image name or subfolder changed (for example `FIRMWARE_SUBFOLDER`) | Reinstall; do not hand-edit links |
| Core absent from the table | Off, or no flag on this SoC | See the "Not listed" line for the reason |
| Build wants a different core set | Core dependencies | MCU2_1 needs MCU2_0; see `ti-jacinto-sdk-build` |

## Docs

Vision Apps build instructions in the release docs describe the flags. Use the docs MCP
(`jacinto_docs_search`, then `jacinto_docs_read`) as set out in `references/mcp-usage.md`; that file
also gives the hosted URL patterns for when the MCP is not installed.
