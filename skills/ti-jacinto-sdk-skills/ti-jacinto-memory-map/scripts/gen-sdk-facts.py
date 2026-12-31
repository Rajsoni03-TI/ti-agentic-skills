#!/usr/bin/env python3
"""Print a Markdown fact sheet for an installed Jacinto PSDK. Read-only.

Usage: gen-sdk-facts.py [--psdk-path DIR] [--soc SOC] [--out FILE]

  --psdk-path  directory that contains sdk_builder/ (default: PSDK_PATH, else search upward)
  --soc        j721e | j721s2 | j722s | j742s2 | j784s4 (default: SOC)
  --out        write to FILE instead of stdout (refuses to overwrite an existing file)

Sources, in the order of the output sections:
  jacinto-env.sh       track, version, SoC
  show-config.sh       build flags as 'make sdk_show_config' resolves them
  makefile_linux_arm.mak   Linux firmware link names per core (via jacinto_sdk.py)
  app_mem_map.h        memory regions; only exists after the first build (or in a release package)

Runs no build and writes nothing except --out.
"""
import argparse
import os
import re
import sys
from pathlib import Path

from jacinto_sdk import CPU_FLAG, KEY_VALUE, build_flags, find_mem_header, firmware_links, identity, parse_mem_header

def memory_regions(psdk, soc):
    path, dangling = find_mem_header(psdk, soc)
    if path is not None:
        return path, parse_mem_header(path)
    return dangling, None


def component_versions(psdk, soc):
    path = psdk / f".component_versions_{soc}_env"
    if not path.is_file():
        return None
    rows = []
    for line in path.read_text(errors="replace").splitlines():
        match = KEY_VALUE.match(line.strip())
        if match:
            rows.append((match.group(1), match.group(2).strip('"')))
    return rows


def fmt_size(size):
    for unit, div in (("MiB", 1 << 20), ("KiB", 1 << 10)):
        if size >= div and size % div == 0:
            return f"{size // div} {unit}"
    return f"{size} B"


def render(psdk, ident, notes, flags, flag_error):
    soc = ident["SOC"]
    out = [f"# Jacinto PSDK facts: {soc}", ""]
    out += [
        "Generated from the installed SDK. Regenerate after a version change or a flag change.",
        "",
        "## SDK",
        "",
        "| Item | Value |",
        "|---|---|",
        f"| Path | `{psdk}` |",
        f"| Track | {ident['JACINTO_TRACK']} |",
        f"| Version | {ident['JACINTO_VERSION']} |",
        f"| SoC | {soc} |",
        f"| Image | {ident['TISDK_IMAGE']} |",
        "",
    ]
    if notes:
        out += [f"Note: {notes.removeprefix('jacinto-env: ')}", ""]

    out += ["## Build flags", ""]
    if flags is None:
        out += [f"Not available: `make sdk_show_config` failed. {flag_error}", ""]
    else:
        cores = sorted((m.group(1), m.group(2)) for k in flags if (m := CPU_FLAG.match(f"{k}={flags[k]}")))
        enabled = [c for c, v in cores if v == "yes"]
        disabled = [c for c, v in cores if v == "no"]
        out += [
            f"Enabled cores: {', '.join(enabled) or 'none'}",
            "",
            f"Disabled cores: {', '.join(disabled) or 'none'}",
            "",
            "| Flag | Value |",
            "|---|---|",
        ]
        for key in sorted(k for k in flags if not k.startswith("BUILD_CPU_")):
            out.append(f"| `{key}` | `{flags[key] or '(empty)'}` |")
        out.append("")

    links, prefix = firmware_links(psdk, soc)
    out += ["## Linux firmware names", ""]
    if not links:
        out += ["Not found: `sdk_builder/makerules/makefile_linux_arm.mak` has no firmware block.", ""]
    else:
        out += [
            f"Links are created under `/usr/lib/firmware/` with prefix `{prefix}-`; the image sits in the",
            "firmware subfolder (`FIRMWARE_SUBFOLDER` above).",
            "",
            "| Core | Enabled | Image | Link |",
            "|---|---|---|---|",
        ]
        flag_by_core = {}
        for key, value in (flags or {}).items():
            match = CPU_FLAG.match(f"{key}={value}")
            if match:
                flag_by_core[match.group(1).lower()] = value
        absent = []
        for core, (link, image) in sorted(links.items()):
            state = flag_by_core.get(core, "")
            if flags is not None and state not in ("yes", "no"):
                absent.append(core)
                continue
            out.append(f"| {core} | {state or '-'} | `{image}` | `{link}` |")
        if absent:
            out += ["", f"Not defined for {soc} (no `BUILD_CPU_*` flag): {', '.join(absent)}."]
        out += [
            "",
            "Per-SoC exceptions (for example j722s uses a prebuilt MCU1_0 image) are in the makefile; check it.",
            "",
        ]

    path, regions = memory_regions(psdk, soc)
    out += ["## Memory map", ""]
    if regions is None:
        if path is not None:
            out += [
                f"`{path.relative_to(psdk)}` is a link to a file that does not exist yet.",
                "The SDK generates it during the build; build once, then regenerate this sheet.",
                "",
            ]
        else:
            out += ["No `app_mem_map.h` found for this SoC in the usual locations.", ""]
    else:
        out += [
            f"From `{path.relative_to(psdk)}` ({len(regions)} regions).",
            "",
            "| Region | Address | Size |",
            "|---|---|---|",
        ]
        for name, parts in sorted(regions.items(), key=lambda kv: kv[1].get("ADDR", 0)):
            if "ADDR" in parts and "SIZE" in parts:
                out.append(f"| {name} | `0x{parts['ADDR']:08X}` | {fmt_size(parts['SIZE'])} |")
        out.append("")

    versions = component_versions(psdk, soc)
    out += ["## Component versions", ""]
    if versions is None:
        out += [f"`.component_versions_{soc}_env` is missing; the setup script has not completed.", ""]
    else:
        out += ["| Component | Version |", "|---|---|"]
        out += [f"| {k} | `{v}` |" for k, v in versions]
        out.append("")
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--psdk-path")
    parser.add_argument("--soc")
    parser.add_argument("--out")
    args = parser.parse_args()

    env = dict(os.environ)
    if args.psdk_path:
        env["PSDK_PATH"] = args.psdk_path
    if args.soc:
        env["SOC"] = args.soc

    ident, notes = identity(env, "gen-sdk-facts")
    env.update({k: ident[k] for k in ("PSDK_PATH", "SOC", "TISDK_IMAGE", "JACINTO_TRACK", "JACINTO_VERSION")})
    flags, flag_error = build_flags(env)
    text = render(Path(ident["PSDK_PATH"]), ident, notes, flags, flag_error)

    if args.out:
        target = Path(args.out)
        if target.exists():
            sys.exit(f"gen-sdk-facts: {target} exists; remove it or choose another --out")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text + "\n")
        print(f"wrote {target}")
    else:
        print(text)


if __name__ == "__main__":
    main()
