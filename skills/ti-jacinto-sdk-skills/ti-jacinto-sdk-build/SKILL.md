---
name: ti-jacinto-sdk-build
description: >
  Build the Jacinto Processor SDK with sdk_builder: show the configuration a build will use (the flags make
  resolves) without building, change build flags, choose Linux+RTOS, QNX+RTOS or PC emulation mode, profile and
  enabled cores, run make sdk, find the outputs and triage build failures. Use when the user asks what a build will
  use, wants to build, rebuild, change a flag, or fix a build error on j721e, j721s2, j722s, j742s2 or j784s4
  (ADAS image). Clean and scrub delete build output: never run sdk_clean or sdk_scrub without the user confirming
  that exact command, so do not run them on a request to "clean everything". For facts of the tree, such as which
  cores are enabled, use ti-jacinto-generate-kb.
license: BSD-3-Clause
metadata:
  socs: "j721e,j721s2,j722s,j742s2,j784s4"
  tracks: "release,cicd,dev"
  hlos: "linux,qnx"
---

# Build the Jacinto PSDK

Builds run from `sdk_builder/` with `make sdk`. Setup must be complete first (see
`ti-jacinto-sdk-setup-release` or `ti-jacinto-sdk-setup-cicd`). Verified here: the
configuration, flag overrides and path checks, by running `make sdk_show_config` and
`make sdk_check_paths` on a CICD 12.01.00.00 checkout for all five SoCs. A full build was
not run while writing this skill, so the output paths below come from the vision apps docs
and the makefiles.

## When to use

- Build, rebuild or clean the SDK; switch between Linux+RTOS, QNX+RTOS and PC emulation.
- Enable or disable a core (`BUILD_CPU_*`), change `PROFILE`, or check what a flag resolves to.
- A build failed and needs triage.

Not for SD card install (`ti-jacinto-deploy-sd`) or editing the memory map.

## Inputs

Read `.claude/target-profile.yaml` (SoC, HLOS, paths). `SOC` must be exported in lowercase
and `TISDK_IMAGE=adas`. If SDK state is unknown, run `ti-jacinto-sdk-quick-start` first (if
not installed, run `ls` for `targetfs`, `toolchain/sysroots` and `.component_versions_<soc>_env`).

## Steps

1. **Show the configuration** (read-only, no build):
   `SOC=<soc> bash scripts/show-config.sh --check-paths [NAME=value ...]`
   It prints the variables make resolves, with any overrides you pass. `--check-paths`
   runs `sdk_check_paths`, which only tests that directories exist and names the first
   one missing. Fix that before building. Details on the flags are in
   `references/build-flags.md`.
2. **Choose the mode** and set it on the command line (preferred, since the tracked
   `build_flags.mak` stays clean) or in `sdk_builder/build_flags.mak`:

   | Mode | Flags |
   |---|---|
   | Linux+RTOS (default) | `BUILD_TARGET_MODE=yes BUILD_LINUX_MPU=yes BUILD_QNX_MPU=no BUILD_EMULATION_MODE=no` |
   | QNX+RTOS | `BUILD_LINUX_MPU=no BUILD_QNX_MPU=yes`; also needs the PSDK QNX package and a QNX SDP (see below) |
   | PC emulation | `BUILD_EMULATION_MODE=yes BUILD_TARGET_MODE=no` |

   QNX paths, read from `sdk_builder/tools_path.mak` (CICD 12.01.00.00): `QNX_SDP_VERSION`
   defaults to `800` (SDP 8.0; `710` selects 7.1), `QNX_BASE` defaults to `~/qnx800` for
   800, and the PSDK QNX package is expected at `<sdk-root>/psdkqa` (`PSDK_QNX_PATH`).
   Override any of them on the command line. Without the PSDK QNX package even
   `sdk_show_config` fails with `psdk_qnx_build.mk: No such file`, which is expected, not a
   bug. Check that the paths exist and never download the QNX SDP, which is licensed.
3. **Confirm the plan with the user** before a long build: SoC, mode, `PROFILE`
   (`release`, `debug` or `all`), cores, `-j` value, and the log path.
4. **Build**: `cd sdk_builder && make sdk -j$(nproc) [NAME=value ...] 2>&1 | tee /tmp/sdk-build.log`
   or `./make_sdk.sh`, which uses all CPUs and writes errors to `/tmp/sdk_build_errors.log`.
   `make sdk` runs `sdk_check_paths` first, so an incomplete setup fails in seconds.
   Builds take a long time (the 12.01.00.01 release notes quote about 19 to 24 minutes on
   j721e with 28 threads); use a background run and report progress, not silence.
