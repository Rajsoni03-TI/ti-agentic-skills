#!/usr/bin/env python3
"""Check what a QNX+RTOS build of the Jacinto PSDK needs, without building. Read-only.

Usage: qnx-plan.py [--psdk-path DIR] [--soc SOC] [NAME=value ...]

  --psdk-path  directory that contains sdk_builder/ (default: PSDK_PATH, else search upward)
  --soc        j721e | j721s2 | j722s | j742s2 | j784s4 (default: SOC)
  NAME=value   make variables to try, such as QNX_SDP_VERSION=710 or QNX_BASE=/opt/qnx800

Paths are resolved by the SDK's own sdk_builder/tools_path.mak (so command-line overrides and
the environment behave as they do for 'make'), then each one is tested. Nothing is built,
downloaded, created or written. The QNX SDP is licensed software: this never fetches it.

Exit codes: 0 every required item is present, 1 something required is missing, 2 bad usage.
"""
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

from jacinto_sdk import build_flags, identity

ARG_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=[A-Za-z0-9_./,:+@-]*$")
SHOW = (
    "QNX_SDP_VERSION", "QNX_BASE", "QNX_HOST", "QNX_TARGET", "QNX_CROSS_COMPILER_TOOL",
    "PSDK_QNX_PATH", "PSDK_QNX_BUILD_PATH", "QNX_FS_PATH", "QNX_BOOT_PATH",
    "QNX_SD_FS_ROOT_PATH", "QNX_SD_FS_QNX_PATH", "QNX_SD_FS_BOOT_PATH",
)


def resolve_paths(psdk, soc, overrides, env):
    """Evaluate the QNX variables with the SDK's tools_path.mak; return {name: value}."""
    body = "include $(PSDK_PATH)/sdk_builder/tools_path.mak\nshow:\n" + "".join(
        f"\t@echo {name}=$({name})\n" for name in SHOW)
    cmd = ["make", "-s", "-f", "-", "show", *overrides]
    run_env = dict(env, PSDK_PATH=str(psdk), SOC=soc, TISDK_IMAGE="adas")
    res = subprocess.run(cmd, input=body, env=run_env, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        sys.exit("qnx-plan: could not read tools_path.mak: " + (res.stderr.strip() or res.stdout.strip()))
    values = {}
    for line in res.stdout.splitlines():
        name, _, value = line.partition("=")
        if name in SHOW:
            values[name] = value
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--psdk-path")
    parser.add_argument("--soc")
    parser.add_argument("overrides", nargs="*")
    args = parser.parse_args()
    for item in args.overrides:
        if not ARG_RE.match(item):
            print(f"qnx-plan: only NAME=value arguments are allowed, got '{item}'", file=sys.stderr)
            return 2

    env = dict(os.environ)
    if args.psdk_path:
        env["PSDK_PATH"] = args.psdk_path
    if args.soc:
        env["SOC"] = args.soc
    ident, _ = identity(env, "qnx-plan")
    env.update({k: ident[k] for k in ("PSDK_PATH", "SOC", "TISDK_IMAGE", "JACINTO_TRACK", "JACINTO_VERSION")})
    psdk, soc = Path(ident["PSDK_PATH"]), ident["SOC"]

    p = resolve_paths(psdk, soc, args.overrides, env)
    sdp = p["QNX_SDP_VERSION"]
    base, host, target = Path(p["QNX_BASE"]), Path(p["QNX_HOST"]), Path(p["QNX_TARGET"])
    pkg, build = Path(p["PSDK_QNX_PATH"]), Path(p["PSDK_QNX_BUILD_PATH"])
    compiler = host / "usr/bin" / (p["QNX_CROSS_COMPILER_TOOL"] + "gcc")

    print(f"# QNX build check: {soc}, {ident['JACINTO_TRACK']} {ident['JACINTO_VERSION']}")
    print(f"QNX_SDP_VERSION={sdp} (default 800 means SDP 8.0; 710 means 7.1)")
    print()
    results = []

    def check(label, ok, detail, required=True):
        results.append((label, ok, required))
        mark = "ok" if ok else ("MISSING" if required else "absent")
        print(f"{mark:8} {label}: {detail}")

    check("QNX SDP", base.is_dir(), str(base))
    check("QNX host tools", host.is_dir(), str(host))
    check("QNX target sysroot", target.is_dir(), str(target))
    check("QNX cross compiler", compiler.is_file(), str(compiler))
    check("PSDK QNX package", pkg.is_dir(), str(pkg))
    check("psdk_qnx_build.mk", (pkg / "qnx/psdk_qnx_build.mk").is_file(), str(pkg / "qnx/psdk_qnx_build.mk"))
    check("QNX build directory", build.is_dir(), str(build))
    print()

    flag_env = dict(env, BUILD_QNX_MPU="yes", BUILD_LINUX_MPU="no")
    flag_env.update(item.split("=", 1) for item in args.overrides)
    flags, reason = build_flags(flag_env)
    if flags is None:
        print("make sdk_show_config with BUILD_QNX_MPU=yes failed:")
        print("  " + reason.replace("\n", "\n  "))
        print("  (without the PSDK QNX package this is expected: the flags file includes psdk_qnx_build.mk)")
    else:
        print("With BUILD_QNX_MPU=yes BUILD_LINUX_MPU=no, make resolves:")
        for name in ("BUILD_QNX_MPU", "BUILD_LINUX_MPU", "BUILD_APP_RTOS_QNX", "BUILD_APP_RTOS_LINUX", "PROFILE", "HS"):
            print(f"  {name}={flags.get(name, '(not set)')}")
    print()

    print("Install locations (from tools_path.mak; the card must be mounted at these names):")
    for name in ("QNX_SD_FS_BOOT_PATH", "QNX_SD_FS_ROOT_PATH", "QNX_SD_FS_QNX_PATH"):
        print(f"  {name}={p[name]}")
    print(f"  QNX_FS_PATH={p['QNX_FS_PATH']}  QNX_BOOT_PATH={p['QNX_BOOT_PATH']}")
    print()

    missing = [label for label, ok, required in results if required and not ok]
    if missing:
        print(f"Not ready: {len(missing)} required item(s) missing: {', '.join(missing)}.")
        if "PSDK QNX package" in missing:
            print("The PSDK QNX package is a separate download; this tool does not fetch it.")
        return 1
    print("Ready to configure a QNX build.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
