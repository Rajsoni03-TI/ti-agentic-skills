---
name: ti-jacinto-sdk-setup-cicd
description: >
  Set up the GitHub CICD flow of the Jacinto Processor SDK (Processor-SDK-TDA on github.com, tags named
  CICD.PSDK.ANALYTICS.*, whatever the version series): clone with git-lfs, check out a tag, stage and verify the release assets, run setup.sh
  and verify the tree. Use when the profile says track cicd, the user has a Processor-SDK-TDA checkout, a checkout
  is on a different tag than setup.sh names, setup.sh failed, or the user asks whether a CICD tree is fully set up
  (verify-setup.sh, read-only). Covers j721e, j721s2, j722s, j742s2 and j784s4.
  Not for packages downloaded from ti.com (any series); use ti-jacinto-sdk-setup-release. Not for a repo-tool
  workarea; use ti-jacinto-sdk-setup-dev.
license: BSD-3-Clause
metadata:
  socs: "j721e,j721s2,j722s,j742s2,j784s4"
  tracks: "cicd"
  hlos: "linux,qnx"
---

# Set up the Jacinto PSDK CICD flow

One git repository serves all five SoCs, selected with `SOC=`. The release artifacts
(Linux rootfs, bootfs, toolchain, libraries) are assets of the same GitHub release tag.

## When to use

- The profile says `track: cicd`, or the user has a `Processor-SDK-TDA` checkout.
- `setup.sh` fails, or the checkout and the downloaded artifacts may not match.

If `.claude/target-profile.yaml` is missing, run `ti-jacinto-sdk-select` first (if it is not
installed, ask for the SoC and the tag). Never use this skill on a
`ti-processor-sdk-rtos-<soc>-evm-<ver>` tree.

## Inputs

`soc`, `hlos` and `versions.cicd_tag` from the profile. Only `TISDK_IMAGE=adas` is in
scope; `setup.sh` also accepts `edgeai`, so refuse it.

## Steps

1. **Check the host** (read-only), before cloning:
   `bash scripts/preflight-cicd.sh --host-only <parent-dir>`. It needs `git-lfs`
   (the repository keeps its libraries and binaries in LFS), x86_64, `wget`, and room for
   the checkout plus downloads. Plan for 20 GB.
2. **Pick and confirm the tag.** `python3 scripts/resolve-versions.py cicd-tags --live`
   lists tags newest first. Names, sizes and digests for a tag come from
   `python3 scripts/resolve-versions.py cicd-assets --tag <TAG> --soc <soc>`. Asset names
   change between tags, so list them; do not build names from the README. Details in
   `references/cicd-assets.md`.
3. **Clone and check out the tag** (a checkout measured 3.4 GiB, of which 1.5 GiB was git data; ask first):
   `git clone https://github.com/TexasInstruments/Processor-SDK-TDA.git && cd Processor-SDK-TDA && git checkout <TAG>`
   `setup.sh` has its tag written into it (`CICD_TAG=`) and downloads that tag's assets.
   Running it from a checkout at another commit pulls mismatched artifacts. After
   checkout, `grep '^CICD_TAG=' setup.sh` must print the tag you chose; if not, stop and
   tell the user.
4. **Stage and verify the large downloads** (recommended). `setup.sh` runs `wget` with no
   checksum check, skips any file already present, then extracts the rootfs and executes
   the devkit installer. Print the plan, review it with the user, then run it:
   `python3 scripts/resolve-versions.py cicd-assets --tag <TAG> --soc <soc> --plan .`
   It downloads the rootfs, bootfs, devkit and TIDL libs and checks each against the
   SHA-256 GitHub publishes. Stop on any `MISMATCH`.
5. **Run preflight on the checkout:** `SOC=<soc> bash scripts/preflight-cicd.sh .`
   It fails when HEAD is not the tag `setup.sh` names.
