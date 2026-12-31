#!/usr/bin/env python3
"""Check that the TIDL model and data files a vision apps demo needs are present. Read-only.

Usage: tidl-models-check.py --root DIR [--psdk-path DIR] [--soc SOC] [--demo TEXT] [--tools]

  --root     the file system that holds /opt/vision_apps: a mounted card's root partition, the SDK's
             targetfs/, or any directory laid out like it (the checker looks under <root>/opt/vision_apps)
  --demo     only configs whose file name contains TEXT (for example od_cam)
  --tools    also report the state of the TIDL host tools in the SDK (tidl_tools/ and the links in it)

For each demo config under <root>/opt/vision_apps it extracts every path that starts with
/opt/vision_apps/test_data/ and tests whether the file or directory exists under <root>. Model files
are the ones whose names start with tidl_net_ or tidl_io_. A network and its IO description travel as a
pair named tidl_net_<name>.bin and tidl_io_<name>_<n>.bin (the SDK's own configs use _1); one without the
other is reported. Paths of other kinds are reported as data.

It cannot tell whether a model matches the SoC or the TIDL version; it only reports presence, pairing
and, when a config's own directory names a SoC, a mismatch with the SoC given by --soc. Nothing is run.

Exit codes: 0 everything the selected configs name is present, 1 something is missing, 2 bad usage.
"""
import argparse
import os
import re
import sys
from pathlib import Path

from jacinto_sdk import identity

SOCS = ("j721e", "j721s2", "j722s", "j742s2", "j784s4")
PATH_RE = re.compile(r"(/opt/vision_apps/test_data/[A-Za-z0-9_./+-]+)")
MODEL_RE = re.compile(r"^(tidl_net|tidl_io)_(.+?)(\.bin)?$")


def config_paths(cfg):
    found = []
    for lineno, line in enumerate(cfg.read_text(errors="replace").splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        for match in PATH_RE.findall(stripped):
            found.append((lineno, match.rstrip(".,;")))
    return found


def tools_state(psdk):
    tools = psdk / "c7x-mma-tidl/tidl_tools"
    if not tools.is_dir():
        return [("PROBLEM", f"{tools} not found")]
    out = []
    for name in ("tidl_model_import.out", "tidl_model_import.so", "libvx_tidl_rt.so", "PC_dsp_test_dl_algo.out"):
        path = tools / name
        if path.is_symlink() and not path.exists():
            out.append(("warn", f"{name} is a link to a build output that does not exist yet "
                                f"({os.readlink(path)}); build the TIDL PC tools first"))
        elif path.exists():
            out.append(("ok", f"{name} present"))
        else:
            out.append(("warn", f"{name} not present"))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--root", required=True)
    parser.add_argument("--psdk-path")
    parser.add_argument("--soc", default=os.environ.get("SOC"))
    parser.add_argument("--demo")
    parser.add_argument("--tools", action="store_true")
    args = parser.parse_args()

    root = Path(args.root)
    base = root / "opt/vision_apps"
    if not base.is_dir():
        print(f"tidl-models-check: {base} not found; --root must contain opt/vision_apps", file=sys.stderr)
        return 2
    if args.soc and args.soc not in SOCS:
        print(f"tidl-models-check: unsupported SOC '{args.soc}'; choose one of: {' '.join(SOCS)}", file=sys.stderr)
        return 2

    configs = sorted(p for p in base.rglob("*.cfg"))
    if args.demo:
        configs = [c for c in configs if args.demo in c.name]
    if not configs:
        print("No matching .cfg files under " + str(base))
        return 2

    data_root = root
    test_data = root / "opt/vision_apps/test_data"
    print(f"Root: {root}")
    print(f"test_data folder: {'present' if test_data.is_dir() else 'ABSENT (no data set installed)'}")
    print()

    missing = 0
    unpaired = 0
    checked = set()
    rows = []
    for cfg in configs:
        for lineno, path in config_paths(cfg):
            key = (cfg.name, path)
            if key in checked:
                continue
            checked.add(key)
            real = data_root / path.lstrip("/")
            exists = real.exists()
            name = Path(path).name
            kind = "model" if MODEL_RE.match(name) else "data"
            pair = None
            if kind == "model" and exists:
                match = MODEL_RE.match(name)
                stem = match.group(2)
                if match.group(1) == "tidl_net":
                    twins = list(real.parent.glob(f"tidl_io_{stem}_*"))
                else:
                    twins = list(real.parent.glob(f"tidl_net_{re.sub(r'_[0-9]+$', '', stem)}*"))
                pair = bool(twins)
                if not pair:
                    unpaired += 1
            if not exists:
                missing += 1
            rows.append((cfg.name, lineno, kind, path, exists, pair))

    if not rows:
        print("The selected configs name no /opt/vision_apps/test_data paths.")
        return 0

    print("| Config | Line | Kind | Path | Present |")
    print("|---|---|---|---|---|")
    for cfg, lineno, kind, path, exists, pair in rows:
        state = "yes" if exists else "MISSING"
        if pair is False:
            state += " (no matching net/io partner)"
        print(f"| {cfg} | {lineno} | {kind} | `{path}` | {state} |")
    print()

    soc_dirs = {}
    for _, _, _, path, _, _ in rows:
        for soc in SOCS:
            if f"/{soc}/" in path:
                soc_dirs.setdefault(soc, set()).add(path)
    if args.soc:
        wrong = {s: p for s, p in soc_dirs.items() if s != args.soc}
        if wrong:
            print(f"warning: paths name a different SoC than {args.soc}: " + ", ".join(sorted(wrong)))

    total = len(rows)
    print(f"{total} path(s) in {len(configs)} config(s): {missing} missing, {unpaired} model(s) without a partner.")
    if args.tools and args.psdk_path:
        env = dict(os.environ, PSDK_PATH=args.psdk_path)
        if args.soc:
            env["SOC"] = args.soc
        ident, _ = identity(env, "tidl-models-check")
        print()
        print("TIDL host tools in the SDK:")
        for level, msg in tools_state(Path(ident["PSDK_PATH"])):
            print(f"  {level:7} {msg}")
    elif args.tools:
        print("--tools needs --psdk-path", file=sys.stderr)
        return 2
    return 1 if (missing or unpaired) else 0


if __name__ == "__main__":
    sys.exit(main())
