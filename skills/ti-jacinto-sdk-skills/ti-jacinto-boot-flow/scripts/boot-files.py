#!/usr/bin/env python3
"""Classify the boot files in a Jacinto boot partition or bootfs directory. Read-only.

Usage: boot-files.py BOOT_DIR [--soc SOC] [--root-dir DIR]

  BOOT_DIR    a mounted boot partition or the SDK's bootfs/ directory
  --soc       j721e | j721s2 | j722s | j742s2 | j784s4 (default: SOC, else guessed from file names)
  --root-dir  the matching root file system (a mounted root partition or the SDK's targetfs/); used to
              check that the device-tree overlays named in uEnv.txt exist under <root>/boot/dtb/

Reports which boot flow the files fit:
  U-Boot   tiboot3.bin, tispl.bin, u-boot.img (the SPL/U-Boot flow; the default SD flow)
  SBL      tiboot3.bin, tifs.bin, app, lateapp1/lateapp2 (+ atf_optee/ifs_qnx or linux images)
and checks uEnv.txt for the settings that must agree with the flow. Compares tiboot3.bin with the
GP, HS and HS-FS variants shipped next to it, by SHA-256. Reads files only; never mounts or writes.

Exit codes: 0 no problem found, 1 at least one PROBLEM line, 2 bad usage.
"""
import argparse
import hashlib
import os
import re
import sys
from pathlib import Path

SOCS = ("j721e", "j721s2", "j722s", "j742s2", "j784s4")
U_BOOT_FILES = ("tiboot3.bin", "tispl.bin", "u-boot.img")
SBL_BASE = ("tiboot3.bin", "tifs.bin", "app")
SBL_LATE = ("lateapp1", "lateapp2")
SBL_QNX = ("atf_optee.appimage", "ifs_qnx.appimage")
SBL_LINUX_COMBINED = ("atf_optee.appimage", "tidtb_linux.appimage", "tikernelimage_linux.appimage")
VARIANT_RE = re.compile(r"^tiboot3-(?P<soc>j\d+[a-z0-9]*)-(?P<kind>gp|hs-fs|hs)-evm\.bin$")
ENV_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*?)\s*$")


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_env(path):
    values = {}
    for line in path.read_text(errors="replace").splitlines():
        if line.lstrip().startswith("#"):
            continue
        match = ENV_RE.match(line)
        if match:
            values[match.group(1)] = match.group(2)
    return values


