---
name: ti-jacinto-boot-flow
description: >
  Explain and check how a Jacinto EVM boots from the SDK's boot files: the SPL and U-Boot flow
  (tiboot3.bin, tispl.bin, u-boot.img, uEnv.txt) versus the SBL flow (tiboot3.bin, tifs.bin, app,
  lateapp files), GP versus HS images, and where each remote core's firmware is loaded from. Use when
  a board does not boot, boot files look wrong or mixed, uEnv.txt or overlays need checking, or the
  user asks what is on the boot partition, what a boot file is for, or which make target writes boot files. 
  Covers j721e, j721s2, j722s, j742s2 and j784s4.
license: BSD-3-Clause
metadata:
  socs: "j721e,j721s2,j722s,j742s2,j784s4"
  tracks: "release,cicd,dev"
  hlos: "linux,qnx"
---

# Jacinto boot flow

The agent reads files and explains. It never writes a card, flips switches or changes boot mode;
describe the setting and let the user do it. Verified here: the SDK's U-Boot and SBL makefiles
(CICD 12.01.00.00), the real `bootfs/` of a j784s4 CICD workarea including its `u-boot.img`
environment strings, and `scripts/boot-files.py` on that directory and on fake ones. No board was
booted, so what a given file combination does on hardware is from the makefiles and the U-Boot
environment, not observed.

## When to use

- The board does not boot, stops early, or loads no remote cores.
- The user asks which boot files belong on the boot partition, or what `uEnv.txt` does.
- A card was made by hand or by another flow and its files may not agree.
- The user asks whether to use U-Boot or SBL boot, or GP or HS images.

Not for erasing or writing the card (`ti-jacinto-deploy-sd`, `ti-jacinto-qnx-build`) or for a board that is
already running (`ti-jacinto-diagnostic`).

## Inputs

The boot partition (a mounted card, or `<sdk>/bootfs/`), the matching root partition or `<sdk>/targetfs/`,
the SoC, and the device type if it is known (GP, HS or HS-FS). Do not guess the device type, and do not
read or touch signing keys.

## Steps

1. **Classify the files** (read-only):
   `python3 scripts/boot-files.py <boot-dir> --soc <soc> --root-dir <root-dir>`
   It names the flow the files fit (U-Boot, SBL, mixed, unknown), checks `uEnv.txt` against it, compares
   `tiboot3.bin` by SHA-256 with the `tiboot3-<soc>-{gp,hs,hs-fs}-evm.bin` variants shipped next to it, and
   confirms that every overlay in `name_overlays` exists under `<root>/boot/dtb/`. A `PROBLEM` line is a
   finding; a `warn` is context. Quote the lines in your report.
2. **Explain the flow** from the section below, using only what the files showed.
3. **Match the device type.** A card with the GP `tiboot3.bin` is wrong for an HS part, and the reverse.
   Ask the user which device they have; the SDK ships the variants but cannot tell you which one is on the
   board. If `boot-files.py` says the file matches none of the variants, say it may be a custom build.
4. **Match the switches** to the boot mode using `references/evm-boot.md` (SD boot, no boot, and the other
   modes per SoC). The user sets them.
5. **Report** what is wrong, the evidence, and the make target that would put the right files in place
   (see "Which target writes what"). Do not run an install target without the user's confirmation; they
   write to the card.

## Two flows

**U-Boot flow (the default SD flow).** The card's boot partition holds `tiboot3.bin`, `tispl.bin`,
`u-boot.img` and `uEnv.txt`. `make linux_fs_install_sd` and `make qnx_fs_install_sd` copy
`tispl.bin` and `u-boot.img` from the Linux SDK's U-Boot build (`UBOOT_INSTALL` in `makefile_uboot.mak`,
only when `BUILD_CPU_MCU1_0=yes`). The base boot files come from `boot-adas-<board>.tar.gz`, which
`install_to_sd_card.sh` unpacks into `/media/$USER/boot`; `setup.sh` downloads it and
`setup_psdk_rtos.sh` unpacks it into the SDK's `bootfs/`. U-Boot reads
`uEnv.txt`, applies the overlays in `name_overlays` from `/boot/dtb/` on the root partition, and, when
`dorprocboot=1` and the boot device is MMC, loads each remote core's firmware from `/lib/firmware`
and starts it (the `boot_rprocs` and `rproc_load_and_boot_one` variables in the shipped `u-boot.img`).

