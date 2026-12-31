#!/usr/bin/env python3
"""Check that a TIOVX user kernel is wired into every place the SDK needs it. Read-only.

Usage: kernel-wiring.py KERNEL [--psdk-path DIR] [--soc SOC] [--list]

  KERNEL   the kernel's base name as used in its files, for example img_add
           (files tivx_img_add.c / vx_img_add_target.c, macro TIVX_C7X_KERNEL_IMG_ADD_NAME)
  --list   list the kernels the img_proc module registers and exit

For the module that holds KERNEL it checks each link of the chain the SDK uses:
  1. a name string "com.ti.<module>...<kernel>" in the module's include/TI/*kernels*.h
  2. the host file (tivx_<kernel>*.c) and the target file (vx_<kernel>*target*.c) exist
  3. the host concerto.mak compiles the host file; a target concerto.mak builds a library for it
  4. a node-creation function in the module's node API source names the kernel
  5. a register function: the target-side list is registered by a tivxRegister... function that the
     platform's app_init.c calls on the right core, and the library is linked by
     platform/rtos/<soc>/concerto_c7x_inc.mak (or the matching core include) via SYS_STATIC_LIBS

It searches text; it does not parse C or build anything, so a pass means the references exist, not
that the kernel compiles or runs. Exit codes: 0 every link found, 1 a link is missing, 2 bad usage.
"""
import argparse
import os
import re
import sys
from pathlib import Path

from jacinto_sdk import identity

MODULES = ("img_proc", "stereo", "srv", "sample", "common", "fileio")
SKIP_DIRS = {".git", "out", "lib", "obj", "node_modules"}


def walk_files(root, suffixes):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if name.endswith(suffixes):
                yield Path(dirpath) / name


def grep(paths, pattern):
    rx = re.compile(pattern)
    hits = []
    for path in paths:
        try:
            text = path.read_text(errors="replace")
        except OSError:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if rx.search(line):
                hits.append((path, number, line.strip()))
    return hits


