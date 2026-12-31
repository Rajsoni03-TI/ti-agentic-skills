#!/usr/bin/env python3
"""Offline test of serial-ports.py and serial-capture.py using a pty and a fake by-id directory.
Never opens a real serial port. Run: python3 tests/test_serial.py
"""
import os
import pty
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

shared = Path(__file__).resolve().parents[2] / "shared/ti-jacinto-sdk-skills"
ports, capture = shared / "serial-ports.py", shared / "serial-capture.py"
fails = 0


def expect(name, cond):
    global fails
    print(("PASS " if cond else "FAIL ") + name)
    fails += 0 if cond else 1


def run(*cmd):
    res = subprocess.run([sys.executable, *map(str, cmd)], capture_output=True, text=True, check=False)
    return res.returncode, res.stdout, res.stderr


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    by_id = tmp / "by-id"
    by_id.mkdir()
    devs = tmp / "dev"
    devs.mkdir()
    for i in range(4):
        (devs / f"ttyUSB{i + 10}").touch()
        (by_id / f"usb-FTDI_Quad_Converter_ABC123-if0{i}-port0").symlink_to(devs / f"ttyUSB{i + 10}")
    (devs / "ttyACM0").touch()
    (by_id / "usb-Some_Probe_9999-if00").symlink_to(devs / "ttyACM0")

    code, out, _ = run(ports, "--soc", "j784s4", "--by-id-dir", by_id, "--dev-dir", devs)
    expect("lists a four-port group and a single port", code == 0 and "four-port bridge" in out and "1 port(s)" in out)
    expect("j784s4 console is port 0 of the quad", "ttyUSB10" in out and "<- j784s4 Linux/RTOS console (port 0)" in out)
    code, out, _ = run(ports, "--soc", "j722s", "--by-id-dir", by_id, "--dev-dir", devs)
    expect("j722s console is port 2 of the quad", "ttyUSB12" in out and out.index("ttyUSB12") < out.index("(port 2)"))
    expect("the single-port probe is never marked as the console", out.count("console (port") == 1)
    code, out, _ = run(ports, "--soc", "am62x", "--by-id-dir", by_id)
    expect("unsupported SoC exits 2", code == 2)
    code, out, _ = run(ports, "--by-id-dir", tmp / "none")
    expect("no by-id directory is explained", code == 0 and "no USB serial adapter" in out)

    master, slave = pty.openpty()
    slave_name = os.ttyname(slave)
    os.close(slave)  # the capture tool refuses a port someone holds open; the master end keeps the pty alive

    def feed():
        time.sleep(0.4)
        os.write(master, b"U-Boot SPL 2026.01\r\nlogin: ")

    t = threading.Thread(target=feed)
    t.start()
    outfile = tmp / "boot.log"
    code, out, err = run(capture, slave_name, 2, outfile)
    t.join()
    expect("capture reads what the pty printed", code == 0 and b"U-Boot SPL 2026.01" in outfile.read_bytes())
    expect("capture file is private (0600)", (outfile.stat().st_mode & 0o777) == 0o600)
    code, out, err = run(capture, slave_name, 1, outfile)
    expect("capture refuses to overwrite", code == 1 and "exists" in err)
    code, out, err = run(capture, slave_name, 1, tmp / "empty.log")
    expect("silent port gives an empty file and a hint", code == 0 and "nothing was printed" in out)
    code, out, err = run(capture, slave_name, 0, tmp / "x.log")
    expect("SECONDS out of range exits 2", code == 2)
    code, out, err = run(capture, slave_name, 1, tmp / "y.log", "--baud", "12345")
    expect("unsupported baud exits 2", code == 2)
    code, out, err = run(capture, tmp / "nope", 1, tmp / "z.log")
    expect("missing port exits 1", code == 1 and "does not exist" in err)

    held = os.open(slave_name, os.O_RDONLY | os.O_NOCTTY)
    code, out, err = run(capture, slave_name, 1, tmp / "busy.log")
    expect("a port another process has open is refused", code == 1 and "already open" in err)
    code, out, err = run(capture, slave_name, 1, tmp / "busy2.log", "--force-busy")
    expect("--force-busy captures anyway", code == 0)
    os.close(held)
    os.close(master)

print(f"\n{fails} failure(s)")
sys.exit(1 if fails else 0)