6. **Plan the setup run and ask.** `export SOC=<soc> TISDK_IMAGE=adas && ./setup.sh`
   Run it from the checkout root. It uses `set -e`, so a failed download stops it. It then
   runs `./sdk_builder/scripts/setup_psdk_rtos.sh` with no flags, which means:
   - `sudo apt-get install` for a long package list and `sudo ln -sf` into
     `/usr/lib/x86_64-linux-gnu` (PC emulation is on by default);
   - compilers downloaded into `~/ti`, and `core-secdev-k3`, `trusted-firmware-a`,
     `optee_os`, `opkg-utils` cloned, plus `pip --user` packages.
   `setup.sh` cannot pass flags through. To skip PC emulation, QNX dependencies or sudo,
   see "Running with flags" in `references/cicd-assets.md`. Wait for confirmation.
7. **Verify:** `SOC=<soc> bash scripts/verify-setup.sh [--skip-linux|--firmware-only] .`
   It checks the exact compiler versions the SDK recorded, the extracted rootfs, bootfs
   and sysroots, the mmalib link for this SoC, and the staged devkit.
8. Update `.claude/target-profile.yaml` paths. Next: `ti-jacinto-sdk-build`.

## SoC and track differences

| | j721e | j721s2, j784s4, j742s2 | j722s |
|---|---|---|---|
| C7x library asset | `mmalib_obj_C7100_*` | `mmalib_obj_C7120_*` | `mmalib_obj_C7524_*` |
| Extra downloads | `dsplib_c66x`, `mathlib_c66x` `.bin` installers | none | none |
| Extra compiler | C6x | none | none |

All SoCs also get `tidl_libs.tar.gz`, `tisdk-adas-image-<soc>-evm.tar.xz`,
`boot-adas-<soc>-evm.tar.gz` and `linux-devkit-<soc>.sh`.

## Verify

`verify-setup.sh` ends with `setup verification passed`, and `bash scripts/jacinto-env.sh`
from the checkout prints `JACINTO_TRACK=cicd` and `JACINTO_VERSION=<TAG>` with no warning.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `checkout is at <A> but setup.sh downloads artifacts for <B>` | HEAD is not the tag `setup.sh` names | `git checkout <tag>`, then confirm `CICD_TAG=` |
| LFS files are small text pointers | `git-lfs` missing at clone time | `sudo apt install git-lfs && git lfs install && git lfs pull` |
| `SOC is not set` / `TISDK_IMAGE is not set` | Variables not exported | `export SOC=<lowercase soc> TISDK_IMAGE=adas` |
| Re-running `setup.sh` downloads the 500 MB devkit again | It renames the file, then checks for the old name | Expected; stage a verified copy as `toolchain/linux-devkit-<soc>.sh` or accept the download |
| `mmalib link is dangling` | Link left by a run for another SoC | Re-run `setup.sh` with the right `SOC` |
| Dangling `libDOF.so` / `libApicalSIM.so.1` links | PC emulation links point into `vhwa_c_models/`, which `setup.sh` does not download | Skip PC emulation, or fetch `vhwa_c_models.tar.gz` (see references) |
| `protobuf-3.21.12` missing, but `protobuf-3.21.12.tar.gz` is in the SDK root | `setup_psdk_rtos.sh` expects the download to be named `v3.21.12.tar.gz`; a `wget` replacement that keeps the server's name (seen with an `aria2c` wrapper function) leaves `protobuf-3.21.12.tar.gz`, and the extract step fails | Ask first, then `tar xf protobuf-3.21.12.tar.gz` in the SDK root. Seen on a real run; the only build use found is `TIDL_PROTOBUF_PATH` for the TIDL ONNX runtime, not confirmed to matter for `make sdk` |
| `wget` or `git` fail behind a proxy | Proxy not set for each tool | Configure `~/.wgetrc`, `~/.gitconfig`, apt proxy |

## Docs

CICD docs are not hosted. Each release attaches `ti-processor-sdk-rtos-<MM_mm_pp_bb>-docs_only_<soc>.tar.gz`
and `processor-sdk-linux-<soc>-docs.tar.gz` (not inspected), and `make sdk_docs` builds
them locally. Say so if you fall back to the nearest release's docs.

To look something up, use the docs MCP (`jacinto_docs_search`, then `jacinto_docs_read`) as set out in
`references/mcp-usage.md`; that file also gives the hosted URL patterns for when the MCP is not installed.
