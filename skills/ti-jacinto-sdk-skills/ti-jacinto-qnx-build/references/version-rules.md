# Choosing the SDK flow and version

A Jacinto tree comes from one of three flows. The flow is decided by where the software was
published, not by its version number. Pick one per workspace and do not mix them.

| | Release | CICD | Dev workarea |
|---|---|---|---|
| Published on | ti.com (`ti.com/tool/PROCESSOR-SDK-<SOC>`; j742s2: `J742S2-PROCESSOR-SDK`) | github.com (`TexasInstruments/Processor-SDK-TDA`) | not published; fetched with the `repo` tool |
| Version series | Any: 9.x, 10.x, 11.x today, and later series as they ship | Any; 12.x today, and ahead of the newest release | The manifest's revision |
| Version name | `MM_mm_pp_bb` per package, for example `10_01_00_04` | tag `CICD.PSDK.ANALYTICS.12.01.00.01` | manifest file plus branch or tag |
| Packages | RTOS, Linux and QNX are separate downloads per SoC | One repo for all SoCs, selected with `SOC=` | Many component repositories in one folder |
| Linux rootfs, bootfs, toolchain | In the Linux package | Release assets of the same tag | Fetched into the workarea by its own scripts |
| Docs | Hosted on software-dl.ti.com | Not hosted. Each release attaches docs-only tarballs (RTOS: `ti-processor-sdk-rtos-<MM_mm_pp_bb>-docs_only_<soc>.tar.gz`, Linux: `processor-sdk-linux-<soc>-docs.tar.gz`); `make sdk_docs` also builds them locally | Same as the nearest release; `make sdk_docs` |
| Use when | Production, customer programs, qualification, QNX, a specific older release | Latest features and fixes, early access, CI | Working in an existing multi-repository workarea |

The version series does not say which flow a tree is in. 11.x is a release today, 12.x is CICD
today, and a later 12.x may also be released on ti.com. Decide by the source: ti.com is a release,
GitHub is CICD, a `.repo/` folder is a dev workarea.

## Rules

1. Ask which flow the user is on, or infer it from the workspace: a `.repo/` folder means dev; a
   `Processor-SDK-TDA` git checkout (its `setup.sh` has `CICD_TAG=`) means CICD;
   `ti-processor-sdk-rtos-<soc>-evm-<ver>` means release. `.repo/` wins when several match.
2. Release: the RTOS, Linux and QNX packages of one release share the first three fields
   (`MM_mm_pp`, the series). The last field is per package and differs. Example for j784s4 at
   11.02.02: RTOS `11_02_02_04`, Linux `11_02_02_05`, QNX `11_02_02_03`; at 10.01.00: RTOS
   `10_01_00_04`, Linux `10_01_00_05`, QNX `10_01_00_04`. Resolve each package separately
   (`resolve-versions.py releases --soc <soc> --all`; see "Older releases" below); never assume they match.
3. Release: ask which series the user needs. An older series is a normal choice (a product
   already shipped on 9.x or 10.x). Do not move a user to a newer series on your own, because
   packages of different series do not mix. A QNX build needs the RTOS package of the same series
   and a user-installed QNX SDP; the Linux package supplies the rootfs and bootfs.
4. Release: a series can be missing a package (some patch series carry only the RTOS package) and a
   SoC can be missing a series (j742s2 starts at 10.01.00; j722s starts at 9.02.00). Say so; do not
   substitute a neighbouring series.
5. CICD: check out the tag first, then run `setup.sh`. The script has its tag written into it, so
   running the script from `main` on an older checkout downloads the wrong files.
6. Dev workarea: the manifest defines the tree, and each component is its own git repository. Do not
   run `setup.sh`, `setup_psdk_rtos.sh` or the setup verification as if it were a release or CICD
   tree; read the state with `ti-jacinto-sdk-setup-dev`. Running `repo sync` changes many repositories
   and needs the user's go-ahead.
7. There is no 1:1 mapping between a CICD tag and a release, even when the numbers look alike, so do
   not claim one "equals" the other, and do not combine packages across flows.
