#!/usr/bin/env python3
"""Read physical memory ON THE BOARD through /dev/mem (read only). Copy it over and run it there.

  target-mem.py dump OUTDIR NAME:ADDR:SIZE ...          save regions to NAME.bin with a manifest
  target-mem.py watch SECONDS INTERVAL NAME:ADDR:SIZE ... print a line whenever a region changes
  target-mem.py walk TABLE_BASE VA ...                  walk 4 KB-granule translation tables (A72, C7x)

ADDR, SIZE, TABLE_BASE and VA are numbers such as 0x88000000 or 64K. Take addresses from the memory
map header, the device tree, /proc/iomem or the firmware symbols; never guess them. Addresses below
DDR (0x80000000) are peripherals: reading one whose module is not powered or clocked can hang the whole
board, so they need --allow-mmio and a check with 'k3conf show device' first. Python 3 only.
"""
import argparse
import hashlib
import mmap
import os
import struct
import sys
import time

DDR_START = 0x80000000
PAGE = mmap.PAGESIZE
LINE = 64


def number(text):
    text = text.strip().lower()
    scale = {"k": 1 << 10, "m": 1 << 20, "g": 1 << 30}.get(text[-1:], 1)
    return int(text[:-1] if scale > 1 else text, 0) * scale


def region(text):
    try:
        name, addr, size = text.split(":")
        addr, size = number(addr), number(size)
    except ValueError:
        raise SystemExit(f"target-mem: a region is NAME:ADDR:SIZE, not {text!r}") from None
    if not name.replace("_", "").replace("-", "").isalnum() or size <= 0 or size > 256 << 20:
        raise SystemExit(f"target-mem: bad region {text!r} (plain name, size up to 256M)")
    return name, addr, size


class Memory:
    def __init__(self, path, allow_mmio):
        self.allow_mmio = allow_mmio
        try:
            self.fd = os.open(path, os.O_RDONLY | getattr(os, "O_SYNC", 0))
        except OSError as exc:
            raise SystemExit(f"target-mem: cannot open {path}: {exc.strerror} (run as root on the board)") from exc

    def read(self, addr, size):
        if addr < DDR_START and not self.allow_mmio:
            raise SystemExit(f"target-mem: {addr:#x} is not DDR; pass --allow-mmio only after checking the module "
                             "is powered and clocked")
        base = addr - addr % PAGE
        length = (addr - base + size + PAGE - 1) // PAGE * PAGE
        try:
            with mmap.mmap(self.fd, length, mmap.MAP_SHARED, mmap.PROT_READ, offset=base) as view:
                return view[addr - base:addr - base + size]
        except (OSError, ValueError) as exc:
            raise SystemExit(f"target-mem: cannot map {addr:#x}: {exc} (CONFIG_STRICT_DEVMEM blocks some ranges)") \
                from exc


def uptime():
    try:
        with open("/proc/uptime", encoding="ascii") as handle:
            return float(handle.read().split()[0])
    except OSError:
        return time.monotonic()


def zero_lines(data):
    return sum(1 for i in range(0, len(data), LINE) if not any(data[i:i + LINE]))


def dump(memory, args):
    os.makedirs(args.outdir, exist_ok=True)
    rows = []
    for name, addr, size in map(region, args.regions):
        data = memory.read(addr, size)
        with open(os.path.join(args.outdir, f"{name}.bin"), "wb") as handle:
            handle.write(data)
        rows.append(f"uptime={uptime():.1f} {name} addr={addr:#x} size={size:#x} "
                    f"sha256={hashlib.sha256(data).hexdigest()} zero_lines={zero_lines(data)}")
        print(rows[-1])
    with open(os.path.join(args.outdir, "manifest.txt"), "a", encoding="ascii") as handle:
        handle.write("\n".join(rows) + "\n")


def watch(memory, args):
    regions = list(map(region, args.regions))
    seen, end = {}, time.monotonic() + args.seconds
    while True:
        for name, addr, size in regions:
            data = memory.read(addr, size)
            digest = hashlib.sha256(data).hexdigest()[:16]
            if seen.get(name) != digest:
                what = "first" if name not in seen else "CHANGED"
                print(f"up={uptime():.2f} {name} {what} sha256={digest} zero_lines={zero_lines(data)}", flush=True)
                seen[name] = digest
        if time.monotonic() >= end:
            return
        time.sleep(args.interval)


def walk(memory, args):
    """Long-descriptor format, 4 KB granule, 48-bit addresses: levels 0 to 3."""
    for va in map(number, args.va):
        print(f"VA {va:#x}")
        table = number(args.table_base)
        for level, shift in enumerate((39, 30, 21, 12)):
            entry = table + ((va >> shift) & 0x1FF) * 8
            desc = struct.unpack("<Q", memory.read(entry, 8))[0]
            print(f"  L{level}[{(va >> shift) & 0x1FF:3d}] @ {entry:#x} = {desc:#018x}")
            if desc & 3 == 3 and level < 3:
                table = desc & 0x0000FFFFFFFFF000
                continue
            if (desc & 3 == 1 and level in (1, 2)) or (desc & 3 == 3 and level == 3):
                pa = (desc & 0x0000FFFFFFFFF000 & ~((1 << shift) - 1)) | (va & ((1 << shift) - 1))
                print(f"  -> {'page' if level == 3 else 'block'} PA {pa:#x} attr_index={desc >> 2 & 7} "
                      f"AP={desc >> 6 & 3} SH={desc >> 8 & 3} AF={desc >> 10 & 1} PXN={desc >> 53 & 1}")
            else:
                print("  -> INVALID: an access here faults")
            break


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--mem", default="/dev/mem", help="file to read instead of /dev/mem")
    parser.add_argument("--allow-mmio", action="store_true")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("dump")
    p.add_argument("outdir")
    p.add_argument("regions", nargs="+")
    p.set_defaults(func=dump)
    p = sub.add_parser("watch")
    p.add_argument("seconds", type=float)
    p.add_argument("interval", type=float)
    p.add_argument("regions", nargs="+")
    p.set_defaults(func=watch)
    p = sub.add_parser("walk")
    p.add_argument("table_base")
    p.add_argument("va", nargs="+")
    p.set_defaults(func=walk)
    args = parser.parse_args(argv)
    args.func(Memory(args.mem, args.allow_mmio), args)


if __name__ == "__main__":
    sys.exit(main())
