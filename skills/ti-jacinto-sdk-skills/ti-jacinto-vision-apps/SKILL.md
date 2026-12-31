---
name: ti-jacinto-vision-apps
description: >
  Find, explain and prepare the Jacinto vision apps demos: which run scripts and binaries the SDK installs
  for a SoC, which config each reads, whether it needs a camera, a display, test data or TIDL models, and how
  to run it on the target after sourcing vision_apps_init.sh. Use when the user asks what demos exist, why a
  demo fails to start, or which demo to try first. Covers j721e, j721s2, j722s, j742s2 and j784s4
  (ADAS image), Linux on the target.
license: BSD-3-Clause
metadata:
  socs: "j721e,j721s2,j722s,j742s2,j784s4"
  tracks: "release,cicd,dev"
  hlos: "linux"
---

# Vision apps demos

The demos are binaries named `vx_app_*.out` with `run_app_*.sh` wrappers and `.cfg` files, installed under
`/opt/vision_apps` on the target. Verified here: the file layout, the install rule and `scripts/demo-inventory.py`
on the CICD 12.01.00.00 checkout for all five SoCs (read-only). No demo was run on a board and no build
output exists in that checkout, so what a demo prints or whether it runs on a given board is not verified.

## When to use

- "What demos are there?" or "which one needs a camera?"
- A demo exits at start, cannot find models or images, or shows nothing.
- The user wants to run a first demo after deploying the SD card.

Not for building (`ti-jacinto-sdk-build`), writing the card (`ti-jacinto-deploy-sd`), or a board that does not
boot (`ti-jacinto-boot-flow`, `ti-jacinto-diagnostic`).

## Inputs

SoC, the SDK path (for the inventory), and what the user has on the EVM: display, camera sensors, which data
sets were installed. Ask; do not assume a camera or display.

## Steps

1. **List the demos for this SoC:**
   `python3 scripts/demo-inventory.py --psdk-path <sdk> --soc <soc> [--demo <text>]`
   Per the install rule in `makefile_linux_arm.mak` every SoC gets the `vision_apps_all` scripts; j722s gets
   `vision_apps_lite` and the other four SoCs get `vision_apps_evm`. For each script it shows the binary, the
   config, whether the config loops until a key is pressed (`is_interactive 1`), the test-data folders and model
   folders the config names, and `display_option`.
2. **Pick a first demo with the user.** Needs nothing but the SD card data: `run_app_c7x.sh`
   (`vx_app_c7x_kernel.out`, reads `psdkra/app_c7x`). `run_app_tidl.sh` (image classification) reads image and model
   files and uses `display_option 1`, so it needs a display; this is the one the docs use as the first demo
   (`references/evm-boot.md`). Camera demos (`*_cam*`, `run_app_srv*.sh`, `run_app_multi_cam*.sh`) need sensors.
   `run_app_arm_fd_exchange.sh`, `run_app_heterogeneous.sh` and `run_app_load_test.sh` take no config here;
   read the script before describing them.
3. **Check the data is on the card.** Demo configs point into `/opt/vision_apps/test_data/<set>/<folder>`. Those
   folders come from the data-set tarballs installed by `install_data_set_to_sd_card.sh`
   (`ti-jacinto-deploy-sd`), not from the build. A "file not found" in a demo almost always means the matching data
   set was not installed. Models are in `psdkra/tidl_models` or `tivx/tidl_models`; see `ti-jacinto-tidl-deploy`.
4. **Run it on the target** (the user types this, or you advise it):
   `cd /opt/vision_apps && source ./vision_apps_init.sh && ./run_app_tidl.sh`
   `vision_apps_init.sh` exports `VX_TEST_DATA_PATH`, `APP_CONFIG_BASE_PATH` and the other paths, makes the
   `output` directory, and starts `vx_app_arm_remote_log.out` in the background so remote-core logs appear on the
   console. Demos whose config has `is_interactive 1` loop until a key is pressed; `app_single_cam.cfg` says `x`, so read the config of the demo you run.
5. **If it fails,** capture the console (`ti-jacinto-serial-console`) and use `ti-jacinto-diagnostic`: remote cores
   not running, missing firmware links and IPC errors all stop a demo before it prints anything useful.

## What to tell the user about each kind

| Kind | Examples | Needs |
|---|---|---|
| C7x kernel | `run_app_c7x.sh` | C7x firmware loaded, `psdkra/app_c7x` data |
| TIDL on files | `run_app_tidl.sh`, `_od`, `_seg`, `_bev`, `_avp*`, `_vl` | models, input images, a display (`display_option 1`) |
| TIDL on camera | `*_cam*` | the above plus a sensor |
| Camera capture | `run_app_single_cam.sh`, `run_app_multi_cam*.sh`, `run_app_srv*.sh` | sensors, usually a display |
| Vision functions | `run_app_dof.sh`, `run_app_sfm.sh`, `run_app_stereo*.sh` | test data; stereo configs do not name their data |
| PTK demos | `run_ptk_demo.sh` | PTK data (`TIAP_DATABASE_PATH`); several binaries; read the script |

The table follows the inventory output; the "needs" column is read from the configs, not from running them.

## SoC differences

| | j721e | j721s2 | j722s | j742s2 | j784s4 |
|---|---|---|---|---|---|
| Script folder besides `vision_apps_all` | `vision_apps_evm` | `vision_apps_evm` | `vision_apps_lite` | `vision_apps_evm` | `vision_apps_evm` |

On the CICD checkout `vision_apps_lite` holds 12 files that are scripts (11 `run_app_*.sh` and `autorun.sh`), so j722s lists 18 with the shared set; the EVM folder has more, including the AVP, BEV, SRV and PTK demos.

## Verify

- The inventory lists the demo you want for this SoC. If it does not, that demo is not installed for the SoC.
- On the target, `ls /opt/vision_apps/vx_app_*.out` shows the binary and `ls /opt/vision_apps/test_data` shows the sets.
- The demo ends without an error line, or runs until the key the config names.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `command not found` or no such file for a binary | Build or install did not include it | `ti-jacinto-sdk-build`, `linux_fs_install_sd` |
| Cannot open a model, image or list file | Data set not installed | `ti-jacinto-deploy-sd` data-set step |
| Nothing on screen | No display, or `display_option 0` in the config | Check the config; the user attaches a display |
| Hangs at start, or IPC error | Remote core not running | `ti-jacinto-diagnostic` |
| Camera demo fails on a board without sensors | It needs a sensor | Use a file-based demo |
| Script cannot find its config | Run from a different directory | `cd /opt/vision_apps` first |
| Wrong demo set for the SoC | `vision_apps_lite` versus `vision_apps_evm` | Run the inventory for the SoC |

## Docs

Vision Apps user guide in the release docs describes each demo. Use the docs MCP
(`jacinto_docs_search`, then `jacinto_docs_read`) as set out in `references/mcp-usage.md`; that file also gives the
hosted URL patterns for when the MCP is not installed.
