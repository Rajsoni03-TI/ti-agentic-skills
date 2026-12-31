#!/usr/bin/env python3
"""Read-only check that a block device is a safe target for the Jacinto SD card steps.

  sd-check.py DEVICE [--for format|install] [--layout linux|qnx] [--boot-mount PATH]
              [--root-mount PATH] [--qnxfs-mount PATH]

  --for format   (default) before mk-linux-card.sh erases the device
  --for install  before install_to_sd_card.sh and 'make linux_fs_install_sd' write to the
                 mounted partitions; checks the labels, file systems and mount points
  --layout linux (default) two partitions, 'boot' (vfat) and 'root' (ext4), made by mk-linux-card.sh
  --layout qnx   three partitions, 'boot' (vfat), 'rootfs' (ext4) and 'qnxfs' (vfat), made by
                 mk-qnx-card.sh and mounted at /media/$USER/{boot,rootfs,qnxfs}

DEVICE is a whole disk such as /dev/sdb or /dev/mmcblk0, or a /dev/disk/by-id path that
resolves to one. Partitions are rejected. The script only runs lsblk; it never writes,
mounts or unmounts. A pass is not consent: the user still has to confirm the device.

Exit codes: 0 no failures, 1 at least one failure, 2 bad usage.
"""
import argparse
import getpass
import json
import os
import re
import stat
import subprocess
import sys

GIB = 1024 ** 3
MIN_BYTES = 8 * GIB          # this tool's own floor, not a TI figure
RECOMMENDED_BYTES = 32 * GIB  # vision apps docs: "at least 32GB SD card recommended"
LARGE_BYTES = 256 * GIB
DEVICE_RE = re.compile(r"^/dev/(sd[a-z]{1,2}|mmcblk[0-9]{1,2})$")
SYSTEM_MOUNTS = {"/", "/boot", "/home", "/usr", "/var", "/opt", "/srv", "/etc", "/snap"}
AUTOMOUNT_PREFIXES = ("/media/", "/run/media/")
LSBLK_COLUMNS = "NAME,PATH,TYPE,SIZE,RO,RM,HOTPLUG,TRAN,MODEL,FSTYPE,LABEL,MOUNTPOINTS,MOUNTPOINT"


def as_bool(value):
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in ("1", "true", "yes")


def as_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def mounts_of(node):
    """Mount points of one lsblk node; handles old (mountpoint) and new (mountpoints) lsblk."""
    points = node.get("mountpoints")
    if points is None:
        points = [node.get("mountpoint")]
    return [p for p in points if p]


def walk(node):
    yield node
    for child in node.get("children") or []:
        yield from walk(child)


def human(size):
    return f"{size / GIB:.1f} GiB"


def evaluate(disk, mode, boot_mount, root_mount, layout="linux", qnxfs_mount=None):
    """Return a list of (level, message) for one lsblk disk node. Pure: no I/O."""
    out = []

    def add(level, msg):
        out.append((level, msg))

    name = disk.get("path") or "/dev/" + str(disk.get("name"))
    nodes = list(walk(disk))
    descendants = nodes[1:]

    if disk.get("type") != "disk":
        add("FAIL", f"{name} is type '{disk.get('type')}', not a whole disk")
        return out

    size = as_int(disk.get("size"))
    if size <= 0:
        add("FAIL", "size is 0: a card reader with no card inserted shows up as a 0-byte disk")
    elif size < MIN_BYTES:
        add("FAIL", f"size {human(size)} is below the {human(MIN_BYTES)} minimum this check allows")
    elif size < RECOMMENDED_BYTES:
        add("warn", f"size {human(size)} is below the 32 GiB the vision apps docs recommend")
    else:
        add("ok", f"size {human(size)}")
    if size > LARGE_BYTES:
        add("warn", f"size {human(size)} is unusually large for an SD card; confirm it is the card")

    if as_bool(disk.get("ro")):
        add("FAIL", "device is read-only: check the lock switch on the SD card or its adapter")

    tran = (disk.get("tran") or "").lower()
    removable = as_bool(disk.get("rm")) or as_bool(disk.get("hotplug")) or tran == "usb"
    is_mmc = str(disk.get("name", "")).startswith("mmcblk")
    if removable:
        add("ok", f"removable or hot-plug (transport: {tran or 'unknown'})")
    elif is_mmc:
        add("warn", "built-in card slot or eMMC: the kernel does not flag it removable, so this "
                    "cannot be confirmed. Confirm the model and size with the user")
    else:
        add("FAIL", f"not removable (transport: {tran or 'unknown'}): this looks like an internal disk")

    mounts = {}
    for n in descendants:
        for m in mounts_of(n):
            mounts[m] = n.get("path") or n.get("name")
    for m in mounts_of(disk):
        mounts[m] = name

    system = sorted(m for m in mounts if m in SYSTEM_MOUNTS)
    if system:
        add("FAIL", "holds the running system: mounted at " + ", ".join(system))

    expected = set()
    if mode == "install":
        expected = {os.path.normpath(boot_mount), os.path.normpath(root_mount)}
        if layout == "qnx":
            expected.add(os.path.normpath(qnxfs_mount))
    for m, dev in sorted(mounts.items()):
        if m in SYSTEM_MOUNTS:
            continue
        if mode == "install" and os.path.normpath(m) in expected:
            continue
        if m.startswith(AUTOMOUNT_PREFIXES):
            if mode == "format":
                add("FAIL", f"{dev} is mounted at {m}: unmount it first (mk-linux-card.sh refuses a mounted card)")
            else:
                add("FAIL", f"{dev} is mounted at {m}, which is not one of the expected mount points")
        else:
            add("FAIL", f"{dev} is mounted at {m}, which is not an SD card location: this looks like a data drive")

    parts = [n for n in descendants if n.get("type") == "part"]
    if parts:
        listing = ", ".join(
            f"{n.get('name')} {n.get('fstype') or 'no-fs'} '{n.get('label') or ''}'" for n in parts)
        add("info", f"currently holds: {listing}")
    elif size > 0:
        add("info", "currently holds no partitions")

    if mode == "format":
        if parts:
            add("warn", "everything on this device will be destroyed; make sure the user recognises "
                        "the partition labels above")
    else:
        script = "mk-qnx-card.sh" if layout == "qnx" else "mk-linux-card.sh"
        need = 3 if layout == "qnx" else 2
        if len(parts) < need:
            add("FAIL", f"found {len(parts)} partition(s); install needs the {need} partitions "
                        f"that {script} creates")
        else:
            want = ((parts[0], "vfat", "boot", boot_mount),)
            if layout == "qnx":
                want += ((parts[1], "ext4", "rootfs", root_mount), (parts[2], "vfat", "qnxfs", qnxfs_mount))
            else:
                want += ((parts[1], "ext4", "root", root_mount),)
            for node, fstype, label, mount in want:
                pname = node.get("name")
                problems = []
                if node.get("fstype") != fstype:
                    problems.append(f"file system is '{node.get('fstype')}', expected {fstype}")
                if node.get("label") != label:
                    problems.append(f"label is '{node.get('label')}', expected '{label}'")
                got = [os.path.normpath(m) for m in mounts_of(node)]
                if os.path.normpath(mount) not in got:
                    problems.append(f"not mounted at {mount} (mounted at: {', '.join(got) or 'nowhere'})")
                if problems:
                    add("FAIL", f"{pname}: " + "; ".join(problems))
                else:
                    add("ok", f"{pname} is {fstype} '{label}' mounted at {mount}")
    return out


