# Where things are in a Jacinto PSDK tree

Top-level folders seen in the j784s4 RTOS 11.02.02 package docs and in the Processor-SDK-TDA
checkout. Folder names differ a little between releases, the CICD checkout and a dev workarea; check with `ls`.

| Folder | What it is | Typical use |
|---|---|---|
| `sdk_builder/` | Top-level build: `Makefile`, `build_flags.mak`, `platform_build_flags.mak`, `tools_path.mak`, `make_sdk.sh`, `make_firmware.sh`, `makerules/`, `scripts/` | Every build; SD card and setup scripts live in `scripts/` |
| `vision_apps/` | Camera, ADAS, vision, perception and OpenVX demos. Release docs list `platform/<soc>/{rtos,linux,qnx}`, `apps/`, `kernels/`; the CICD checkout has `apps/` (`basic_demos`, `cv_demos`, `dl_demos`, `srv_demos`, `tests`, `utilities`), `applibs/`, `core/`, `modules/`, `utils/`, `tools/` | Running and changing demos; build output goes to `out/` |
| `tiovx/` | TI's OpenVX implementation | OpenVX framework and kernels |
| `app_utils/` | Common layers for IPC, shared memory, logging, perf stats between RTOS and Linux/QNX | Memory map and IPC work |
| `app_kernels/` | OpenVX kernels for algorithms (CICD) | Adding or changing a kernel |
| `video_io/` | OpenVX kernels for CSI2RX, CSITX and display | Camera and display |
| `imaging/` | Auto exposure, white balance, sensor drivers and tuning, VISS/LDC kernels | New sensor, ISP tuning |
| `c7x-mma-tidl/` | TIDL deep learning inference and `mmalib-kernels/` | Running and importing models |
| `pdk` or `pdk_<soc>_*` | Drivers, bootloaders (SBL) and CSL for bare metal and RTOS | Boards on PDK-based SoCs |
| `mcu_plus_sdk/` | RTOS SDK for j722s (replaces PDK there) | j722s firmware |
| `mcusw/` | MCU software demos and AUTOSAR MCAL (release package) | Integrated MCU work |
| `ethfw/` | Ethernet switch firmware for R5F (j721e, j784s4 by default) | Gateway and Ethernet |
| `sdl/` | Software Diagnostics Library, safety mechanisms | Functional safety |
| `ti-perception-toolkit/` | Perception and fusion utilities | Perception demos |
| `tiadalg/` | Sample pre- and post-processing algorithms for driving | ADAS demos |
| `vxlib/` | OpenVX low-level kernels, also built for C7x | Vision kernels |
| `ivision/` | XDAIS-style algorithm interface used by TIDL and TIADALG | Algorithm interfaces |
| `psdk_rtos/` | SDK scripts and the documentation sources (release package) | Docs |
| `platform/` | CICD only: platform init layer split out of `vision_apps`. `rtos/<soc>` for every SoC, `hlos/`, `memory_map/` (present for j721s2 and j722s only), `pc/` | Board and memory configuration |

Created by setup, not shipped in the package: `targetfs/`, `bootfs/`, `toolchain/`,
`core-secdev-k3/`, `trusted-firmware-a/`, `optee_os/`, `opkg-utils-*`, `protobuf-3.21.12/`,
`SRVDEPS/`, `.component_versions_<soc>_env`. Compilers live outside the tree in `~/ti`
(`PSDK_TOOLS_PATH`).

Build output: `vision_apps/out/<soc>/<cpu>/<os>/<profile>` (for example the A72 Linux
executables, R5F and C7x firmware).

## Cores and names

The firmware and build flags use `MCU2_0`, `MCU3_0`, `C7x_1` and similar names; CCS uses
different names. The core list per SoC is in `references/soc-matrix.md`. The CICD
`platform/README.md` lists the RTOS cores per SoC (it includes `mcu1_0` everywhere, but
`BUILD_CPU_MCU1_0` defaults to `no`, so the default build does not produce it).

## Where a layout differs by track

| Item | Release package | CICD checkout |
|---|---|---|
| Platform code | under `vision_apps/platform/<soc>/` | top-level `platform/rtos/<soc>/` |
| RTOS base on j722s | `mcu_plus_sdk` | `mcu_plus_sdk/` |
| Docs sources | `psdk_rtos/` | not present |

The release column for `vision_apps/platform` comes from the 11.02.02 docs; no release
package was unpacked while writing this, so check it with `ls` before relying on it.

## Where the docs live

- RTOS user guide: `<rtos-docs>/psdk_rtos/docs/user_guide/index.html`.
- Component guides, for example Vision Apps: `<rtos-docs>/vision_apps/docs/user_guide/index.html`
  with `ENVIRONMENT_SETUP.html`, `BUILD_INSTRUCTIONS.html` and `RUN_INSTRUCTIONS.html`.
- Linux and QNX have their own hosted docs per package version.
