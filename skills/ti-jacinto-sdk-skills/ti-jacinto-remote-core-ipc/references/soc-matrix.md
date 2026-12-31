# Jacinto SoC matrix (ADAS image)

Scope: j721e, j721s2, j722s, j742s2, j784s4. The `SOC` value is lowercase and is what
`Processor-SDK-TDA/setup.sh` and `sdk_builder` read. Always confirm against the installed
SDK (`sdk_builder/platform_build_flags.mak`) before relying on a default below.

## Devices and cores

| `SOC` | Parts | HLOS cores | C7x DSP | C66x DSP | RTOS base | EVM |
|---|---|---|---|---|---|---|
| `j721e` | TDA4VM, DRA829 | 2x A72 | 1x C7100 | 2x | PDK | J721EXSOMXEVM |
| `j721s2` | TDA4VL, TDA4AL, TDA4VE | 2x A72 | 2x C7120 | none | PDK | J721S2XSOMXEVM |
| `j784s4` | TDA4VH, TDA4AH, TDA4VP, TDA4AP, AM69A | 8x A72 | 4x C7120 | none | PDK | J784S4XEVM |
| `j742s2` | TDA4VPE, TDA4APE | 4x A72 | 3x C7120 | none | PDK | not listed on the ti.com page |
| `j722s` | TDA4VEN, TDA4AEN, AM67 | 4x A53 | 2x C7524 | none | MCU+ SDK | J722SXH01EVM |

C7x counts are the maximum the build flags enable. Some ECU builds disable cores (for
example `ECU_BUILD=fc` disables C7x-2; `srv`, `fc` and `avp4` disable C7x-3 and C7x-4 on
j784s4).

## Build flags that differ per SoC

Defaults from `platform_build_flags.mak`, confirmed against `make sdk_show_config` on the
CICD 12.01.00.00 checkout for all five SoCs. A `?=` default can be overridden on the make command
line or in the environment; read the file in the installed SDK, or ask make with
`scripts/show-config.sh` where a skill ships it.

| `SOC` | R5F cores built | MCU1_0 | ETHFW default | HS (adas image) |
|---|---|---|---|---|
| `j721e` | MCU2_0, MCU2_1, MCU3_0, MCU3_1 | no | yes | 0 |
| `j721s2` | MCU2_0, MCU2_1, MCU3_0, MCU3_1 | no | no | 0 |
| `j784s4` | MCU2_x, MCU3_x, MCU4_x (0 and 1 each) | no | yes | 0 |
| `j742s2` | MCU2_x, MCU3_x, MCU4_x (0 and 1 each) | no | no | 1 |
| `j722s` | MCU2_0 | no | no | 1 |

- `BUILD_CPU_MCU1_0` defaults to `no` on every SoC.
- `BUILD_CPU_MCU1_1` is always `no`: the MCU R5F runs in lock-step in vision apps.
- Building MCU2_1 forces MCU2_0 on.
- ETHFW is set to `no` by the makefile for QNX SDP 800 builds and for SafeRTOS builds on j784s4.
  These are defaults, not locks: a command-line `BUILD_ENABLE_ETHFW=yes` overrides them (checked
  with `make sdk_show_config` on j722s). Do not enable ETHFW on an SoC that lists it as `no`.
- HS is the high-security flag. The table is the `adas` image default; do not hardcode it in
  scripts.
- Silicon revision for HS: `HS_SR` defaults to `1_1`, and is `1_0` for j721s2, j784s4 and
  j742s2.

## Per-SoC library choices (CICD `setup.sh`)

| `SOC` | C7x library variant | Extra host libraries |
|---|---|---|
| `j721e` | C7100 | `dsplib_c66x`, `mathlib_c66x` |
| `j721s2`, `j784s4`, `j742s2` | C7120 | none |
| `j722s` | C7524 | none |

MMALIB is installed for every SoC; DSPLIB and MATHLIB are needed only on j721e.

## Docs name mapping

The docs and ti.com use different names for the same SoC. Use the lowercase `SOC` value in
URLs and the uppercase value as the MCP `device` argument.

| `SOC` | MCP `device` | ti.com tool page |
|---|---|---|
| `j721e` | `J721E` | `PROCESSOR-SDK-J721E` |
| `j721s2` | `J721S2` | `PROCESSOR-SDK-J721S2` |
| `j784s4` | `J784S4` | `PROCESSOR-SDK-J784S4` |
| `j742s2` | `J742S2` | `J742S2-PROCESSOR-SDK` |
| `j722s` | `J722S` | `PROCESSOR-SDK-J722S` |