def run_lsblk(path):
    res = subprocess.run(["lsblk", "-J", "-b", "-o", LSBLK_COLUMNS, path],
                         capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"lsblk failed: {res.stderr.strip() or res.stdout.strip()}")
    devices = json.loads(res.stdout).get("blockdevices") or []
    if not devices:
        raise RuntimeError("lsblk returned no devices")
    return devices[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("device")
    parser.add_argument("--for", dest="mode", choices=("format", "install"), default="format")
    user = os.environ.get("USER") or getpass.getuser()
    parser.add_argument("--boot-mount", default=f"/media/{user}/boot")
    parser.add_argument("--layout", choices=("linux", "qnx"), default="linux")
    parser.add_argument("--root-mount")
    parser.add_argument("--qnxfs-mount", default=f"/media/{user}/qnxfs")
    args = parser.parse_args(argv)
    if args.root_mount is None:
        args.root_mount = f"/media/{user}/" + ("rootfs" if args.layout == "qnx" else "root")

    resolved = os.path.realpath(args.device)
    try:
        mode_bits = os.stat(resolved).st_mode
    except OSError as exc:
        print(f"sd-check: cannot stat {args.device}: {exc.strerror}", file=sys.stderr)
        return 2
    if not stat.S_ISBLK(mode_bits):
        print(f"sd-check: {resolved} is not a block device", file=sys.stderr)
        return 2
    if not DEVICE_RE.match(resolved):
        print(f"sd-check: {resolved} is not a whole SD or USB disk (expected /dev/sdX or "
              "/dev/mmcblkN, not a partition and not NVMe)", file=sys.stderr)
        return 2
    try:
        disk = run_lsblk(resolved)
    except (RuntimeError, ValueError, OSError) as exc:
        print(f"sd-check: {exc}", file=sys.stderr)
        return 2

    note = "" if resolved == args.device else f" (resolved from {args.device})"
    print(f"Device : {resolved}{note}")
    print(f"Model  : {(disk.get('model') or 'unknown').strip()}")
    print(f"Size   : {human(as_int(disk.get('size')))}")
    print(f"Mode   : {args.mode} ({args.layout} layout)")
    print()
    results = evaluate(disk, args.mode, args.boot_mount, args.root_mount, args.layout, args.qnxfs_mount)
    labels = {"ok": "ok      ", "warn": "warning ", "info": "info    ", "FAIL": "FAIL    "}
    for level, msg in results:
        print(f"{labels[level]} {msg}")
    failed = any(level == "FAIL" for level, _ in results)
    print()
    if failed:
        print("RESULT: do not use this device", file=sys.stderr)
        return 1
    print("RESULT: checks passed. This is not consent: ask the user to type the device path "
          f"({resolved}) back before anything writes to it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
