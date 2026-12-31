#!/usr/bin/env python3
"""Report the remote-core firmware state of a Jacinto PSDK tree. Read-only.

Usage: fw-plan.py [--psdk-path DIR] [--soc SOC] [--profile release|debug] [--card-root DIR]

  --psdk-path  directory that contains sdk_builder/ (default: PSDK_PATH, else search upward)
  --soc        j721e | j721s2 | j722s | j742s2 | j784s4 (default: SOC)
  --profile    build profile of the images to look for (default: release, what 'make firmware' builds)
  --card-root  root of a mounted target file system (an SD card 'root' partition or a copy of
               targetfs) to compare against; only read

For every core the Linux install rules handle and that is enabled, prints:
  built     <platform>/out/<TARGET_SOC>/<arch>/<RTOS>/<profile>/vx_app_rtos_linux_<core>.out
  staged    <psdk>/psdk_fw/<soc>/<FIRMWARE_SUBFOLDER>/<image> (stripped copy made by 'make firmware')
  card      usr/lib/firmware/<FIRMWARE_SUBFOLDER>/<image> and the <prefix>-<name>-fw link under --card-root

Runs no build, copies nothing and writes nothing.
"""
import argparse
import hashlib
import os
import sys
import time
from pathlib import Path

from jacinto_sdk import CPU_FLAG, build_flags, firmware_links, identity

# makefile_linux_arm.mak skips the MCU1_0 copy for these SoCs (the prebuilt image is used).
NO_MCU1_0_COPY = {"j722s", "am62a"}


def out_dir(psdk, flags, core, profile):
    base = psdk / "platform/out" / flags.get("TARGET_SOC", "?")
    if core.startswith("mcu"):
        arch = "R5F"
    elif core.startswith("c6x"):
        arch = "C66"
    else:
        arch = flags.get("C7X_TARGET", "?")
    return base / arch / flags.get("RTOS", "?") / profile


def describe(path):
    if not path.is_file():
        return "missing"
    st = path.stat()
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime))
    return f"{st.st_size} B, {stamp}"


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def card_state(card, subfolder, image, link, staged):
    if card is None:
        return "-"
    fw_dir = card / "usr/lib/firmware"
    on_card = fw_dir / subfolder / image
    link_path = fw_dir / link
    parts = []
    if not on_card.is_file():
        parts.append("image missing")
    elif staged.is_file():
        parts.append("image matches staged" if sha256(on_card) == sha256(staged) else "image DIFFERS from staged")
    else:
        parts.append("image present")
    if link_path.is_symlink():
        target = os.readlink(link_path)
        parts.append(f"link -> {target}")
        if not link_path.exists():
            parts.append("link is broken")
    elif link_path.exists():
        parts.append("link is a regular file")
    else:
        parts.append("link missing")
    return "; ".join(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--psdk-path")
    parser.add_argument("--soc")
    parser.add_argument("--profile", default="release", choices=["release", "debug"])
    parser.add_argument("--card-root")
    args = parser.parse_args()

    env = dict(os.environ)
    if args.psdk_path:
        env["PSDK_PATH"] = args.psdk_path
    if args.soc:
        env["SOC"] = args.soc
    ident, _ = identity(env, "fw-plan")
    env.update({k: ident[k] for k in ("PSDK_PATH", "SOC", "TISDK_IMAGE", "JACINTO_TRACK", "JACINTO_VERSION")})
    psdk, soc = Path(ident["PSDK_PATH"]), ident["SOC"]

    flags, reason = build_flags(env)
    if flags is None:
        sys.exit(f"fw-plan: make sdk_show_config failed: {reason}")
    links, prefix = firmware_links(psdk, soc)
    if not links:
        sys.exit("fw-plan: sdk_builder/makerules/makefile_linux_arm.mak has no firmware block")

    card = Path(args.card_root) if args.card_root else None
    if card is not None and not card.is_dir():
        sys.exit(f"fw-plan: --card-root {card} is not a directory")

    subfolder = flags.get("FIRMWARE_SUBFOLDER") or "vision_apps_evm"
    staged_dir = psdk / "psdk_fw" / soc / subfolder
    flag_by_core = {}
    for key, value in flags.items():
        match = CPU_FLAG.match(f"{key}={value}")
        if match:
            flag_by_core[match.group(1).lower()] = value

    print(f"# Firmware state: {soc}, {ident['JACINTO_TRACK']} {ident['JACINTO_VERSION']}, profile {args.profile}")
    print(f"firmware subfolder: {subfolder}; link prefix: {prefix}-; HS={flags.get('HS') or '0'}")
    print(f"staged copies: {staged_dir}")
    if card is not None:
        print(f"card root: {card}")
    print()
    print("| Core | Image | Built | Staged | Card |")
    print("|---|---|---|---|---|")
    skipped = []
    missing_build = 0
    for core, (link, image) in sorted(links.items()):
        state = flag_by_core.get(core, "")
        if state != "yes":
            skipped.append(f"{core} ({'off' if state == 'no' else 'no flag on ' + soc})")
            continue
        if core == "mcu1_0" and soc in NO_MCU1_0_COPY:
            skipped.append(f"{core} (makefile does not copy it for {soc})")
            continue
        built = out_dir(psdk, flags, core, args.profile) / image
        staged = staged_dir / image
        if not built.is_file():
            missing_build += 1
        print(f"| {core} | `{image}` | {describe(built)} | {describe(staged)} | {card_state(card, subfolder, image, link, staged)} |")
    print()
    if skipped:
        print(f"Not listed: {', '.join(skipped)}.")
    if missing_build:
        print(f"{missing_build} enabled core(s) have no built image for profile {args.profile}: build first.")


if __name__ == "__main__":
    main()
