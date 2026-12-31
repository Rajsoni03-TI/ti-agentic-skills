#!/usr/bin/env python3
"""Check the Jacinto RTOS memory map for overlaps and for agreement with the Linux overlay. Read-only.

Usage: memmap-check.py [--psdk-path DIR] [--soc SOC] [--header FILE] [--dtbo FILE] [--root-dir DIR]

  --header    an app_mem_map.h (default: the SDK's, found as gen-sdk-facts.py does)
  --dtbo      a compiled overlay (k3-<soc>-vision-apps.dtbo) to compare with the header
  --root-dir  a root file system; uses <root>/boot/dtb/ti/k3-<soc>-vision-apps.dtbo when --dtbo is not given

Checks:
  1. every NAME_ADDR has a NAME_SIZE and the reverse
  2. regions that must not overlap do not: the DDR regions in the 32-bit window and the 64-bit window
     are checked separately. Overlaps the SDK's header has on purpose are not reported: a core's _DTS
     carve-out holding its own regions, DDR_SHARED_MEM holding its HOSTn parts, per-core views of the
     same C7x memory (DDR_C7X_x_y_* is core x's view of core y's) and each core's own L2 SRAM
  3. with a dtbo (read with dtc): (a) every header IPC and DTS region lies inside the union of the
     overlay's "vision-apps-*" reserved-memory nodes, and every overlay node lies inside header regions
     (the overlay may merge or split regions; only uncovered memory is reported); (b) each per-core label
     the overlay defines (vision_apps_<mcu|main>_r5fssN_coreM[_dma]_memory_region, vision_apps_c71_N_...)
     points at exactly the address and size of the matching header region, which is what decides whether
     the firmware and the Linux remoteproc driver agree on a core's memory

It prints what it found and what it could not decide. It never edits the header, the overlay or the card.
dtc must be on PATH for --dtbo or --root-dir.

Exit codes: 0 no problem found, 1 at least one PROBLEM, 2 bad usage.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from jacinto_sdk import find_mem_header, identity, parse_mem_header

SOCS = ("j721e", "j721s2", "j722s", "j742s2", "j784s4")
LABEL_RE = re.compile(r'^\s*(vision_apps_[A-Za-z0-9_]+)\s*=\s*"([^"]+)";')
R5_LABEL_RE = re.compile(r"^vision_apps_(mcu|main)_r5fss(\d)_core(\d)_(dma_)?memory_region$")
C7_LABEL_RE = re.compile(r"^vision_apps_c71_(\d)_(dma_)?memory_region$")
NODE_RE = re.compile(r"^\s*(vision-apps-[A-Za-z0-9_-]+)@([0-9a-f]+)\s*\{")
C7_VIEW_RE = re.compile(r"^DDR_C7X_\d_(\d)_")
LOCAL_RAM_RE = re.compile(r"^(L\dRAM_C\d+x_)\d")
REG_RE = re.compile(r"reg\s*=\s*<([^>]+)>")
WINDOW_32 = 0x1_0000_0000


def hexs(value):
    return f"0x{value:X}"


def dtbo_nodes(dtc, path):
    res = subprocess.run([dtc, "-I", "dtb", "-O", "dts", str(path)], capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "dtc failed")
    nodes = {}
    labels = {}
    name = None
    for line in res.stdout.splitlines():
        label = LABEL_RE.match(line)
        if label:
            labels[label.group(1)] = label.group(2).rsplit("/", 1)[-1]
            continue
        match = NODE_RE.match(line)
        if match:
            name = match.group(1) + "@" + match.group(2)
            continue
        if name:
            reg = REG_RE.search(line)
            if reg:
                cells = [int(c, 16) for c in reg.group(1).split()]
                if len(cells) == 4:
                    nodes[name] = ((cells[0] << 32) | cells[1], (cells[2] << 32) | cells[3])
                name = None
    return nodes, labels


def expected_header_names(label):
    """Map an overlay label to the header region base name, e.g. DDR_MCU2_1_DTS. None if not a core region."""
    match = R5_LABEL_RE.match(label)
    if match:
        kind, fss, core, dma = match.group(1), int(match.group(2)), match.group(3), match.group(4)
        mcu = 1 if kind == "mcu" else fss + 2
        return f"DDR_MCU{mcu}_{core}_" + ("IPC" if dma else "DTS")
    match = C7_LABEL_RE.match(label)
    if match:
        return f"DDR_C7x_{int(match.group(1)) + 1}_" + ("IPC" if match.group(2) else "DTS")
    return None


def nested_by_design(outer, inner):
    """A core's _DTS carve-out holds its own regions; shared memory holds its per-host parts."""
    if outer.endswith("_DTS"):
        core = outer[:-len("_DTS")]
        return inner == core or inner.startswith(core + "_")
    match = re.fullmatch(r"DDR_SHARED_MEM(_PHYS)?", outer)
    return bool(match) and bool(re.fullmatch(r"DDR_SHARED_MEM_HOST\d" + (match.group(1) or ""), inner))