**SBL flow.** `sbl_bootimage_install_sd` (and `_hs`) copy `tiboot3.bin`, `tifs.bin`, `app`, `lateapp1`,
`lateapp2` and, for QNX, `atf_optee.appimage` and `ifs_qnx.appimage` to the boot partition. The SBL starts
the remote cores itself, so `dorprocboot` must be 0: the SDK's own j722s Linux SBL install rule rewrites
`dorprocboot=1` to `0` in `uEnv.txt` for this reason. A combined-appimage variant exists
(`sbl_combined_bootimage`, `sbl_combined_bootimage_install_sd`), where `SOC_TYPE` defaults to `hs_fs` for j722s
and j742s2 and to `gp` for the others in that makefile. For OSPI there are `sbl_bootimage_install_ospi` and
`qnx_fs_install_ospi`, which flash through Uniflash; do not run them unless the user asks.

## Remote core firmware under U-Boot

In the j784s4 `u-boot.img` shipped in the workarea, `rproc_fw_binaries` lists these as
`<id> /lib/firmware/<prefix>-<name>-fw` pairs: `mcu-r5f0_1`, `main-r5f0_0`, `main-r5f0_1`, `main-r5f1_0`,
`main-r5f1_1`, `main-r5f2_0`, `main-r5f2_1` and `c71_0` to `c71_3`; `secure_rprocs=0`, and with
`secure_rprocs=1` it loads the `-sec` link instead. `mcu-r5f0_0` is not in the list, because the device
manager firmware runs from the boot flow. It loads from the root partition (`bootpart=1:2`), so a missing or
broken link under `/lib/firmware` means that core does not start. `fw-plan.py` in `ti-jacinto-firmware-build`
checks those links on a mounted card.

## Which target writes what

| Target (from `sdk_builder/`) | Boot partition gets | Notes |
|---|---|---|
| `linux_fs_install_sd` | `bootfs/` files, then `tispl.bin` and `u-boot.img` when `BUILD_CPU_MCU1_0=yes` | Skips the boot copy when `HS=1`; see `ti-jacinto-deploy-sd` |
| `qnx_fs_install_sd` | Same idea for the QNX card | `ti-jacinto-qnx-build` |
| `qnx_fs_install_sd_sbl`, `_sbl_hs`, `_sbl_combined` | SBL files | HS target uses the `.signed` files |
| `sbl_combined_bootimage_install_sd` | Combined appimage files | `SOC_TYPE` picks GP, HS or HS-FS file names |

All of them write to the mounted card. Ask first and run `sd-check.py` from `ti-jacinto-deploy-sd` before.

## SoC and track differences

| | j721e | j721s2 | j722s | j742s2 | j784s4 |
|---|---|---|---|---|---|
| SBL `K3_USART` / console | `0` | `0x8` | MCU+ SDK flow | `0x8` | `0x8` |
| `SOC_TYPE` default in the combined makefile | gp | gp | hs_fs | hs_fs | gp |
| ADAS `HS` the build derives | 0 | 0 | 1 | 1 | 0 |

j722s uses the MCU+ SDK for its RTOS base, so the PDK SBL targets above are for the other four; the j722s
combined-appimage install rule is in the same makefile. The PDK SBL values come from `makefile_sbl.mak`.

## Verify

- `boot-files.py` ends with `no problems found` and names the flow you expect.
- Every overlay named in `uEnv.txt` is reported `ok` with `--root-dir`.
- For U-Boot with remote cores: `dorprocboot=1` (or unset) and the firmware links exist on the root partition.
- For SBL: `dorprocboot=0`, and `app`, `lateapp1` and `lateapp2` are present.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Nothing on the serial console | Wrong boot-mode switches, or `tiboot3.bin` missing or for the wrong device type | `evm-boot.md`; `boot-files.py`; confirm GP or HS |
| U-Boot runs, remote cores never start | `dorprocboot=0`, or the firmware links are missing or broken | Check `uEnv.txt`; `fw-plan.py --card-root` |
| SBL boot, then the cores are loaded twice or fail | `dorprocboot=1` with the SBL flow | Set `dorprocboot=0` |
| Overlay not applied, vision apps memory not reserved | Overlay file missing under `/boot/dtb/ti/` | Reinstall the root file system from the same SDK |
| `PROBLEM tiboot3.bin is missing` | Boot partition not populated | Run the matching install target after asking |
| `tiboot3.bin matches none of the variants` | Custom or older build | Ask where it came from; do not replace it without asking |
| Boot files from two SDK versions | Mixed install | Reinstall boot and root from the same release; `ti-jacinto-deploy-sd` |

## Docs

The RTOS docs' EVM setup page lists the boot modes and the SBL and U-Boot descriptions per SoC. Use the
docs MCP (`jacinto_docs_search`, then `jacinto_docs_read`) as set out in `references/mcp-usage.md`; that file
also gives the hosted URL patterns for when the MCP is not installed.
