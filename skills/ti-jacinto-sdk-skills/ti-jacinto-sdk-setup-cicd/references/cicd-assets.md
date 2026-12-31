# CICD release assets and setup.sh behavior

Observed in release `CICD.PSDK.ANALYTICS.12.01.00.01` and in `setup.sh` / `setup_psdk_rtos.sh`
from the Processor-SDK-TDA repository. Older tags may differ; list a tag's assets with
`resolve-versions.py cicd-assets --tag <TAG>`.

## What setup.sh downloads (into the checkout root)

| Asset | Where it ends up | Checked by setup.sh |
|---|---|---|
| `tisdk-adas-image-<soc>-evm.tar.xz` | root, later extracted to `targetfs/` | skipped if present, no checksum |
| `boot-adas-<soc>-evm.tar.gz` | root, later extracted to `bootfs/` | skipped if present, no checksum |
| `linux-devkit-<soc>.sh` | `toolchain/`, renamed `linux-devkit.sh`, then executed | skipped if present, no checksum |
| `mmalib_obj_<C7x>_<ver>.tar.gz` | `c7x-mma-tidl/mmalib-kernels/mmalib_<ver>_<soc>`, linked as `mmalib` | skipped if the directory exists |
| `dsplib_c66x_*_Linux.bin`, `mathlib_c66x_*_Linux.bin` (j721e only) | installed silently into `dsplib_c66x_*`, `mathlib_c66x_*` | skipped if the directory exists |
| `tidl_libs.tar.gz` | root, extracted every run | skipped if present, always re-extracted |

`setup.sh` uses `wget` without `-c`, so a partial file left by a failed run is not resumed
and, because the file now exists, is skipped on the next run. Stage with `--plan` (which
uses `wget -c` and checks SHA-256), or delete a partial file before re-running.

## Not downloaded by setup.sh

- `vhwa_c_models.tar.gz`: needed only for PC emulation. `setup_psdk_rtos.sh` links
  `libDOF.so` and `libApicalSIM.so.1` into `/usr/lib/x86_64-linux-gnu` from
  `vhwa_c_models/`. The layout inside the tarball was not inspected, so confirm it
  extracts to `<root>/vhwa_c_models/` before relying on it.
- Test data sets and TIDL models (below).
- `docs_only` tarballs and the Linux installer `.bin` parts. The Linux installer is only
  needed to customize Linux.

## Data sets and models

The CICD README names `psdk_rtos_ti_data_set_12_00_00_00.tar.gz` and
`psdk_rtos_ti_tidl_models_12_00_00_00_<soc>.tar.gz`. The 12.01.00.01 release carries:

- `psdk_rtos_ti_data_set.tar.gz_part_00` ... `_part_02` (two of 1.9 GiB, one of 43 MiB).
  Download all parts, verify each, then join in order:
  `cat psdk_rtos_ti_data_set.tar.gz_part_* > <joined>`.
- `psdk_rtos_tidl_models_data_set_<soc>.tar.gz` (22 to 40 MiB).

`sdk_builder/scripts/install_data_set_to_sd_card.sh` only accepts file names that match
`*_data_set_*.tar.gz`, so `psdk_rtos_ti_data_set.tar.gz` is rejected as it stands. Name the
joined file so it matches, for example `psdk_rtos_ti_data_set_12_01_00_01.tar.gz`. The
script also runs the SRV car-model download only for names ending `_<n>_<n>_<n>.tar.gz`
(three numbers), which matters only for the SRV demo. Installing to the SD card belongs to
`ti-jacinto-deploy-sd`.

## Running with flags

`setup.sh` ends with a bare `./sdk_builder/scripts/setup_psdk_rtos.sh`. Choose one:

1. **Run it as is.** PC emulation, QNX dependencies and sudo steps all run.
2. **Run a modified copy** so the tracked `setup.sh` stays clean. From the checkout root:
   `sed 's|^\./sdk_builder/scripts/setup_psdk_rtos\.sh$|& --skip_pc_emulation|' setup.sh > /tmp/setup-flags.sh`
   then `bash /tmp/setup-flags.sh`. The `sed` edit was checked to change only the last
   line; the copy was not run end to end, and it works only because `setup.sh` uses paths
   relative to the current directory. Show the user the diff first.
3. **Stage the downloads, then call `setup_psdk_rtos.sh` directly** with flags. Use this
   only after step 4 of the skill has placed every asset `setup.sh` would fetch, plus the
   `mmalib` extraction and `linux-devkit.sh` rename, which `setup.sh` otherwise performs.
   This repeats logic from `setup.sh` and is easy to get wrong; prefer option 2.

`SOC=<soc> TISDK_IMAGE=adas ./sdk_builder/scripts/setup_psdk_rtos.sh --help` lists what each flag means (the script is the same
in both flows; `ti-jacinto-sdk-setup-release`, if installed, explains them in more detail).

## Size reference (12.01.00.01, j784s4)

rootfs 861 MiB, bootfs 20 MiB, devkit 523 MiB, mmalib C7120 75 MiB, tidl_libs 356 MiB.
The local checkout measured 1.5 GiB of git data and 3.4 GiB in total before setup.
