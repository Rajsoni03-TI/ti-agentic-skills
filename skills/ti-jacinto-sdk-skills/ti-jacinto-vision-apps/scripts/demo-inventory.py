#!/usr/bin/env python3
"""List the vision apps demos an SDK tree installs, with what each one needs. Read-only.

Usage: demo-inventory.py [--psdk-path DIR] [--soc SOC] [--demo NAME]

Reads vision_apps/apps/basic_demos/app_linux_fs_files/ and the install rule in
sdk_builder/makerules/makefile_linux_arm.mak, and reports for each run_*.sh script:
  the binary and config it launches, whether the config loops until a key is pressed
  (is_interactive 1), and what it reads (test-data folders under /opt/vision_apps/test_data,
  a live sensor, or a display option). Which folders a SoC installs follows the makefile: the
  vision_apps_all set for every SoC, plus vision_apps_lite for j722s and vision_apps_evm for the others.

Nothing is run, built or written. It states what the files say; it cannot tell whether a particular
demo works on a particular board.
"""
import argparse
import os
import re
import sys
from pathlib import Path

from jacinto_sdk import identity

LITE_SOCS = {"am62a", "j722s"}
BIN_RE = re.compile(r"(vx_app_[A-Za-z0-9_]+\.out)")
CFG_RE = re.compile(r"--cfg\s+(\S+)")
CAMERA_KEYS = ("sensor_index", "test_mode", "channel_mask", "en_out_capture_write")
DATA_RE = re.compile(r"/opt/vision_apps/test_data/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)")


def parse_cfg(path):
    keys = {}
    for line in path.read_text(errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        keys[parts[0]] = parts[1].strip() if len(parts) > 1 else ""
    return keys


def parse_script(path):
    """Return the list of (binary, args) launches in a run script, in order."""
    launches = []
    for line in path.read_text(errors="replace").splitlines():
        line = line.strip()
        if line.startswith("#"):
            continue
        match = BIN_RE.search(line)
        if match:
            launches.append((match.group(1), line))
    return launches


def describe(script, folder, cfg_dirs):
    launches = parse_script(script)
    if not launches:
        return None
    info = {"script": script.name, "folder": folder, "binaries": sorted({b for b, _ in launches}),
            "configs": [], "interactive": None, "data": set(), "models": set(), "live_sensor": None, "display": None, "notes": []}
    for _, line in launches:
        match = CFG_RE.search(line)
        if match:
            name = Path(match.group(1)).name
            info["configs"].append(name)
    for name in dict.fromkeys(info["configs"]):
        cfg = next((d / name for d in cfg_dirs if (d / name).is_file()), None)
        if cfg is None:
            info["notes"].append(f"{name} not found in the installed folders")
            continue
        keys = parse_cfg(cfg)
        if "is_interactive" in keys:
            info["interactive"] = keys["is_interactive"] == "1"
        if "display_option" in keys:
            info["display"] = keys["display_option"]
        if "file_read_enable" in keys:
            info["live_sensor"] = keys["file_read_enable"] != "1"
        elif any(k in keys for k in CAMERA_KEYS):
            info["live_sensor"] = True
        for folder_name in DATA_RE.findall(cfg.read_text(errors="replace")):
            (info["models"] if folder_name.endswith("tidl_models") else info["data"]).add(folder_name)
    if not info["configs"] and any("--cfg" not in line for _, line in launches):
        info["notes"].append("no --cfg: arguments are on the command line")
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--psdk-path")
    parser.add_argument("--soc")
    parser.add_argument("--demo", help="show only scripts whose name contains this text")
    args = parser.parse_args()

    env = dict(os.environ)
    if args.psdk_path:
        env["PSDK_PATH"] = args.psdk_path
    if args.soc:
        env["SOC"] = args.soc
    ident, _ = identity(env, "demo-inventory")
    psdk, soc = Path(ident["PSDK_PATH"]), ident["SOC"]

    base = psdk / "vision_apps/apps/basic_demos/app_linux_fs_files"
    if not base.is_dir():
        sys.exit(f"demo-inventory: {base} not found")
    soc_folder = "vision_apps_lite" if soc in LITE_SOCS else "vision_apps_evm"
    folders = ["vision_apps_all", soc_folder]
    cfg_dirs = [base / f for f in folders]
    scripts = []
    for f in folders:
        for script in sorted((base / f).glob("*.sh")):
            if script.name.startswith("run_") or script.name.startswith("auto_run_") or script.name == "autorun.sh":
                scripts.append((script, f))
    if args.demo:
        scripts = [(s, f) for s, f in scripts if args.demo in s.name]

    print(f"# Vision apps demos for {soc} ({ident['JACINTO_TRACK']} {ident['JACINTO_VERSION']})")
    print(f"Installed folders (per makefile_linux_arm.mak): {', '.join(folders)}")
    print("The scripts run from /opt/vision_apps on the target after `source ./vision_apps_init.sh`.")
    print()
    print("| Script | Binary | Config | Loops until key | Input and models | Display option |")
    print("|---|---|---|---|---|---|")
    count = 0
    for script, folder in scripts:
        info = describe(script, folder, cfg_dirs)
        if info is None:
            continue
        count += 1
        parts = []
        if info["live_sensor"] is True:
            parts.append("live sensor")
        if info["live_sensor"] is None and re.search(r"cam|srv", script.name):
            parts.append("camera likely (from the name; the config does not say)")
        if info["data"]:
            parts.append("files: " + ", ".join(sorted(info["data"])))
        if info["live_sensor"] is False and not info["data"]:
            parts.append("files (file_read_enable=1)")
        if info["models"]:
            parts.append("models: " + ", ".join(sorted(info["models"])))
        source = "; ".join(parts) or "not stated in the config"
        loop = {True: "yes", False: "no", None: "-"}[info["interactive"]]
        display = info["display"] if info["display"] is not None else "-"
        print(f"| {script.name} | {', '.join(info['binaries'])} | {', '.join(dict.fromkeys(info['configs'])) or '-'} "
              f"| {loop} | {source} | {display} |")
    print()
    print(f"{count} script(s) launch a vision apps binary.")
    print("'live sensor' is inferred from config keys (" + ", ".join(CAMERA_KEYS) + ", or "
          "file_read_enable=0); confirm against the config before promising a demo runs without a camera.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
