#!/usr/bin/env python3
"""Compare two memory dumps by 64-byte cache line, or count the all-zero lines of one.

  memdiff.py A.bin [B.bin] [--base ADDR] [--limit N]

With two dumps of the same region (a good run and a bad run, before and after) it lists the ranges that
differ, at ADDR plus offset, and how many lines are all zero in one but not the other. Whole zeroed or
stale lines point at cache maintenance or another writer, not at a wrong value written by the owner.
Exit status 0 identical (or one file), 1 different.
"""
import argparse
import sys
from pathlib import Path

LINE = 64


def lines_of(data):
    return [data[i:i + LINE] for i in range(0, len(data), LINE)]


def ranges(indexes):
    """Merge consecutive line numbers into (first, last) pairs."""
    merged = []
    for i in indexes:
        if merged and merged[-1][1] == i - 1:
            merged[-1][1] = i
        else:
            merged.append([i, i])
    return merged


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("a")
    parser.add_argument("b", nargs="?")
    parser.add_argument("--base", type=lambda v: int(v, 0), default=0)
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args(argv)
    try:
        first = lines_of(Path(args.a).read_bytes())
        second = lines_of(Path(args.b).read_bytes()) if args.b else None
    except OSError as exc:
        print(f"memdiff: {exc}", file=sys.stderr)
        return 2
    if second is None:
        zero = [i for i, line in enumerate(first) if not any(line)]
        print(f"{len(first)} lines, {len(zero)} all zero")
        for lo, hi in ranges(zero)[:args.limit]:
            print(f"  zero {args.base + lo * LINE:#x}..{args.base + (hi + 1) * LINE - 1:#x}")
        return 0
    if len(first) != len(second):
        print(f"sizes differ: {len(first)} and {len(second)} lines; comparing the common part")
    pairs = list(zip(first, second))
    differing = [i for i, (x, y) in enumerate(pairs) if x != y]
    zeroed = sum(1 for x, y in pairs if any(x) and not any(y))
    filled = sum(1 for x, y in pairs if not any(x) and any(y))
    print(f"{len(differing)} of {len(pairs)} lines differ; zero only in B: {zeroed}; zero only in A: {filled}")
    merged = ranges(differing)
    for lo, hi in merged[:args.limit]:
        print(f"  {args.base + lo * LINE:#x}..{args.base + (hi + 1) * LINE - 1:#x}  A={first[lo][:16].hex()} "
              f"B={second[lo][:16].hex()}")
    if len(merged) > args.limit:
        print(f"  ... {len(merged) - args.limit} more range(s)")
    return 1 if differing or len(first) != len(second) else 0


if __name__ == "__main__":
    sys.exit(main())
