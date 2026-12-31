#!/usr/bin/env python3
"""Show what 'make linux_fs_install_sd' would do to an SD card, without doing it.

  sd-install-plan.py [--boot-mount PATH] [--root-mount PATH] [NAME=value ...]

Runs 'make -n linux_fs_install_sd' in sdk_builder (a dry run: make prints the recipe commands
instead of running them) and groups them by what they touch: the SD card root and boot partitions,
the local targetfs/ tree, and the stage directories under /tmp. It also checks that the build
outputs the recipe copies exist, because those copy lines end in '|| true' and a missing build
copies nothing without any error.

Limits of a dry run: make still evaluates $(shell ...) calls while reading the makefiles, and
runs recipe lines that call $(MAKE), but those children are also dry runs. In the CICD 12.01.00.00
makefiles the only $(shell) calls found are read-only (find, losetup -f). Read any new SDK's
makefiles for side effects before trusting this on it.

SOC must be set (TISDK_IMAGE defaults to adas). PSDK_PATH is searched upward from the current
directory if unset. NAME=value arguments are passed to make, for example HS=1. HS must be on
the make command line: an environment HS is ignored by this makefile (checked).

Exit codes: 0 plan printed, 1 make failed, 2 bad usage.
"""
import argparse
import getpass
import glob
import os
import re
import shlex
import subprocess
import sys

VAR_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=[A-Za-z0-9_./,:+@-]*$")
DENIED = re.compile(r"^(SHELL|MFLAGS|CURDIR|\.SHELLFLAGS|MAKE.*)=")
WRITERS = {"cp", "mv", "install", "ln"}
ALL_ARGS = {"rm", "mkdir", "chmod", "chown", "sync", "tar"}
STAGE_PREFIX = "/tmp/tivision_apps_"
REDIRECTS = ("||", "&&", ";", ">", "2>", "2>&1", "&>")


def find_psdk():
    path = os.environ.get("PSDK_PATH")
    if path:
        return os.path.realpath(path) if os.path.isfile(os.path.join(path, "sdk_builder", "Makefile")) else None
    here = os.getcwd()
    while here != "/":
        if os.path.isfile(os.path.join(here, "sdk_builder", "Makefile")):
            return here
        here = os.path.dirname(here)
    return None


def command_tokens(line):
    """Split one make output line into (command, args), cutting at the first redirect or operator."""
    try:
        toks = shlex.split(line, comments=False)
    except ValueError:
        return None, []
    if not toks:
        return None, []
    cut = len(toks)
    for i, t in enumerate(toks):
        if t in REDIRECTS or t.startswith(("2>", ">")):
            cut = i
            break
    toks = toks[:cut]
    if not toks:
        return None, []
    return toks[0], [t for t in toks[1:] if not t.startswith("-")]


def under(path, base):
    base = base.rstrip("/")
    return path == base or path.startswith(base + "/")


def where(path, root, boot, psdk):
    if under(path, boot):
        return "boot"
    if under(path, root):
        return "root"
    if under(path, os.path.join(psdk, "targetfs")):
        return "local"
    if path.startswith(STAGE_PREFIX):
        return "stage"
    return None


def analyze(lines, root, boot, psdk):
    """Group a dry-run's commands. Pure function: no I/O except glob checks on copy sources."""
    groups = {k: {"removed": [], "written": [], "other": []} for k in ("root", "boot", "local", "stage")}
    sources, seen = [], set()
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        cmd, args = command_tokens(line)
        if cmd is None:
            continue
        if cmd in WRITERS and len(args) >= 2:
            dest = args[-1]
            g = where(dest, root, boot, psdk)
            if g:
                groups[g]["written"].append(line)
            for src in args[:-1]:
                if src.startswith(psdk + "/") and "/out/" in src and src not in seen:
                    seen.add(src)
                    sources.append(src)
        elif cmd in ALL_ARGS:
            for a in args:
                g = where(a, root, boot, psdk)
                if g:
                    key = "removed" if cmd == "rm" else "other"
                    groups[g][key].append(line)
                    break
    present = [s for s in sources if glob.glob(s)]
    missing = [s for s in sources if not glob.glob(s)]
    return groups, present, missing


