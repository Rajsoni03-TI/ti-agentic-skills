---
name: ti-jacinto-tidl-deploy
description: >
  Get a TIDL deep-learning model from the SDK's import tools onto a Jacinto target and check that a vision
  apps demo can find it: the TIDL PC tools and how they are built, the net and io file pair a demo config
  names, where models live under /opt/vision_apps/test_data, and a read-only checker that reports missing or
  unpaired model and data files. Use when a TIDL demo cannot open its model, a demo config names model files, the
  user asks whether a demo's models are present, wants to import or add a model, or asks what the TIDL tools in the SDK are.
  Covers j721e, j721s2, j722s, j742s2 and j784s4 (ADAS image).
license: BSD-3-Clause
metadata:
  socs: "j721e,j721s2,j722s,j742s2,j784s4"
  tracks: "release,cicd,dev"
  hlos: "linux"
---

# TIDL model deployment

TIDL runs on the C7x (and MMA) cores. A demo reads a **network file** (`tidl_net_<name>.bin`) and an **IO
description** (`tidl_io_<name>_<n>.bin`) named in its `.cfg`. Verified here: the SDK's TIDL layout, the `tidl_pc_tools`
make target, the import config format and the model paths in the demo configs of the CICD 12.01.00.00 checkout,
and `scripts/tidl-models-check.py` on that checkout's `targetfs` and on fake file systems. No model was imported,
no TIDL tool was run (their build outputs do not exist in that checkout), and no demo was run, so import options
and accuracy are not covered. Use the docs MCP for the TIDL user guide.

## When to use

- A TIDL demo fails to open `tidl_net_*.bin` or `tidl_io_*.bin`.
- The user asks how to import a model, where to put it, or which tools the SDK ships.
- Before running a TIDL demo, to check that its files are on the card or in `targetfs`.

Not for writing a new kernel (`ti-jacinto-tiovx-kernel`) or for running the demo (`ti-jacinto-vision-apps`).

## Inputs

