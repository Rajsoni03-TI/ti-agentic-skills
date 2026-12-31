#!/usr/bin/env python3
"""List host serial ports and group them the way a Jacinto EVM presents them. Read-only.

Usage: serial-ports.py [--soc SOC] [--by-id-dir DIR] [--dev-dir DIR]

An EVM's USB-UART bridge shows up as four ports with the same USB serial number and interface numbers
00 to 03. This groups /dev/serial/by-id entries by that serial number, orders each group by interface
number (that order is "port 0 to 3" in the EVM docs, whatever /dev/ttyUSBn the kernel assigned), and
for each port says whether you can open it and whether another process already has it open.

With --soc it marks which port of a four-port group is the Linux and RTOS A-core console for that SoC
(from the EVM setup pages: port 2 for j722s, port 0 for the others).

It never opens a port, so it cannot disturb a running console. 'in use' comes from /proc/*/fd and only
covers processes this user may inspect; a port held by another user's process can show as free.

Exit codes: 0 listed, 2 bad usage.
"""
import argparse
import grp
import os
import re
import sys
from pathlib import Path

SOCS = ("j721e", "j721s2", "j722s", "j742s2", "j784s4")
CONSOLE_PORT = {"j721e": 0, "j721s2": 0, "j722s": 2, "j742s2": 0, "j784s4": 0}
ENTRY_RE = re.compile(r"^usb-(?P<name>.+)_(?P<serial>[^_]+)-if(?P<iface>\d{2})(?:-port(?P<port>\d+))?$")


def holders(dev_dir):
    """Map real device path to the pids that have it open (only what this user can read)."""
    held = {}
    proc = Path("/proc")
    for pid_dir in proc.iterdir():
        if not pid_dir.name.isdigit():
            continue
        fd_dir = pid_dir / "fd"
        try:
            entries = list(fd_dir.iterdir())
        except OSError:
            continue
        for entry in entries:
            try:
                target = os.readlink(entry)
            except OSError:
                continue
            if target.startswith(str(dev_dir)):
                held.setdefault(target, set()).add(pid_dir.name)
    return held


def comm_of(pid):
    try:
        return (Path("/proc") / pid / "comm").read_text().strip()
    except OSError:
        return "?"


def collect(by_id, dev_dir):
    groups = {}
    for entry in sorted(by_id.iterdir()):
        match = ENTRY_RE.match(entry.name)
        if not match:
            groups.setdefault(("other", entry.name), []).append((99, entry, entry.name))
            continue
        key = (match.group("name"), match.group("serial"))
        groups.setdefault(key, []).append((int(match.group("iface")), entry, entry.name))
    return groups


def access_text(dev):
    if os.access(dev, os.R_OK | os.W_OK):
        return "read/write ok"
    if dev.exists():
        return "no permission (join the 'dialout' group or check udev rules)"
    return "device node missing"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--soc")
    parser.add_argument("--by-id-dir", default="/dev/serial/by-id")
    parser.add_argument("--dev-dir", default="/dev")
    args = parser.parse_args()
    if args.soc and args.soc not in SOCS:
        print(f"serial-ports: unsupported SOC '{args.soc}'; choose one of: {' '.join(SOCS)}", file=sys.stderr)
        return 2

    by_id = Path(args.by_id_dir)
    dev_dir = Path(args.dev_dir)
    if not by_id.is_dir():
        print(f"No {by_id}: no USB serial adapter is plugged in, or udev has not created it.")
        print("Check the USB cable to the EVM's main UART connector and run 'lsusb'.")
        return 0

    held = holders(dev_dir)
    groups = collect(by_id, dev_dir)
    if not groups:
        print(f"{by_id} is empty: no USB serial adapter found.")
        return 0

    me = os.environ.get("USER", "")
    try:
        dialout_gid = grp.getgrnam("dialout").gr_gid
        in_dialout = dialout_gid in os.getgroups() or dialout_gid == os.getgid()
    except KeyError:
        in_dialout = None
    print(f"Serial adapters under {by_id}: {len(groups)} group(s)")
    print(f"dialout membership for {me or 'this user'} (this process): " + {True: "yes", False: "no", None: "no dialout group on this host"}[in_dialout])
    print()

    console_idx = CONSOLE_PORT.get(args.soc) if args.soc else None
    for (name, serial), items in sorted(groups.items()):
        ports = sorted(items, key=lambda t: t[0])
        quad = len(ports) == 4 and [t[0] for t in ports] == [0, 1, 2, 3]
        label = "four-port bridge (fits an EVM main UART)" if quad else f"{len(ports)} port(s)"
        print(f"{name} serial {serial}: {label}")
        for idx, (iface, entry, ename) in enumerate(ports):
            real = Path(os.path.realpath(entry))
            pids = held.get(str(real), set())
            use = "in use by " + ", ".join(sorted(f"{comm_of(p)}[{p}]" for p in pids)) if pids else "free"
            mark = ""
            if quad and console_idx is not None and idx == console_idx:
                mark = f"  <- {args.soc} Linux/RTOS console (port {idx})"
            print(f"  port {idx} (if{iface:02d})  {real}  {access_text(real)}; {use}{mark}")
            print(f"           {entry}")
        print()
    if args.soc and console_idx is not None:
        print(f"Port numbering is the interface order above, not the /dev/ttyUSBn number. "
              f"For {args.soc} the A-core console is port {console_idx} of the four.")
    print("Settings for the EVM console: 115200 baud, 8 data bits, no parity, 1 stop bit.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