def render(groups, present, missing, root, boot, psdk):
    out = []
    names = (("root", f"SD root partition ({root})"), ("boot", f"SD boot partition ({boot})"),
             ("local", f"Local {os.path.join(psdk, 'targetfs')} (also modified)"),
             ("stage", f"Stage directories under {STAGE_PREFIX}* (deleted and recreated)"))
    for key, title in names:
        g = groups[key]
        out.append(f"== {title}")
        if not any(g.values()):
            out.append("   untouched")
            out.append("")
            continue
        out.append(f"   {len(g['removed'])} removal(s), {len(g['written'])} copy/install, {len(g['other'])} other")
        for line in g["removed"] + g["other"]:
            out.append(f"   {line}")
        for line in g["written"][:4]:
            out.append(f"   {line}")
        if len(g["written"]) > 4:
            out.append(f"   ... and {len(g['written']) - 4} more copy line(s)")
        out.append("")
    out.append("== Build outputs the copies read")
    total = len(present) + len(missing)
    if total == 0:
        out.append("   none found in the plan")
    else:
        out.append(f"   {len(present)} of {total} source path(s) exist")
        if missing:
            out.append("   MISSING (these copy lines end in '|| true', so make would not stop):")
            for s in missing[:8]:
                out.append(f"     {s}")
            if len(missing) > 8:
                out.append(f"     ... and {len(missing) - 8} more")
    out.append("")
    notes = []
    if not any(groups["boot"].values()):
        notes.append("The boot partition is NOT updated by this target for this SoC/flags (the SDK sets "
                     "HS=1 or you passed it). Boot files then come from install_to_sd_card.sh.")
    if missing:
        notes.append("Part of the build is missing: run the build first, or the card gets no demo binaries.")
    for n in notes:
        out.append("NOTE: " + n)
    out.append("This is a plan only. Nothing was changed.")
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    user = os.environ.get("USER") or getpass.getuser()
    parser.add_argument("--boot-mount", default=f"/media/{user}/boot")
    parser.add_argument("--root-mount", default=f"/media/{user}/root")
    parser.add_argument("vars", nargs="*", metavar="NAME=value")
    args = parser.parse_args(argv)

    for v in args.vars:
        if not VAR_RE.match(v) or DENIED.match(v):
            print(f"sd-install-plan: only plain NAME=value make variables are allowed, got '{v}'", file=sys.stderr)
            return 2
    for label, p in (("--boot-mount", args.boot_mount), ("--root-mount", args.root_mount)):
        if not re.match(r"^/[A-Za-z0-9_./-]+$", p) or ".." in p.split("/") or p.rstrip("/") == "":
            print(f"sd-install-plan: {label} must be a plain absolute path, got '{p}'", file=sys.stderr)
            return 2

    soc = os.environ.get("SOC", "")
    image = os.environ.get("TISDK_IMAGE", "adas")
    if soc not in ("j721e", "j721s2", "j722s", "j742s2", "j784s4"):
        print("sd-install-plan: set SOC to one of j721e j721s2 j722s j742s2 j784s4", file=sys.stderr)
        return 2
    if image != "adas":
        print(f"sd-install-plan: TISDK_IMAGE={image} is not supported; only adas is in scope", file=sys.stderr)
        return 2
    psdk = find_psdk()
    if not psdk:
        print("sd-install-plan: no SDK found (no sdk_builder/Makefile); set PSDK_PATH", file=sys.stderr)
        return 2

    root = args.root_mount.rstrip("/")
    boot = args.boot_mount.rstrip("/")
    cmd = ["make", "-n", "linux_fs_install_sd", f"LINUX_SD_FS_ROOT_PATH={root}",
           f"LINUX_SD_FS_BOOT_PATH={boot}", *args.vars]
    env = dict(os.environ, SOC=soc, TISDK_IMAGE=image)
    try:
        res = subprocess.run(cmd, cwd=os.path.join(psdk, "sdk_builder"), env=env,
                             capture_output=True, text=True, timeout=300, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"sd-install-plan: could not run make: {exc}", file=sys.stderr)
        return 1
    if res.returncode != 0:
        print("sd-install-plan: make -n failed:", file=sys.stderr)
        print("\n".join((res.stderr or res.stdout).strip().splitlines()[-8:]), file=sys.stderr)
        return 1

    print(f"SDK: {psdk} (SOC={soc})")
    if args.vars:
        print("make variables: " + " ".join(args.vars))
    print()
    groups, present, missing = analyze(res.stdout.splitlines(), root, boot, psdk)
    print(render(groups, present, missing, root, boot, psdk))
    return 0


if __name__ == "__main__":
    sys.exit(main())