5. **Find the outputs.** Per the docs, under `vision_apps/out/`:
   `<TARGET_SOC>/<MPU_CPU>/LINUX/<profile>` (A72 or A53 Linux binaries),
   `<TARGET_SOC>/R5F/<RTOS>/<profile>` and `<TARGET_SOC>/<C7x>/<RTOS>/<profile>` (firmware).
   Confirm with `ls vision_apps/out`; do not assume a path that does not exist.
6. **On failure:** `bash scripts/build-log-summary.sh /tmp/sdk-build.log`. It reports the
   first make and compiler errors and matches known setup problems. Fix the first error,
   not the last.
7. **Clean only when needed.** `make sdk_clean` removes objects. `make sdk_scrub` deletes
   all generated files, including prebuilt copies the next build must regenerate. Show what
   it will delete and ask before running either. Switching `BUILD_CPU_MCU1_0` on or off
   changes the boot files, so re-install the bootfs and targetfs to the SD card afterwards.

Next: `ti-jacinto-deploy-sd` to put the result on an SD card.

## SoC and track differences

| | j721e | j721s2 | j722s | j742s2 | j784s4 |
|---|---|---|---|---|---|
| RTOS base (`RTOS_SDK`) | `pdk` | `pdk` | `mcu_plus_sdk` | `pdk` | `pdk` |
| R5F cores on | MCU2_x, MCU3_x | MCU2_x, MCU3_x | MCU2_0 | MCU2_x to MCU4_x | MCU2_x to MCU4_x |
| C7x cores on | 1 (+2 C66x) | 2 | 2 | 3 | 4 |
| ETHFW default | yes | no | no | no | yes |
| HS default (`adas`) | 0 | 0 | 1 | 1 | 0 |

These match `make sdk_show_config` on the CICD checkout. A release package may differ
slightly, so run step 1 on the installed tree. Release docs name the CPU flag file
`vision_apps_build_flags.mak`; the CICD checkout keeps those flags in
`platform_build_flags.mak`. Search both: `grep -l BUILD_CPU_ sdk_builder/*.mak`.

## Verify

- Step 1 shows the flags you intend, and `sdk_check_paths` ends with `# SDK paths OK !!!`.
- The build exits 0 and `vision_apps/out/` holds the outputs for your mode and profile.
- Keep the exact command and flags in the user's notes; a build is not reproducible without them.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `SOC env variable should be set to one of ...` | `SOC` unset or wrong case | `export SOC=<lowercase soc>` |
| `.../toolchain/sysroots/... not found` | Linux devkit not installed | Finish setup, or build with `BUILD_LINUX_MPU=no` |
| `.../usr/include not found` | `targetfs/` missing or empty | Finish setup (rootfs extraction) |
| `ti-cgt-... not found` or `.component_versions_<soc>_env is missing` | Compilers not installed | Run `setup_psdk_rtos.sh` |
| `core-secdev-k3` not found | Not cloned | Run setup |
| Link errors only with `-j`, pass with `-j1` | Parallel race fixed in CICD 12.01.00.01 release notes | Update to that tag or later, or retry with fewer jobs; this is from the release notes and was not reproduced here |
| `psdkqa/qnx/psdk_qnx_build.mk: No such file` | PSDK QNX package not at `<root>/psdkqa` | Install it there or pass `PSDK_QNX_PATH=<dir>` |
| `QNX_BASE ... not found` | QNX SDP path wrong | Pass `QNX_BASE=<SDP dir>` and the matching `QNX_SDP_VERSION` |
| ETHFW errors on j721s2, j722s, j742s2 | ETHFW is not supported there | Leave `BUILD_ENABLE_ETHFW` at its default |
| Build wants a core you turned off | Dependencies between cores | Building MCU2_1 forces MCU2_0; MCU2_0 must stay on for vision apps |

## Docs

Vision Apps "Build Instructions" (`vision_apps/docs/user_guide/BUILD_INSTRUCTIONS.html` in
the release docs) is the reference for modes and flag tables. For a CICD tree it applies
as the nearest release, not an exact match. The vision apps page still says QNX SDP 7.1,
but the CICD makefile defaults to 800 (8.0) and the QNX packages are named `_800_`. Ask the
user which SDP they installed and pass `QNX_SDP_VERSION` to match.

To look something up, use the docs MCP (`jacinto_docs_search`, then `jacinto_docs_read`) as set out in
`references/mcp-usage.md`; that file also gives the hosted URL patterns for when the MCP is not installed.