8. Docs for a CICD or dev tree: use the docs-only tarballs attached to the same release (their
   contents have not been inspected), or build locally with `make sdk_docs`. Hosted docs exist only
   for releases; if you fall back to the nearest release docs, say so.
9. Do not copy dataset or model names from the CICD README: they do not match the release.
   The README names `psdk_rtos_ti_data_set_12_00_00_00.tar.gz` and
   `psdk_rtos_ti_tidl_models_12_00_00_00_<soc>.tar.gz`; the 12.01.00.01 release has
   `psdk_rtos_ti_data_set.tar.gz_part_00` to `_part_02` (join with `cat`) and
   `psdk_rtos_tidl_models_data_set_<soc>.tar.gz`. List the tag's real assets instead of
   building names: `https://api.github.com/repos/TexasInstruments/Processor-SDK-TDA/releases/tags/<TAG>`.
   Download URLs have the form
   `https://github.com/TexasInstruments/Processor-SDK-TDA/releases/download/<TAG>/<asset>`.
10. Older releases behave like newer ones for the steps the skills cover, but defaults can differ. Read
    the release's own docs (see below) when a step in a skill does not match the tree, and say which release
    you checked. Host OS for the SDK build is Ubuntu 22.04 in the 9.0 to 11.2 release notes. QNX SDP:
    7.1 for 9.0.0 and 9.1.0; at 9.2.0, 7.1 for j721e, j721s2 and j784s4 and 8.0 for j722s; 8.0 from
    10.0.0 on. A 7.1 release needs `QNX_SDP_VERSION=710`.

## Releases found on ti.com (9.x to 11.x)

`resolve-versions.py releases --all` (in the `scripts/` folder of the select and setup skills; use the docs
MCP or the download page if this skill does not have it) prints every series with hosted docs, per SoC and
package. Series seen across the five SoCs: 9.0.0, 9.0.1, 9.1.0, 9.2.0, 10.0.0, 10.1.0, 11.0.0,
11.1.0, 11.1.1, 11.2.0, 11.2.1 and 11.2.2. Not every SoC has every series:

- `j722s` starts at 9.2.0 and `j742s2` starts at 10.1.0.
- 9.0.1 and 11.1.1 are patch series; only some packages of them have hosted docs (RTOS for most
  SoCs), and not every SoC has them.
- `j721s2` has no hosted RTOS docs for 11.2.1.

The list was built from hosted docs and each release was confirmed on its ti.com download page
(`https://www.ti.com/tool/download/PROCESSOR-SDK-<RTOS|LINUX|QNX>-<SOC>/<MM.mm.pp.bb>`; j742s2 uses
`J742S2-PROCESSOR-<RTOS|LINUX|QNX>-SDK`). The tool pages load their version list with JavaScript, so a
release missing here was not found, not proven absent: confirm on the tool page before telling a user it
does not exist. Releases before 9.x (8.x and earlier) are not pinned.

## Documentation URLs (releases)

```
RTOS : https://software-dl.ti.com/jacinto7/esd/processor-sdk-rtos-<soc>/<ver>/exports/docs/psdk_rtos/docs/user_guide/index.html
Linux: https://software-dl.ti.com/jacinto7/esd/processor-sdk-linux-<soc>/<ver>/exports/docs/index.html
QNX  : https://software-dl.ti.com/jacinto7/esd/processor-sdk-qnx-<soc>/<ver>/exports/docs/index.html
```

`<soc>` is lowercase. `<ver>` is the full four-field package version, for example
`11_02_02_04` or `09_02_00_05`. J721E uses the shared folders `processor-sdk-<os>-jacinto7`, and
j742s2 uses `j742s2-processor-<os>-sdk`; `resolve-versions.py docs-url` handles both. Linux docs
for the latest source also exist in `TexasInstruments/processor-sdk-doc`; RTOS and QNX docs do not.

## Version selection checklist

1. SoC (`j721e`, `j721s2`, `j722s`, `j742s2`, `j784s4`).
2. Flow (release, CICD or dev) and why.
3. HLOS (Linux or QNX). The RTOS package is always needed.
4. Release: the series, then three package versions with a common `MM_mm_pp`. CICD: one tag.
   Dev: the workarea path and its manifest.
5. Write the result to `target-profile.yaml`.
