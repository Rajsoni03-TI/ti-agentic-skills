# sdk_builder flags and targets

Read from the CICD 12.01.00.00 checkout (`sdk_builder/build_flags.mak`,
`platform_build_flags.mak`, `Makefile`, `makerules/makefile_help.mak`) and confirmed with
`make sdk_show_config`. Release packages use the same layout, but check with
`bash scripts/show-config.sh` on the installed tree.

## How a flag gets its value

Most flags use `?=`, so the first of these that sets it wins:

1. the make command line: `make sdk PROFILE=debug`
2. the environment: `PROFILE=debug make sdk`
3. the default in the `.mak` file.

Both 1 and 2 were checked. A few flags are set with plain `=` after a conditional (for
example `HS_SR` on some SoCs) and cannot be changed that way; `sdk_show_config` shows the
value that stuck. A flag passed on the command line for one `make` call is not remembered,
so repeat it on every call, including `sdk_clean` and the install targets.

## Core flags (`build_flags.mak`)

| Flag | Values | Default | Meaning |
|---|---|---|---|
| `BUILD_TARGET_MODE` | yes, no | yes | Build for the SoC |
| `BUILD_EMULATION_MODE` | yes, no | no | Build for the x86 PC |
| `BUILD_EMULATION_ARCH` | X86, x86_64, all | x86_64 | PC architecture |
| `PROFILE` | release, debug, all | release | Build profile |
| `BUILD_LINUX_MPU` | yes, no | yes | Linux on the A cores |
| `BUILD_QNX_MPU` | yes, no | no | QNX on the A cores |
| `RTOS` | FREERTOS, SAFERTOS, THREADX | FREERTOS | R5F RTOS. SAFERTOS needs an add-on package from the vendor; ETHFW is set off for it on some SoCs |
| `SOC` | lowercase soc | none | Required |
| `TISDK_IMAGE` | adas (in scope) | none | Required. `edgeai` is out of scope here |
| `RTOS_SDK` | pdk, mcu_plus_sdk | by SoC | `mcu_plus_sdk` on j722s |
| `ENABLE_NEW_TIDL_STRUCTURE` | yes, no | yes | CICD layout of TIDL under `c7x-mma-tidl/` |

## Core selection (`platform_build_flags.mak`)

`BUILD_CPU_<core>` with cores `MPU1 MCU1_0 MCU2_0 MCU2_1 MCU3_0 MCU3_1 MCU4_0 MCU4_1 C6x_1
C6x_2 C7x_1 C7x_2 C7x_3 C7x_4` (the exact set per SoC is what `sdk_show_config` prints as
non-empty). Rules from the file:

- `BUILD_CPU_MCU1_0` defaults to no on every SoC; `BUILD_CPU_MCU1_1` is always no.
- MCU2_1 on forces MCU2_0 on. Vision apps need MCU2_0.
- An `ECU_BUILD` value can turn C7x cores off (`fc` disables C7x_2; `srv`, `fc` and
  `avp4` disable C7x_3 and C7x_4 on j784s4; the same three disable C7x_3 on j742s2; `fc`
  also disables C7x_2 on j721s2 and j722s).
- Each enabled core also needs its `ENABLE_IPC_<core>` define to match; the file derives
  `ENABLED_IPC_CORES` from the same flags.

Other flags: `BUILD_PTK` (default yes except TDA5), `BUILD_ENABLE_ETHFW`,
`BUILD_ENABLE_TIDL_RT` (default yes), `BUILD_MCU_BOARD_DEPENDENCIES` (default yes; no is for
non-EVM boards), `BUILD_APP_RTOS_LINUX` and `BUILD_APP_RTOS_QNX` (follow the MPU flags),
`HS`, `HS_SR`, `BUILD_PDK_BOARD` (`<soc>_evm`). `HS` and `BUILD_EDGEAI` are derived from
`SOC` and `TISDK_IMAGE`; do not set them by hand.

## Make targets

| Target | Does |
|---|---|
| `make sdk` | Build everything for the chosen mode (runs `sdk_check_paths` first) |
| `make sdk_clean` | Clean objects |
| `make sdk_scrub` | Delete all generated files (ask first) |
| `make sdk_docs` | Build the documentation locally |
| `make sdk_show_config` | Print resolved variables, builds nothing |
| `make sdk_check_paths` | Check that required directories exist, builds nothing |
| `make sdk_help` | List the targets |
| `make pdk`, `tiovx`, `imaging`, `vision_apps` | One component; each has `_clean` and `_scrub` |
| `make ptk` | Perception toolkit |
| `make uboot` | U-Boot, when `BUILD_CPU_MCU1_0=yes` |
| `make sbl` and `sbl_*` | Secondary bootloader images (SBL boot); output in `vision_apps/out/sbl_combined_bootfiles/` per the docs |
| `make linux_fs_install`, `linux_fs_install_sd`, `linux_fs_install_nfs` | Install to a local tree, an SD card or NFS (see `ti-jacinto-deploy-sd`) |
| `make qnx`, `qnx_fs_install`, `qnx_fs_install_sd` | QNX equivalents |

Only `make sdk`, `sdk_clean`, `sdk_scrub`, `sdk_show_config` and `sdk_check_paths` were
exercised (the last two actually run). The component targets come from the Makefile and
`makefile_help.mak`.

## HS devices

`HS` is derived (see `references/soc-matrix.md`). For SBL boot images the docs say to set
`SOC_TYPE` in `sdk_builder/makerules/makefile_sbl_combined_appimage.mak` to `gp`, `hs_fs`
or `hs`. SD install for HS uses `make linux_fs_install_sd HS=1` per the docs. Key
handling is out of scope: never read or print signing keys.
