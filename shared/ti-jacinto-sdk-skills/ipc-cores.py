#!/usr/bin/env python3
"""Map a Jacinto SDK's remote cores to IPC ids, build macros and firmware links. Read-only.

Usage: ipc-cores.py [--psdk-path DIR] [--soc SOC] [--header FILE]

For one SoC it joins four things the SDK keeps in separate places:
  - the IPC CPU id table in app_utils/utils/ipc/include/app_ipc.h (APP_IPC_CPU_* for that SoC)
  - the BUILD_CPU_* flags that 'make sdk_show_config' resolves, and the ENABLE_IPC_<core> macro the
    platform build derives from each enabled flag (platform_build_flags.mak)
  - the Linux firmware link name for the core (makefile_linux_arm.mak)
and reports mismatches:
  - a core enabled in the build that has no id in the IPC table (the platform's ipc code cannot address it)
  - a core with an id in the table that is off (normal for MCU1_0 and MCU1_1; listed, not failed)
  - an enabled core with no firmware link rule (Linux would never start it)

It cannot see the running board. Whether a core is up is `ti-jacinto-diagnostic`'s job.

Exit codes: 0 consistent, 1 a mismatch, 2 bad usage.
"""
import argparse
import os
import re
import sys
from pathlib import Path

from jacinto_sdk import CPU_FLAG, build_flags, firmware_links, identity

SOCS = ("j721e", "j721s2", "j722s", "j742s2", "j784s4")
BLOCK_RE = re.compile(r"#if defined \(SOC_(\w+)\)(.*?)\n#endif", re.S)
ID_RE = re.compile(r"#define APP_IPC_CPU_(\w+?)\s+\(\s*(\d+)u\)")
NOT_REMOTE = {"MPU1_0", "MAX", "INVALID"}


def ipc_table(header, soc):
    """Return {core name in flag spelling: id} for a SoC from app_ipc.h, MPU entry excluded."""
    text = Path(header).read_text(errors="replace")
    table = {}
    for match in BLOCK_RE.finditer(text):
        if match.group(1).lower() != soc:
            continue
        for name, ident in ID_RE.findall(match.group(2)):
            if name not in NOT_REMOTE:
                table[name] = int(ident)
    return table


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--psdk-path")
    parser.add_argument("--soc", default=os.environ.get("SOC"))
    parser.add_argument("--header")
    args = parser.parse_args()
    if args.soc and args.soc not in SOCS:
        print(f"ipc-cores: unsupported SOC '{args.soc}'; choose one of: {' '.join(SOCS)}", file=sys.stderr)
        return 2

    env = dict(os.environ)
    if args.psdk_path:
        env["PSDK_PATH"] = args.psdk_path
    if args.soc:
        env["SOC"] = args.soc
    ident, _ = identity(env, "ipc-cores")
    env.update({k: ident[k] for k in ("PSDK_PATH", "SOC", "TISDK_IMAGE", "JACINTO_TRACK", "JACINTO_VERSION")})
    psdk, soc = Path(ident["PSDK_PATH"]), ident["SOC"]

    header = Path(args.header) if args.header else psdk / "app_utils/utils/ipc/include/app_ipc.h"
    if not header.is_file():
        print(f"ipc-cores: {header} not found", file=sys.stderr)
        return 2
    table = ipc_table(header, soc)
    if not table:
        print(f"ipc-cores: no IPC id table for {soc} in {header}", file=sys.stderr)
        return 1

    flags, reason = build_flags(env)
    if flags is None:
        print(f"ipc-cores: make sdk_show_config failed: {reason}", file=sys.stderr)
        return 1
    state = {}
    for key, value in flags.items():
        match = CPU_FLAG.match(f"{key}={value}")
        if match:
            state[match.group(1)] = value
    links, prefix = firmware_links(psdk, soc)
    link_by_core = {core.upper(): link for core, (link, _) in links.items()}

    names = set(table) | {c for c, v in state.items() if v == "yes" and c != "MPU1"}
    print(f"# IPC cores: {soc}, {ident['JACINTO_TRACK']} {ident['JACINTO_VERSION']}")
    print(f"IPC table: {header.relative_to(psdk) if header.is_relative_to(psdk) else header}")
    print()
    print("| Core | IPC id | Build flag | ENABLE_IPC macro | Firmware link | Note |")
    print("|---|---|---|---|---|---|")
    problems = 0
    for name in sorted(names, key=lambda n: (table.get(n, 999), n)):
        ipc_id = table.get(name)
        flag = state.get(name, "")
        enabled = flag == "yes"
        macro = f"ENABLE_IPC_{name}" if enabled else "-"
        link = link_by_core.get(name.upper(), "-")
        note = ""
        if enabled and ipc_id is None:
            note = "PROBLEM: enabled but no IPC id in the table"
            problems += 1
        elif enabled and link == "-" and name not in ("MPU1",):
            note = "PROBLEM: enabled but no firmware link rule"
            problems += 1
        elif not enabled and ipc_id is not None and flag == "":
            note = "in the IPC table but this build has no BUILD_CPU_ flag for it"
        elif not enabled and ipc_id is not None:
            note = "in the IPC table, off in this build"
        print(f"| {name} | {ipc_id if ipc_id is not None else '-'} | {flag or '(no flag)'} | {macro} | `{link}` | {note} |")
    print()
    print(f"Enabled remote cores: {', '.join(sorted(c for c in names if state.get(c) == 'yes' and c != 'MPU1'))}")
    print("MCU2_1 forces MCU2_0 on (platform_build_flags.mak); MCU1_1 is kept off because the MCU R5F runs in lock-step.")
    print()
    print("RESULT: " + (f"{problems} problem(s) found" if problems else "no problems found"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
