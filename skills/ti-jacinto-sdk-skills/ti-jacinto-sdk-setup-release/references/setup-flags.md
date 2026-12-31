# setup_psdk_rtos.sh flags

From the script in `sdk_builder/scripts/` and the vision apps "Build Environment Setup"
page. Run `SOC=<soc> TISDK_IMAGE=adas ./sdk_builder/scripts/setup_psdk_rtos.sh --help` in the installed SDK to
confirm the flags for that version (it only prints the usage).

| Flag | Effect | Use when |
|---|---|---|
| `--skip_sudo` | Skip `apt-get` and other sudo steps | No sudo. Install the packages listed in the script yourself first |
| `--skip_linux` | Do not extract targetfs, bootfs or install the toolchain | No Linux+RTOS build in this tree |
| `--firmware_only` | Implies `--skip_linux`; skips Linux build packages and the GCC install | Building only remote-core firmware (for example for Yocto) |
| `--qnx_sbl` | Implies `--skip_linux` | QNX with SBL boot only |
| `--skip_pc_emulation` | Skip PC emulation packages and the system `sudo ln -sf` links | No PC emulation (the safe choice) |
| `--skip_tools` | Skip compiler downloads and the component versions file | Compilers are already installed |
| `--skip_atf_optee` | Skip cloning ATF and OP-TEE | Not building the SBL ATF/OP-TEE image |
| `--skip_qnx_build` | Skip QNX dependencies (nlohmann/json, stb) when PC emulation is also off | Not building for QNX |
| `--install_tidl_deps` | Build protobuf, OpenCV, flatbuffers and clone TVM | TIDL work in PC emulation mode |
| `--install_toolchain` | Compilers only; implies skip of Linux, ATF/OP-TEE, QNX and PC emulation | Updating compilers |

Flags combine. Common sets:

| Goal | Flags |
|---|---|
| Linux+RTOS build on a target (default for most users) | `--skip_pc_emulation --skip_qnx_build` |
| Linux+RTOS plus PC emulation | none |
| Firmware only | `--firmware_only --skip_pc_emulation --skip_qnx_build` |
| QNX+RTOS | `--skip_pc_emulation` (keep QNX dependencies) |

## What a run creates

- `~/ti/` (override with `PSDK_TOOLS_PATH`): `ti-cgt-armllvm_*`, `ti-cgt-c7000_*`,
  `gcc-arm-*-aarch64-none-elf`, `gcc-arm-*-arm-none-linux-gnueabihf`, plus `ti-cgt-c6000_*`
  on j721e and `sysconfig_*` when the SDK specifies a version.
- In the RTOS root: `targetfs/`, `bootfs/`, `toolchain/sysroots/`, `core-secdev-k3/`,
  `trusted-firmware-a/`, `optee_os/`, `opkg-utils-*/`, `protobuf-3.21.12/`, `SRVDEPS/`,
  `glm/` (PC emulation) and `.component_versions_<soc>_env`.
- `~/.local`: pip packages `pycryptodomex`, `meson`, `jsonschema`, `yamllint`.
- With PC emulation: root-owned symlinks in `/usr/lib/x86_64-linux-gnu`.

Versions of the compilers come from the SDK (`get_component_versions`), so they change with
the release; never hardcode them.
