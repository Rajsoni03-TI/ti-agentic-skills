---
name: ti-jacinto-sdk-setup-release
description: >
  Install and prepare a release of the Jacinto Processor SDK published on ti.com, of any series (9.x, 10.x or
  11.x today; older releases are supported): the PSDK RTOS package plus the Linux (or QNX) package, then run
  setup_psdk_rtos.sh and verify the tree. Use when the user has a release SDK to set up on Ubuntu 22.04 for
  j721e, j721s2, j722s, j742s2 or j784s4, or setup_psdk_rtos.sh failed. Not for a GitHub CICD checkout
  (ti-jacinto-sdk-setup-cicd) or a repo-tool workarea (ti-jacinto-sdk-setup-dev).
license: BSD-3-Clause
metadata:
  socs: "j721e,j721s2,j722s,j742s2,j784s4"
  tracks: "release"
  hlos: "linux,qnx"
---

# Set up a TI.com release of the Jacinto PSDK

A release is software published on ti.com, in any version series. The steps below were written against
11.02.02; see "Older releases" for 9.x and 10.x.

## When to use

- The profile says `track: release`, or the user has `ti-processor-sdk-rtos-<soc>-evm-<ver>`.
- `setup_psdk_rtos.sh` fails or leaves a half-built environment.

If `.claude/target-profile.yaml` is missing, run `ti-jacinto-sdk-select` first (if it is not
installed, ask the user for the SoC, HLOS and the three package versions). Never use this
skill on a `Processor-SDK-TDA` checkout.

## Inputs

Read `target-profile.yaml`: `soc`, `hlos`, `versions.rtos`, `versions.linux`, `versions.qnx`.
The three versions share `MM_mm_pp`; their last field differs. See
`references/version-rules.md`. The ADAS image is the only supported image. If the user names an older
release, use that series' versions (`python3 scripts/resolve-versions.py releases --soc <soc> --series <MM_mm_pp>`),
and do not swap in a newer one.

## Steps

1. **Check the host** (read-only): `bash scripts/preflight-release.sh [--skip-linux] <rtos-tree>`.
   It checks Ubuntu 22.04 x86_64, 20 GB free, tools, and the files in step 3. Fix `MISSING`
   items; treat `warning` lines as information. Run it again after step 3.
2. **Download** from the ti.com tool page for the SoC (links in `references/soc-matrix.md`).
   State each file's size and ask before downloading. They are large (j784s4 at 11.02.02:
   RTOS source about 3.5 GiB, prebuilt about 5.1 GiB, Linux installer about 2.4 GiB, Linux
   rootfs about 1.2 GiB). Honor `HTTPS_PROXY`. Verify every file against the SHA-256 on the
   download page: `bash scripts/verify-sha256.sh <file> <sha256>`. Stop on a mismatch.
   - RTOS: `ti-processor-sdk-rtos-<soc>-evm-<ver>.tar.gz` (source). Skip the 5 GB prebuilt
     package unless the user only wants to run prebuilt demos.
   - Data sets: `psdk_rtos_ti_data_set_<MM_mm_pp>.tar.gz` and the SoC-specific
     `..._<soc>.tar.gz`. Required to run vision apps and TIDL demos.
   - Linux: the `ti-processor-sdk-linux-adas-<soc>-evm-<ver>-Linux-x86-Install.bin`
     installer, plus `tisdk-adas-image-<soc>-evm.tar.xz` and `boot-adas-<soc>-evm.tar.gz`.
   - QNX (hlos qnx): the QNX package name and the SDP it needs depend on the release:

     | Release | QNX package | QNX SDP |
     |---|---|---|
     | 9.0.0, 9.1.0 | `ti-processor-sdk-qnx_<soc>_<ver>.tar.gz` | 7.1 |
     | 9.2.0, `j721e`, `j721s2`, `j784s4` | `ti-processor-sdk-qnx_710_<soc>_<ver>.tar.gz` | 7.1 |
     | 9.2.0, `j722s` | `ti-processor-sdk-qnx_800_<soc>_<ver>.tar.gz` | 8.0 |
     | 10.0.0 and later | `ti-processor-sdk-qnx_800_<soc>_<ver>.tar.gz` | 8.0 |

     The user installs the QNX SDP; never download it. Follow that release's QNX docs for the add-on.
     For a 7.1 release pass `QNX_SDP_VERSION=710` to every `make`.
3. **Extract the RTOS package** where the user wants the SDK (about 20 GB with builds):
   `tar xf ti-processor-sdk-rtos-<soc>-evm-<ver>.tar.gz`. Put `tisdk-adas-image-<soc>-evm.tar.xz`
   and `boot-adas-<soc>-evm.tar.gz` in the extracted RTOS root. The script looks for them
   there and stops with "Missing ..." otherwise.
4. **Linux installer** (`.bin`): needed only to customize Linux (kernel, U-Boot, device tree).
   Running TI's Linux as is does not need it. Run it as a normal user and let the user pick
   the install directory. Record it as `paths.psdk_linux`.