def analyse(boot, soc, root):
    """Return a list of (level, message); level is ok, info, warn or PROBLEM. Reads files only."""
    out = []

    def add(level, msg):
        out.append((level, msg))

    present = {p.name for p in boot.iterdir() if p.is_file()}
    has_uboot = all(f in present for f in ("tispl.bin", "u-boot.img"))
    has_sbl = "app" in present or any(f in present for f in SBL_LATE) or "tifs.bin" in present
    if "tiboot3.bin" not in present:
        add("PROBLEM", "tiboot3.bin is missing: every boot flow in the SDK makefiles copies it, and nothing else here replaces it")

    if has_uboot and has_sbl:
        add("warn", "both U-Boot files (tispl.bin, u-boot.img) and SBL files (app, tifs.bin, lateapp*) are "
                    "present; this check cannot tell which flow tiboot3.bin starts")
        flow = "mixed"
    elif has_uboot:
        flow = "u-boot"
        add("ok", "U-Boot flow: tiboot3.bin, tispl.bin and u-boot.img are present")
    elif has_sbl:
        flow = "sbl"
        missing = [f for f in SBL_BASE if f not in present]
        late = [f for f in SBL_LATE if f in present]
        if missing:
            add("PROBLEM", "SBL flow but missing: " + ", ".join(missing))
        else:
            add("ok", "SBL flow: tiboot3.bin, tifs.bin and app are present")
        if not late:
            add("warn", "no lateapp1 or lateapp2: the remote cores they load will not start from SBL")
        qnx = [f for f in SBL_QNX if f in present]
        linux = [f for f in SBL_LINUX_COMBINED if f in present]
        if len(qnx) == 2 and "ifs_qnx.appimage" in present:
            add("info", "QNX files present (atf_optee.appimage, ifs_qnx.appimage)")
        elif linux:
            add("info", "combined Linux appimages present: " + ", ".join(linux))
    else:
        flow = "unknown"
        add("PROBLEM", "neither U-Boot files (tispl.bin, u-boot.img) nor SBL files (app, tifs.bin, "
                       "lateapp*) found")

    variants = {}
    for name in present:
        match = VARIANT_RE.match(name)
        if match and (soc is None or match.group("soc") == soc):
            variants.setdefault(match.group("kind"), []).append(name)
    if "tiboot3.bin" in present and variants:
        mine = sha256(boot / "tiboot3.bin")
        same = sorted(k for k, names in variants.items() if any(sha256(boot / n) == mine for n in names))
        if same:
            add("info", "tiboot3.bin is byte-identical to the " + ", ".join(same).upper() +
                        " variant shipped here (" + ", ".join(sorted(variants)).upper() + " available)")
        else:
            add("warn", "tiboot3.bin matches none of the variants shipped here; it may be a custom build")
        if len(same) == 1 and same[0] == "gp":
            add("info", "the SDK ships separate GP, HS and HS-FS tiboot3 images (and the makefiles pick files by "
                        "device type): confirm the device type with the user before using a GP image on an HS part")
    elif "tiboot3.bin" in present:
        add("info", "no tiboot3-<soc>-{gp,hs,hs-fs}-evm.bin variants here to compare with")

    uenv = boot / "uEnv.txt"
    env = {}
    if uenv.is_file():
        env = read_env(uenv)
        add("info", "uEnv.txt: " + (", ".join(f"{k}={v}" for k, v in env.items()
                                              if k in ("dorprocboot", "name_overlays")) or "no dorprocboot or name_overlays"))
        proc = env.get("dorprocboot")
        if flow == "sbl" and proc == "1":
            add("PROBLEM", "dorprocboot=1 with the SBL flow: the SDK's own SBL install rule (j722s Linux) rewrites "
                           "this to 0 because SBL loads the remote cores; set dorprocboot=0")
        elif flow == "u-boot" and proc == "0":
            add("warn", "dorprocboot=0 with the U-Boot flow: U-Boot will not load the remote core firmware "
                        "(its boot_rprocs step runs only when dorprocboot is 1)")
        elif flow == "u-boot" and proc is None:
            add("info", "dorprocboot is not set in uEnv.txt; U-Boot's built-in default applies")
    elif flow in ("u-boot", "sbl"):
        add("warn", "no uEnv.txt: U-Boot uses its built-in environment, so no vision-apps overlay is applied")

    overlays = env.get("name_overlays", "").split()
    if overlays and root is not None:
        for overlay in overlays:
            path = root / "boot/dtb" / overlay
            if path.is_file():
                add("ok", f"overlay {overlay} exists under {root}/boot/dtb")
            else:
                add("PROBLEM", f"overlay {overlay} not found at {path}: U-Boot's get_overlay_mmc applies an "
                               "overlay only if loading it succeeds, so it is skipped without an error")
    elif overlays:
        add("info", "name_overlays is set; pass --root-dir to check that the overlay files exist")
    if soc and overlays and not any(f"k3-{soc}" in o for o in overlays):
        add("warn", f"no overlay name mentions k3-{soc}: check that uEnv.txt is for this SoC")
    return out


def guess_soc(boot):
    found = set()
    for p in boot.iterdir():
        match = VARIANT_RE.match(p.name)
        if match:
            found.add(match.group("soc"))
    return found.pop() if len(found) == 1 else None


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("boot_dir")
    parser.add_argument("--soc", default=os.environ.get("SOC"))
    parser.add_argument("--root-dir")
    args = parser.parse_args()

    boot = Path(args.boot_dir)
    if not boot.is_dir():
        print(f"boot-files: {boot} is not a directory", file=sys.stderr)
        return 2
    root = Path(args.root_dir) if args.root_dir else None
    if root is not None and not root.is_dir():
        print(f"boot-files: --root-dir {root} is not a directory", file=sys.stderr)
        return 2
    soc = args.soc or guess_soc(boot)
    if soc is not None and soc not in SOCS:
        print(f"boot-files: unsupported SOC '{soc}'; choose one of: {' '.join(SOCS)}", file=sys.stderr)
        return 2

    print(f"Boot dir: {boot}" + (f"   SoC: {soc}" if soc else "   SoC: not given"))
    version = boot / "version"
    if version.is_file():
        print(f"version : {version.read_text(errors='replace').strip()}")
    print()
    results = analyse(boot, soc, root)
    for level, msg in results:
        print(f"{level:8} {msg}")
    problems = [m for lvl, m in results if lvl == "PROBLEM"]
    print()
    print("RESULT: " + (f"{len(problems)} problem(s) found" if problems else "no problems found"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