def rel(psdk, path):
    try:
        return str(path.relative_to(psdk))
    except ValueError:
        return str(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("kernel", nargs="?")
    parser.add_argument("--psdk-path")
    parser.add_argument("--soc")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    if not args.list and not args.kernel:
        print("kernel-wiring: give a KERNEL name or --list", file=sys.stderr)
        return 2
    if args.kernel and not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", args.kernel):
        print("kernel-wiring: KERNEL must be letters, digits and underscores", file=sys.stderr)
        return 2

    env = dict(os.environ)
    if args.psdk_path:
        env["PSDK_PATH"] = args.psdk_path
    if args.soc:
        env["SOC"] = args.soc
    ident, _ = identity(env, "kernel-wiring")
    psdk, soc = Path(ident["PSDK_PATH"]), ident["SOC"]
    kroot = psdk / "app_kernels/kernels"
    if not kroot.is_dir():
        sys.exit(f"kernel-wiring: {kroot} not found")

    if args.list:
        for module in MODULES:
            names = grep(walk_files(kroot / module / "include", (".h",)), r'#define\s+TIVX_\w*KERNEL\w*_NAME\s+"')
            print(f"{module}: {len(names)} kernel name(s)")
            for path, number, line in names[:200]:
                match = re.search(r'#define\s+(\w+)\s+"([^"]+)"', line)
                if match:
                    print(f"  {match.group(2)}  ({match.group(1)})")
        return 0

    kernel = args.kernel
    upper = kernel.upper()
    module = None
    name_hits = []
    for m in MODULES:
        hits = grep(walk_files(kroot / m, (".h",)), rf'#define\s+TIVX_\w*{upper}_NAME\s+"')
        if hits:
            module, name_hits = m, hits
            break

    results = []

    def check(label, ok, detail):
        results.append(ok)
        print(f"{'ok' if ok else 'MISSING':8} {label}: {detail}")

    print(f"# Wiring check for kernel '{kernel}' ({soc}, {ident['JACINTO_TRACK']} {ident['JACINTO_VERSION']})")
    print()
    if module is None:
        check("kernel name macro", False, f"no `#define TIVX_*{upper}_NAME \"...\"` under {rel(psdk, kroot)}; "
              "use --list to see the names that exist")
        print()
        print("Not wired: the kernel is not declared. Start with its name macro and parameter indices.")
        return 1
    mroot = kroot / module
    path, number, line = name_hits[0]
    check("kernel name macro", True, f"{rel(psdk, path)}:{number}  {line}")

    host_files = [p for p in walk_files(mroot / "host", (".c",)) if re.search(rf"tivx_{kernel}\w*\.c$|{kernel}\w*host\w*\.c$", p.name)]
    target_files = [p for p in walk_files(mroot / "target", (".c",)) if re.search(rf"{kernel}\w*target\w*\.c$|vx_{kernel}\w*\.c$", p.name)]
    check("host source", bool(host_files), ", ".join(rel(psdk, p) for p in host_files) or f"no tivx_{kernel}*.c under {rel(psdk, mroot / 'host')}")
    check("target source", bool(target_files), ", ".join(rel(psdk, p) for p in target_files) or f"no *{kernel}*target*.c under {rel(psdk, mroot / 'target')}")

    host_mak = mroot / "host/concerto.mak"
    host_ok = host_mak.is_file() and any(re.search(rf"\b{re.escape(p.name)}\b", host_mak.read_text(errors="replace")) for p in host_files)
    if not host_ok and host_mak.is_file() and "all-c-files" in host_mak.read_text(errors="replace"):
        host_ok = True
        host_detail = f"{rel(psdk, host_mak)} uses all-c-files, so any host .c file is compiled"
    else:
        host_detail = rel(psdk, host_mak) + (" lists the host file" if host_ok else " does not list the host file")
    check("host build rule", host_ok, host_detail)

    lib_names = []
    for target_file in target_files:
        mak = target_file.parent / "concerto.mak"
        if mak.is_file():
            lib_names += re.findall(r"TARGET\s*:=\s*(\S+)", mak.read_text(errors="replace"))
    check("target build rule", bool(lib_names), ("library " + ", ".join(sorted(set(lib_names)))) if lib_names else
          "no concerto.mak beside the target source with a TARGET := line")

    node_api = grep(walk_files(mroot / "host", (".c",)), rf"TIVX_\w*{upper}_NAME")
    check("node creation function", bool(node_api), f"{rel(psdk, node_api[0][0])}:{node_api[0][1]}" if node_api else
          "no host source passes the name macro to vxGetKernelByName")

    register_fn = None
    for target_file in target_files:
        for fn_path in walk_files(target_file.parent, (".c",)):
            text = fn_path.read_text(errors="replace")
            match = re.search(r"void\s+(tivxRegister\w+)\s*\(void\)", text)
            if match:
                register_fn = (match.group(1), fn_path)
                break
        if register_fn:
            break
    if register_fn is None:
        for fn_path in walk_files(mroot / "target", (".c",)):
            match = re.search(r"void\s+(tivxRegister\w+)\s*\(void\)", fn_path.read_text(errors="replace"))
            if match:
                register_fn = (match.group(1), fn_path)
                break
    check("target register function", register_fn is not None,
          f"{register_fn[0]} in {rel(psdk, register_fn[1])}" if register_fn else "no tivxRegister...(void) beside the target source")

    platform = psdk / "platform/rtos" / soc
    if register_fn:
        calls = grep(walk_files(platform / "common", (".c",)), rf"\b{register_fn[0]}\s*\(")
        check(f"{soc} app_init calls it", bool(calls),
              ", ".join(f"{rel(psdk, p)}:{n}" for p, n, _ in calls[:3]) if calls else f"{register_fn[0]} is not called under {rel(psdk, platform / 'common')}")
    else:
        check(f"{soc} app_init calls it", False, "no register function to look for")

    if lib_names:
        linked = []
        for lib in set(lib_names):
            linked += grep(walk_files(platform, (".mak",)), rf"SYS_STATIC_LIBS\s*\+?=.*\b{re.escape(lib)}\b")
        check(f"{soc} links the library", bool(linked),
              ", ".join(f"{rel(psdk, p)}:{n}" for p, n, _ in linked[:3]) if linked else
              f"no SYS_STATIC_LIBS line for {', '.join(sorted(set(lib_names)))} under {rel(psdk, platform)}")
        commented = [h for h in linked if h[2].lstrip().startswith("#")]
        if commented and len(commented) == len(linked):
            print("warning  every link line found is commented out")
    else:
        check(f"{soc} links the library", False, "no library name to look for")

    print()
    if all(results):
        print("All links found. This is a text search: it does not show that the kernel builds or runs.")
        return 0
    print(f"{results.count(False)} link(s) missing: the kernel is not fully wired for {soc}.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
