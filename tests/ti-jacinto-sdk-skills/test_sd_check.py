#!/usr/bin/env python3
"""Offline test of sd-check.py's evaluate() on fake lsblk nodes. Never touches a block device.
Run: python3 tests/test_sd_check.py
"""
import importlib.util
import sys
from pathlib import Path

path = Path(__file__).resolve().parents[2] / "shared/ti-jacinto-sdk-skills/sd-check.py"
spec = importlib.util.spec_from_file_location("sd_check", path)
sd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sd)

GIB = 1024 ** 3
fails = 0


def expect(name, cond):
    global fails
    print(("PASS " if cond else "FAIL ") + name)
    fails += 0 if cond else 1


def part(name, fstype, label, mount=None):
    return {"name": name, "path": "/dev/" + name, "type": "part", "fstype": fstype, "label": label,
            "mountpoints": [mount] if mount else [None]}


def disk(parts, size=32 * GIB, ro=False):
    return {"name": "sdz", "path": "/dev/sdz", "type": "disk", "size": size, "ro": ro, "rm": True,
            "hotplug": True, "tran": "usb", "children": parts}


def fails_of(result):
    return [m for lvl, m in result if lvl == "FAIL"]


linux_ok = disk([part("sdz1", "vfat", "boot", "/media/u/boot"), part("sdz2", "ext4", "root", "/media/u/root")])
r = sd.evaluate(linux_ok, "install", "/media/u/boot", "/media/u/root")
expect("linux layout, correct card passes", not fails_of(r))

r = sd.evaluate(linux_ok, "install", "/media/u/boot", "/media/u/rootfs", "qnx", "/media/u/qnxfs")
expect("linux card is rejected for a qnx install", any("3 partitions" in m for m in fails_of(r)))

qnx_ok = disk([part("sdz1", "vfat", "boot", "/media/u/boot"), part("sdz2", "ext4", "rootfs", "/media/u/rootfs"),
               part("sdz3", "vfat", "qnxfs", "/media/u/qnxfs")])
r = sd.evaluate(qnx_ok, "install", "/media/u/boot", "/media/u/rootfs", "qnx", "/media/u/qnxfs")
expect("qnx layout, correct card passes", not fails_of(r))
expect("qnx layout reports all three partitions ok", sum(1 for lvl, _ in r if lvl == "ok" and "mounted at" in _) == 3)

r = sd.evaluate(qnx_ok, "install", "/media/u/boot", "/media/u/root", "qnx", "/media/u/qnxfs")
expect("qnx card mounted at the wrong root path fails", any("sdz2" in m and "not mounted at" in m for m in fails_of(r)))

bad_label = disk([part("sdz1", "vfat", "boot", "/media/u/boot"), part("sdz2", "ext4", "root", "/media/u/rootfs"),
                  part("sdz3", "vfat", "qnxfs", "/media/u/qnxfs")])
r = sd.evaluate(bad_label, "install", "/media/u/boot", "/media/u/rootfs", "qnx", "/media/u/qnxfs")
expect("qnx card with a linux 'root' label fails", any("label is 'root', expected 'rootfs'" in m for m in fails_of(r)))

r = sd.evaluate(qnx_ok, "install", "/media/u/boot", "/media/u/root")
expect("qnx card with the linux layout: third mount is flagged as unexpected",
       any("sdz3" in m or "/media/u/qnxfs" in m for m in fails_of(r)))

r = sd.evaluate(qnx_ok, "format", "/media/u/boot", "/media/u/rootfs", "qnx", "/media/u/qnxfs")
expect("format mode still refuses a mounted card", any("unmount it first" in m for m in fails_of(r)))

sysmount = disk([part("sdz1", "vfat", "boot", "/boot")])
r = sd.evaluate(sysmount, "format", "/media/u/boot", "/media/u/root")
expect("a disk holding /boot is refused", any("holds the running system" in m for m in fails_of(r)))

r = sd.evaluate(disk([], size=0), "format", "/media/u/boot", "/media/u/root")
expect("0-byte reader is refused", any("size is 0" in m for m in fails_of(r)))
r = sd.evaluate(disk([], ro=True), "format", "/media/u/boot", "/media/u/root")
expect("read-only device is refused", any("read-only" in m for m in fails_of(r)))
internal = disk([])
internal.update({"rm": False, "hotplug": False, "tran": "sata"})
r = sd.evaluate(internal, "format", "/media/u/boot", "/media/u/root")
expect("internal SATA disk is refused", any("internal disk" in m for m in fails_of(r)))

print(f"\n{fails} failure(s)")
sys.exit(1 if fails else 0)