5. **Plan the setup run.** Show the user the command and what it does, then ask:
   `cd <rtos-tree> && export SOC=<soc> TISDK_IMAGE=adas && ./sdk_builder/scripts/setup_psdk_rtos.sh [flags]`
   Run it from the RTOS root, never from `sdk_builder/scripts`. `TISDK_IMAGE` must be set
   for every SoC except j742s2, or the script exits. It:
   - runs `sudo apt-get update` and `sudo apt-get install` for a long package list (use
     `--skip_sudo` to install them yourself; the list is in the script);
   - with PC emulation on (the default), runs `sudo ln -sf` into `/usr/lib/x86_64-linux-gnu`
     for `libDOF.so` and `libApicalSIM.so.1`; pass `--skip_pc_emulation` unless the user
     needs PC emulation;
   - downloads compilers into `~/ti` (`PSDK_TOOLS_PATH`), with `wget --no-check-certificate`,
     from dr-download.ti.com and developer.arm.com;
   - clones `core-secdev-k3`, `trusted-firmware-a`, `optee_os` and `opkg-utils` and installs
     Python packages with `pip --user`.
   Choose flags with `references/setup-flags.md`. Wait for confirmation before running.
6. **Run it** and keep the log. The script prints `ERROR: The following packages were not
   installed` for failed apt packages; report them.
7. **Verify**: `bash scripts/verify-setup.sh [--skip-linux|--firmware-only] <rtos-tree>`.
8. Update `.claude/target-profile.yaml` paths. Next: `ti-jacinto-sdk-build`.

## Older releases (9.x, 10.x)

The flow is the same: extract the RTOS package, put the Linux rootfs and boot files in its root, run
`setup_psdk_rtos.sh`, verify. The release notes of 9.0 to 11.2 name Ubuntu 22.04 as the build host.

- **File names** of the RTOS and Linux packages are the same from 9.0.0 to 11.2.2. Data sets are named by
  series (`psdk_rtos_ti_data_set_<MM_mm_pp>[_<soc>].tar.gz`); 9.0.1 ships the `09_00_00` data sets.
- **QNX** differs: see the table in step 2.
- **Sizes** differ a lot between releases. Read them, with the SHA-256, from the release's own download page:
  `https://www.ti.com/tool/download/PROCESSOR-SDK-<RTOS|LINUX|QNX>-<SOC>/<MM.mm.pp.bb>`
  (j742s2: `J742S2-PROCESSOR-<RTOS|LINUX|QNX>-SDK`).

Not checked for older releases: the setup script's flags and compiler versions. Read the release's
getting-started docs when a step does not match the tree, and say which release you checked. The scripts here
only read the tree. `verify-setup.sh` takes the compiler versions
from `.component_versions_<soc>_env`, but it also looks for fixed names such as `protobuf-3.21.12`; on an
older release a `MISSING` for one of those can mean only a different version, so check that release's
`setup_psdk_rtos.sh` before calling the tree broken.

## SoC and track differences

| | j721e | j721s2, j784s4, j742s2 | j722s |
|---|---|---|---|
| Extra compiler | C6x (`ti-cgt-c6000`) | none | none |
| C7x variant | C7100 | C7120 | C7524 |
| RTOS base | PDK | PDK | MCU+ SDK |
| TISDK_IMAGE default | none, set `adas` | none (j742s2 defaults `adas`) | none, set `adas` |

## Verify

`verify-setup.sh` ends with `setup verification passed`, and `bash scripts/jacinto-env.sh`
run from the RTOS root prints `JACINTO_TRACK=release` and the right `SOC`.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `SOC env variable should be one of ...` | `SOC` unset or wrong case | `export SOC=<lowercase soc>` |
| `TISDK_IMAGE env variable should be one of ...` | `TISDK_IMAGE` unset | `export TISDK_IMAGE=adas` |
| `ERROR: Missing .../tisdk-adas-image-...tar.xz` | Linux rootfs not in the RTOS root | Download it from the Linux package page into the RTOS root, or use `--skip_linux` if no Linux build is needed |
| `cd: toolchain` fails or `linux-devkit.sh` not found | Linux toolchain installer absent from the tree | The release docs do not say where it comes from. Check the Linux package contents and the RTOS docs (`vision_apps` Build Environment Setup). Do not invent a source; ask the user |
| wget, git or apt fail behind a proxy | Proxy not configured for each tool | Set `~/.wgetrc`, `~/.gitconfig`, `~/.curlrc` and apt proxy as in the vision apps Build Environment Setup page |
| Setup run from `sdk_builder/scripts` | Wrong directory | Run from the RTOS root |

## Docs

Vision apps "Build Environment Setup" and "Run Instructions" pages sit under
`<rtos-docs>/../vision_apps/docs/user_guide/` (`ENVIRONMENT_SETUP.html`,
`BUILD_INSTRUCTIONS.html`, `RUN_INSTRUCTIONS.html`). Get the RTOS docs URL with
`python3 scripts/resolve-versions.py docs-url --soc <soc> --os rtos`.

To look something up, use the docs MCP (`jacinto_docs_search`, then `jacinto_docs_read`) as set out in
`references/mcp-usage.md`; that file also gives the hosted URL patterns for when the MCP is not installed.