def shared_name(name):
    """Names that differ only in which core is looking map to one name."""
    # DDR_C7X_2_1_*_PHYS is C7x_2's name for C7x_1's memory; L2RAM_C66x_N is each core's own SRAM.
    return LOCAL_RAM_RE.sub(r"\1", C7_VIEW_RE.sub(r"DDR_C7X_\1_", name))


def bad_overlaps(regions):
    """Yield each pair of (name, (addr, size)) that overlaps and is not meant to."""
    ordered = sorted(((n, v) for n, v in regions.items() if v[1]), key=lambda kv: (kv[1][0], -kv[1][1], kv[0]))
    for i, (n1, (a1, s1)) in enumerate(ordered):
        for n2, (a2, s2) in ordered[i + 1:]:
            if a2 >= a1 + s1:
                break
            if (a1, s1) == (a2, s2) and shared_name(n1) == shared_name(n2):
                continue
            if a2 + s2 <= a1 + s1 and nested_by_design(n1, n2):
                continue
            if (a1, s1) == (a2, s2) and nested_by_design(n2, n1):
                continue
            yield (n1, (a1, s1)), (n2, (a2, s2))


def analyse(regions, nodes, labels=None):
    out = []

    def add(level, msg):
        out.append((level, msg))

    full = {n: (p["ADDR"], p["SIZE"]) for n, p in regions.items() if "ADDR" in p and "SIZE" in p}
    half = sorted(n for n, p in regions.items() if not ("ADDR" in p and "SIZE" in p))
    add("info", f"{len(full)} region(s) with both ADDR and SIZE")
    for n in half:
        add("PROBLEM", f"{n} has only {'ADDR' if 'ADDR' in regions[n] else 'SIZE'}")
    for n, (addr, size) in sorted(full.items()):
        if size == 0:
            add("warn", f"{n} has size 0")

    shared_views = [n for n in full if re.search(r"DDR_C7X_\d(_\d)?_(LOCAL_HEAP|SCRATCH)", n) and not n.endswith("_PHYS")]
    check = {n: v for n, v in full.items() if n not in shared_views and not n.endswith("_PHYS")}
    overlaps = 0
    for (n1, (a1, s1)), (n2, (a2, s2)) in bad_overlaps(check):
        overlaps += 1
        add("PROBLEM", f"{n1} [{hexs(a1)}, {hexs(a1 + s1)}) overlaps {n2} [{hexs(a2)}, {hexs(a2 + s2)})")
    if not overlaps:
        add("ok", f"no unexpected overlaps among {len(check)} region(s)")
    if shared_views:
        add("info", f"{len(shared_views)} per-core C7x heap and scratch view(s) not overlap-checked here: "
                    "the header gives several cores the same virtual window and maps each to its own *_PHYS region")
    phys = {n: v for n, v in full.items() if n.endswith("_PHYS")}
    pover = 0
    for (n1, _), (n2, _) in bad_overlaps(phys):
        pover += 1
        add("PROBLEM", f"{n1} overlaps {n2} in the physical window")
    if phys and not pover:
        add("ok", f"no unexpected overlaps among {len(phys)} *_PHYS region(s)")

    if nodes is not None:
        node_spans = sorted((a, a + sz, n) for n, (a, sz) in nodes.items())

        def covered_by_nodes(lo, hi):
            """True if [lo, hi) lies inside the union of the overlay nodes (touching nodes are joined)."""
            pos = lo
            for nlo, nhi, _ in node_spans:
                if nhi <= pos:
                    continue
                if nlo > pos:
                    return False
                pos = nhi
                if pos >= hi:
                    return True
            return pos >= hi

        header_spans = sorted((a, a + sz, n) for n, (a, sz) in full.items()
                              if re.search(r"(IPC|DTS)$", n) and not n.endswith("_PHYS") and sz)
        uncovered = [(n, lo, hi) for lo, hi, n in header_spans if not covered_by_nodes(lo, hi)]
        for n, lo, hi in uncovered:
            add("PROBLEM", f"header {n} [{hexs(lo)}, {hexs(hi)}) is not inside any overlay reserved-memory node: "
                           "Linux does not reserve it for this core")
        if header_spans and not uncovered:
            add("ok", f"all {len(header_spans)} header IPC and DTS region(s) lie inside overlay nodes")

        def covered_by_header(lo, hi):
            pos = lo
            for hlo, hhi, _ in sorted((a, a + sz, n) for n, (a, sz) in full.items() if sz and not n.endswith("_PHYS")):
                if hhi <= pos:
                    continue
                if hlo > pos:
                    return False
                pos = max(pos, hhi)
                if pos >= hi:
                    return True
            return pos >= hi

        extra = [(n, a, a + sz) for n, (a, sz) in sorted(nodes.items()) if not covered_by_header(a, a + sz)]
        for n, lo, hi in extra:
            add("PROBLEM", f"overlay {n} [{hexs(lo)}, {hexs(hi)}) is not covered by header regions: the overlay "
                           "reserves memory the header does not define")
        if labels:
            wrong = checked = 0
            for label, node in sorted(labels.items()):
                base = expected_header_names(label)
                if base is None or base not in full or node not in nodes:
                    continue
                checked += 1
                (haddr, hsize), (oaddr, osize) = full[base], nodes[node]
                if (haddr, hsize) != (oaddr, osize):
                    wrong += 1
                    add("PROBLEM", f"core region {label} -> {node} is [{hexs(oaddr)}, +{hexs(osize)}) but the header's "
                                   f"{base} is [{hexs(haddr)}, +{hexs(hsize)}): the Linux remoteproc driver and the firmware "
                                   "built from the header would use different memory for this core")
            if checked and not wrong:
                add("ok", f"all {checked} per-core region label(s) in the overlay match the header exactly")
            elif not checked:
                add("info", "no per-core vision_apps_* region labels in the overlay could be matched to header names")
        exact = sum(1 for n, (a, sz) in nodes.items() if (a, sz) in set(full.values()))
        merged = len(nodes) - exact
        add("info", f"{len(nodes)} vision-apps node(s) in the overlay: {exact} match a header region exactly, "
                    f"{merged} are larger or smaller than one region (merged or split layouts are fine if covered)")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--psdk-path")
    parser.add_argument("--soc", default=os.environ.get("SOC"))
    parser.add_argument("--header")
    parser.add_argument("--dtbo")
    parser.add_argument("--root-dir")
    args = parser.parse_args()
    if args.soc and args.soc not in SOCS:
        print(f"memmap-check: unsupported SOC '{args.soc}'; choose one of: {' '.join(SOCS)}", file=sys.stderr)
        return 2

    header = Path(args.header) if args.header else None
    psdk = None
    if header is None:
        env = dict(os.environ)
        if args.psdk_path:
            env["PSDK_PATH"] = args.psdk_path
        if args.soc:
            env["SOC"] = args.soc
        ident, _ = identity(env, "memmap-check")
        psdk, soc = Path(ident["PSDK_PATH"]), ident["SOC"]
        header, dangling = find_mem_header(psdk, soc)
        if header is None:
            why = f"{dangling} is a link to a file that does not exist yet; build the SDK once" if dangling else \
                "no app_mem_map.h found"
            print(f"memmap-check: {why}", file=sys.stderr)
            return 1
    else:
        soc = args.soc
        if not header.is_file():
            print(f"memmap-check: {header} not found", file=sys.stderr)
            return 2

    dtbo = Path(args.dtbo) if args.dtbo else None
    if dtbo is None and args.root_dir:
        if not soc:
            print("memmap-check: --root-dir needs --soc (or SOC) to name the overlay", file=sys.stderr)
            return 2
        dtbo = Path(args.root_dir) / f"boot/dtb/ti/k3-{soc}-vision-apps.dtbo"
        if not dtbo.is_file():
            print(f"memmap-check: {dtbo} not found", file=sys.stderr)
            return 1
    nodes = labels = None
    if dtbo is not None:
        dtc = shutil.which("dtc")
        if dtc is None:
            print("memmap-check: dtc is not installed (package device-tree-compiler); cannot read the overlay",
                  file=sys.stderr)
            return 1
        try:
            nodes, labels = dtbo_nodes(dtc, dtbo)
        except RuntimeError as exc:
            print(f"memmap-check: {exc}", file=sys.stderr)
            return 1

    print(f"Header : {header}")
    if dtbo is not None:
        print(f"Overlay: {dtbo}")
    print()
    results = analyse(parse_mem_header(header), nodes, labels)
    for level, msg in results:
        print(f"{level:8} {msg}")
    problems = [m for lvl, m in results if lvl == "PROBLEM"]
    print()
    print("RESULT: " + (f"{len(problems)} problem(s) found" if problems else "no problems found"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