The root to check (a mounted card's root partition, or `<sdk>/targetfs/`), the SoC, and the demo name if
known. For an import: the model file and its framework (ONNX, TFLite, Caffe, or a TVM/relay model).

## Steps

1. **Check what the demos need and what is present** (read-only):
   `python3 scripts/tidl-models-check.py --root <root> --soc <soc> [--demo <text>] [--psdk-path <sdk> --tools]`
   It reads every demo `.cfg` under `<root>/opt/vision_apps`, takes the paths into
   `/opt/vision_apps/test_data/`, and reports each as present or MISSING. Model files are told apart from
   data, and a `tidl_net_*` file with no `tidl_io_*` partner (or the reverse) is reported. If `test_data` is absent, no data
   set is installed: that is the usual cause, so go to step 2. It does not check that a model fits the SoC or the
   TIDL version.
2. **Install the data sets** that carry the SDK's own models and images. They are installed with
   `install_data_set_to_sd_card.sh` from `*_data_set_*.tar.gz` files (`ti-jacinto-deploy-sd`), which writes to the
   card and needs confirmation. In the CICD tree models are not built; the demos name
   `psdkra/tidl_models` and `tivx/tidl_models`.
3. **For your own model,** the SDK ships the TIDL import tools in `c7x-mma-tidl/tidl_tools/` (`tidl_model_import.out`
   and the ONNX, TFLite and relay importers, `tidl_model_secure.out`, `ti_cnnperfsim.out` and the TIDL runtime
   libraries). In a fresh checkout those entries are links to build outputs.
   `python3 scripts/tidl-models-check.py --root <root> --soc <soc> --psdk-path <sdk> --tools`
   reports each as present or "not built yet". The SDK's make target that produces them is
   `make tidl_pc_tools` (`makefile_tidl_mmalib.mak`): it builds the PC-emulation RTOS pieces, TIOVX and the TIDL PC
   libraries and packs `tidl_tools.tar.gz` into the SDK root. It needs the host libraries that
   `sdk_builder/scripts/setup_psdk_rtos.sh --install_tidl_deps` builds (protobuf, OpenCV, flatbuffers). Both are long,
   and the latter downloads sources; ask first and show the command.
4. **Import** with the tool and a config of the shape the SDK's own examples use. The shipped example,
   `c7x-mma-tidl/ti_dl/test/testvecs/config/import/public/caffe/tidl_import_mobilenet_v1.txt`, sets `modelType`,
   `inputNetFile`, `inputParamsFile`, `outputNetFile` and `outputParamsFile` (the prefix of the io file),
   input normalisation and size, `perfSimConfig`, `inData` and quantisation options. The device
   description it references is `device_config.cfg`; its `DEVICE_NAME` and memory sizes are per device, so do not
   copy a value from another SoC. Treat option meanings and values as documentation questions and look them up in the TIDL
   user guide through the docs MCP.
5. **Place the output** where the demo config says, under `/opt/vision_apps/test_data/<set>/tidl_models/` on the
   target, by copying onto the mounted root partition (ask first). Keep the pair together and keep the `_<n>` suffix
   the config names.
6. **Re-run step 1** against the card root. Then `ti-jacinto-vision-apps` for running the demo.

## Facts worth knowing

- The make rule `linux_fs_stage` copies `tidl_net_mobilenet_v1*` from the TIDL test vectors into
  `/opt/vision_apps/test_data/tivx/tidl_models/` only if the imported file exists in the checkout; it is not made for you.
- `INSTALL_TEST_DATA` (`makefile_test_data.mak`) runs `rm -rf` on `test_data/tivx/tidl_models` and
  `test_data/psdkra/tidl_models` (twice each), and its only copy-back of models is
  `tidl_models/$(SOC)/tivx/tidl_models` from `tiovx/conformance_tests/test_data`. So `linux_fs_install_sd_test_data` deletes a
  model you placed by hand in either folder, and does not restore `psdkra/tidl_models` itself; the demo configs
  that name it depend on the data-set tarballs. Keep your own models elsewhere, or reinstall them afterwards.
- `c7x-mma-tidl/version.txt` in the CICD checkout lists all five SoCs, not just the one set up.

## SoC differences

TIDL's device settings and model folders are per device. The checker warns when a config path names another SoC
(for example `/j721e/` while you asked for j784s4). `INSTALL_TEST_DATA` copies `tidl_models/<SOC>/tivx/tidl_models` for the SoC being built, so use the models for your SoC.

## Verify

- `tidl-models-check.py` ends with `0 missing, 0 model(s) without a partner` for the demo you will run.
- `--tools` shows the import tool present before you try to import.
- On the target, `ls /opt/vision_apps/test_data/*/tidl_models` lists the files the config names.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Demo cannot open `tidl_net_*.bin` | Data set not installed, or file in another folder | `tidl-models-check.py`; `ti-jacinto-deploy-sd` data sets |
| `no matching net/io partner` | Only one file of the pair copied | Copy both, with the `_<n>` the config names |
| `tidl_model_import.out is a link to a build output that does not exist` | PC tools not built | `make tidl_pc_tools` after `setup_psdk_rtos.sh --install_tidl_deps`; ask first |
| My model disappears after reinstalling test data | `INSTALL_TEST_DATA` removes the model folders | Reinstall your models, or keep them in another folder |
| Model loads but results are wrong or it fails on target | Import options, TIDL version or SoC mismatch | Check against the TIDL user guide; do not guess options |
| Config names a `/j721e/` path on another SoC | Config copied from another SoC | Use the models and config for your SoC |

## Docs

Use the docs MCP (`jacinto_docs_search`, then `jacinto_docs_read`) as set out in `references/mcp-usage.md` for the TIDL
user guide, supported layers, import options and the model zoo; that file also gives the hosted URL patterns for
when the MCP is not installed.
