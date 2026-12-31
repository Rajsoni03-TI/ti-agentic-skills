---
name: ti-jacinto-memory-map
description: >
  Read and check the Jacinto RTOS memory map: the generated app_mem_map.h, the matching Linux
  reserved-memory device-tree fragment (k3-<soc>-rtos-memory-map.dtsi and the compiled
  k3-<soc>-vision-apps.dtbo), overlaps between regions, and whether each core's region in the header and
  in the installed overlay agree. Explains how SysConfig generates the map and how a change reaches
  Linux. Use when IPC or a remote core fails with memory errors, a region must be resized, or the
  header and the overlay on a card may disagree. Covers j721e, j721s2, j722s, j742s2, j784s4.
license: BSD-3-Clause
metadata:
  socs: "j721e,j721s2,j722s,j742s2,j784s4"
  tracks: "release,cicd,dev"
  hlos: "linux,qnx"
---

# Memory map

In a CICD checkout or a dev workarea the RTOS memory map is **generated**: SysConfig (the VISION_APPS product) reads each core's
`.syscfg` and writes `app_mem_map.h` and `k3-<soc>-rtos-memory-map.dtsi` into
`platform/rtos/<soc>/cores/mcu2_0/src/generated/`, then `platform/memory_map/<soc>/` links to them. Firmware is
built from the header; Linux learns the same regions from a reserved-memory device-tree overlay. If the two
disagree, a core can use memory Linux has not reserved. Verified here: the generation rules in
`makefile_platform.mak`, `scripts/memmap-check.py` on a real header and overlay from the j784s4 `targetfs`, on
the installer's own header and dtsi, and on fake inputs where the right answer is known. Nothing was edited, built
or booted.

## When to use

- IPC, remoteproc or a C7x/R5F fails with memory, MPU or address errors, or a demo reports a bad physical address.
- A region has to be resized or moved, and the user asks how that reaches firmware and Linux.
- A card's overlay and the SDK's header may come from different builds.

Not for choosing build flags (`ti-jacinto-sdk-build`) or for the firmware links (`ti-jacinto-firmware-build`).

## Inputs

SoC, the SDK path, and where the Linux side is: the SDK's `targetfs/` or a mounted card root. Ask which
overlay the board boots; `uEnv.txt` names it (`ti-jacinto-boot-flow`).

## Steps

1. **Get the numbers** (read-only): `python3 scripts/gen-sdk-facts.py --psdk-path <sdk> --soc <soc>` prints the
   region table from the header it finds, or says the header does not exist yet (the build generates it).
2. **Check consistency:**
   `python3 scripts/memmap-check.py --psdk-path <sdk> --soc <soc> [--root-dir <targetfs-or-card-root>]`
   It checks that every region has an address and a size, that regions do not overlap (the C7x heap and scratch
   windows are listed, not failed, because the header gives several cores the same virtual window and maps each to
   its own `*_PHYS` region), and, with `--root-dir`, reads the overlay with `dtc` and checks (a) every header IPC and
   DTS region lies inside overlay nodes and every overlay node lies inside header regions, and (b) each per-core
   label (`vision_apps_<mcu|main>_r5fssN_coreM[_dma]_memory_region`, `vision_apps_c71_N_...`) points at exactly the
   header's address and size for that core. Needs `dtc` (`device-tree-compiler`).
3. **Read a PROBLEM line as a finding to verify.** Which side the running system uses is not in the files. Ask the
   user to compare `cat /proc/iomem` or the reserved-memory nodes on the board with the numbers you quote
   (`ti-jacinto-diagnostic`).
4. **To change a region,** do not edit the generated header or dtsi: they are overwritten. The source is each core's
   `.syscfg` (SysConfig), opened in the SysConfig GUI (`make platform_syscfg_gui` from `sdk_builder/`, which needs the SysConfig tools
   from setup) or edited by hand and regenerated with `make platform_syscfg`. The generated dtsi says what to do next: copy it over the matching
   reserved-memory section of the Linux kernel's `k3-<soc>-rtos-memory-map.dtsi`, rebuild the DTBs
   (`make linux-dtbs`) and install them to the card's `boot` folder (`make linux-dtbs_install`). Rebuild all cores'
   firmware afterwards. Every one of these changes files or the card: show the plan and ask first.
5. **Report** the checker lines you relied on, what you did not check (which side the board uses, the C7x views),
   and what the user must do next.

## What the checker found on a real tree

On the j784s4 `targetfs` of the CICD checkout, the installed `k3-j784s4-vision-apps.dtbo` and the `app_mem_map.h`
next to it disagree for the MCU2_1 to MCU4_1 regions. For example the overlay's MCU2_1 IPC node is at `0xA5000000`
and the header's `DDR_MCU2_1_IPC` is `0xA4000000`. The installer's own header and dtsi agree with each other, and
the checker reports no problems for that pair. This suggests the overlay in that Linux image was produced from a
different memory map than the header; it was not confirmed on a board and may be an artefact of how that
`targetfs` was assembled. Treat it as the kind of mismatch to look for, not as a verdict on a release.

## SoC differences

| | j721e | j721s2 | j722s | j742s2 | j784s4 |
|---|---|---|---|---|---|
| Cores in the generated map | MCU2-3, C66x, C7x_1 | MCU2-3, C7x_1-2 | MCU2_0, C7x_1-2 | MCU2-4, C7x_1-3 | MCU2-4, C7x_1-4 |
| SysConfig device (from `makefile_platform.mak`) | `J721E_DRA829_TDA4VM_AM752x` | `J721S2_TDA4VE_TDA4AL_TDA4VL_AM68x` | `J722S_TDA4VEN_TDA4AEN_AM67` | `J742S2` | `J784S4_TDA4AP_TDA4VP_TDA4AH_TDA4VH_AM69x` |

Label-to-header mapping in the checker follows the j784s4 naming (MCU2_0 is `r5fss0_core0`, MCU2_1 `r5fss0_core1`,
MCU3 `r5fss1`, MCU4 `r5fss2`). It was only exercised against j784s4; run it on other SoCs and read the result, not
assume it.

## Verify

- `memmap-check.py` ends with `no problems found`, or you can explain each PROBLEM line.
- After a change, regenerate, rebuild the firmware, reinstall the overlay and re-run the check with `--root-dir` on the card.
- On the board, the reserved regions match the header (user runs it).

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `link to a file that does not exist yet` | Header not generated | Build the SDK once, or run `platform_syscfg` (needs SysConfig) |
| `dtc is not installed` | Package missing | `sudo apt install device-tree-compiler` (ask first) |
| PROBLEM: core region label does not match | Overlay and header from different builds | Rebuild and reinstall the overlay from the same SDK; check on the board |
| PROBLEM: overlay not covered by header | Overlay is older or newer than the header | Same |
| Overlap reported | Hand edit or bad `.syscfg` | Fix in SysConfig, regenerate |
| Header changes disappear | Generated file overwritten | Edit the `.syscfg`, not the header |

## Docs

Use the docs MCP (`jacinto_docs_search`, then `jacinto_docs_read`) as set out in `references/mcp-usage.md` for the
memory map and SysConfig pages of your release; that file also gives the hosted URL patterns for when the MCP is not
installed.
