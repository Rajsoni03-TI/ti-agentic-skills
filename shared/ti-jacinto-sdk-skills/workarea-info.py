#!/usr/bin/env python3
"""Read-only report on a Jacinto dev workarea: a folder fetched with the repo tool.

  workarea-info.py [PATH] [--no-status] [--json]

PATH is the workarea root or any folder inside it (default: the current directory). The root is the
nearest folder, going upward, that holds a `.repo/` folder. The report covers the manifest the
workarea was initialised with, its revision, the component repositories, which of them have local
changes, the SoCs the workarea was prepared for, and how far setup and build got.

It only reads. It runs `git describe`, `git rev-parse` and `git status --porcelain` (with optional
locks off, so no index is rewritten) and never runs `repo`, `setup.sh` or a build. Remote URLs are not
printed. --no-status skips the per-repository `git status`, which is slow on a large workarea.

Exit status: 0 on a report, 2 when PATH is not inside a repo-tool workarea.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SOCS = ("j721e", "j721s2", "j722s", "j742s2", "j784s4")
GIT_ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "LC_ALL": "C"}
MAX_LISTED = 20


def git(path, *args):
    res = subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True,
                         env=GIT_ENV, check=False, timeout=60)
    return res.stdout.strip() if res.returncode == 0 else ""


def find_root(start):
    path = Path(start).resolve()
    for candidate in (path, *path.parents):
        if (candidate / ".repo").is_dir():
            return candidate
    return None


def manifest_chain(root):
    """Return (top manifest file, [files it includes, recursively]) from .repo/manifest.xml."""
    manifests = root / ".repo" / "manifests"
    top = None
    chain = []

    def walk(xml_path, depth=0):
        nonlocal top
        try:
            tree = ET.parse(xml_path)
        except (ET.ParseError, OSError):
            return
        for inc in tree.getroot().iter("include"):
            name = inc.get("name")
            if not name or depth > 8:
                continue
            if top is None:
                top = name
            if name not in chain:
                chain.append(name)
            walk(manifests / name, depth + 1)

    walk(root / ".repo" / "manifest.xml")
    return top, chain


def project_paths(root):
    listing = root / ".repo" / "project.list"
    if not listing.is_file():
        return []
    return [line.strip() for line in listing.read_text(errors="replace").splitlines() if line.strip()]


def dirty_projects(root, paths):
    def one(rel):
        out = git(root / rel, "status", "--porcelain")
        return rel, len([line for line in out.splitlines() if line])

    with ThreadPoolExecutor(8) as pool:
        return sorted((rel, n) for rel, n in pool.map(one, paths) if n)


def prepared_socs(root):
    found = []
    for item in sorted(root.glob(".component_versions_*_env")):
        match = re.fullmatch(r"\.component_versions_(\w+)_env", item.name)
        if match and match.group(1) in SOCS:
            found.append(match.group(1))
    return found


def report(root, status):
    manifests = root / ".repo" / "manifests"
    top, chain = manifest_chain(root)
    paths = project_paths(root)
    missing = [p for p in paths if not (root / p).is_dir()]
    info = {
        "root": str(root),
        "flow": "dev",
        "manifest": top,
        "manifest_includes": chain[1:],
        "manifest_branch": git(manifests, "rev-parse", "--abbrev-ref", "HEAD") or None,
        "revision": git(manifests, "describe", "--tags", "--always") or None,
        "projects": len(paths),
        "projects_missing_on_disk": missing[:MAX_LISTED],
        "socs_prepared": prepared_socs(root),
        "sdk_builder": (root / "sdk_builder" / "Makefile").is_file(),
        "setup_sh": (root / "setup.sh").is_file(),
        "targetfs": (root / "targetfs").is_dir(),
        "bootfs": (root / "bootfs").is_dir(),
        "built": (root / "vision_apps" / "out").is_dir() or (root / "platform" / "out").is_dir(),
    }
    if status:
        dirty = dirty_projects(root, [p for p in paths if p not in missing])
        info["projects_with_local_changes"] = len(dirty)
        info["local_changes"] = [{"path": p, "entries": n} for p, n in dirty[:MAX_LISTED]]
    return info


def next_step(info):
    if not info["sdk_builder"]:
        return "no sdk_builder/Makefile: this workarea has no SDK builder checked out; check the manifest"
    if not info["socs_prepared"]:
        return "no .component_versions_<soc>_env: the workarea was not prepared for a SoC; ask the user how it is prepared"
    return "ti-jacinto-sdk-build to build, ti-jacinto-generate-kb for the resolved configuration"


def render(info):
    def row(key, value):
        print(f"{key:<26}" if len(key) < 26 else f"{key} ", end="")
        print(value)

    print("== Dev workarea (repo tool)")
    row("root", info["root"])
    row("manifest", info["manifest"] or "unknown (no include in .repo/manifest.xml)")
    if info["manifest_includes"]:
        row("manifest includes", ", ".join(info["manifest_includes"]))
    row("manifest branch", info["manifest_branch"] or "unknown")
    row("revision (git describe)", info["revision"] or "unknown")
    row("component repositories", info["projects"])
    if info["projects_missing_on_disk"]:
        row("missing on disk", ", ".join(info["projects_missing_on_disk"]))
    print()
    print("== State")
    row("SoCs prepared", ", ".join(info["socs_prepared"]) or "none found")
    row("sdk_builder/Makefile", "yes" if info["sdk_builder"] else "no")
    row("setup.sh at the root", "yes (not used by this flow)" if info["setup_sh"] else "no")
    row("targetfs / bootfs", f"{'yes' if info['targetfs'] else 'no'} / {'yes' if info['bootfs'] else 'no'}")
    row("build output present", "yes" if info["built"] else "no")
    if "projects_with_local_changes" in info:
        print()
        print("== Local changes (git status per repository)")
        row("repositories changed", info["projects_with_local_changes"])
        for item in info["local_changes"]:
            row(f"  {item['path']}", f"{item['entries']} entries")
        extra = info["projects_with_local_changes"] - len(info["local_changes"])
        if extra > 0:
            row("  ...", f"{extra} more")
    print()
    print(f"next: {next_step(info)}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("path", nargs="?", default=".")
    parser.add_argument("--no-status", action="store_true", help="skip git status in every repository")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    root = find_root(args.path)
    if root is None:
        print(f"workarea-info: no .repo/ folder in or above {args.path}; this is not a repo-tool workarea",
              file=sys.stderr)
        return 2
    info = report(root, not args.no_status)
    if args.json:
        print(json.dumps(info, indent=2))
    else:
        render(info)
    return 0


if __name__ == "__main__":
    sys.exit(main())
