#!/usr/bin/env python3
"""Capture what a serial port prints for a fixed time into a new file. Passive: it never writes to the port.

Usage: serial-capture.py PORT SECONDS OUT_FILE [--baud 115200] [--force-busy]

  PORT        a /dev/serial/by-id path or /dev/ttyUSBn or /dev/ttyACMn
  SECONDS     1 to 600
  OUT_FILE    must not exist; written with mode 0600
  --baud      default 115200 (the EVM console setting: 8 data bits, no parity, 1 stop bit)
  --force-busy capture even if another process on this host has the port open

Opens the port read-only with raw 8N1 settings, reads until the time is up, and writes the bytes to
OUT_FILE. Opening a USB-UART port can toggle its modem-control lines (DTR and RTS) on some adapters;
whether that matters depends on the board wiring, so tell the user before the first capture on a board
that is running something they care about. Nothing is sent to the board, so this cannot type into a
console or a boot prompt.

Exit codes: 0 captured (even if 0 bytes), 1 could not capture, 2 bad usage.
"""
import argparse
import os
import select
import sys
import termios
import time
from pathlib import Path

BAUDS = {9600: termios.B9600, 19200: termios.B19200, 38400: termios.B38400, 57600: termios.B57600,
         115200: termios.B115200, 230400: termios.B230400, 460800: termios.B460800, 921600: termios.B921600}


def holders_of(real):
    pids = []
    for pid_dir in Path("/proc").iterdir():
        if not pid_dir.name.isdigit():
            continue
        try:
            for fd in (pid_dir / "fd").iterdir():
                if os.readlink(fd) == real:
                    pids.append(pid_dir.name)
                    break
        except OSError:
            continue
    return pids


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("port")
    parser.add_argument("seconds", type=int)
    parser.add_argument("out_file")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--force-busy", action="store_true")
    args = parser.parse_args()

    if not 1 <= args.seconds <= 600:
        print("serial-capture: SECONDS must be 1 to 600", file=sys.stderr)
        return 2
    if args.baud not in BAUDS:
        print(f"serial-capture: unsupported baud {args.baud}; choose one of {sorted(BAUDS)}", file=sys.stderr)
        return 2
    out = Path(args.out_file)
    if out.exists():
        print(f"serial-capture: {out} exists; choose a new file", file=sys.stderr)
        return 1
    real = os.path.realpath(args.port)
    if not os.path.exists(real):
        print(f"serial-capture: {args.port} does not exist", file=sys.stderr)
        return 1
    busy = holders_of(real)
    if busy and not args.force_busy:
        print(f"serial-capture: {real} is already open by pid {', '.join(busy)}; "
              "close that program or pass --force-busy", file=sys.stderr)
        return 1

    try:
        fd = os.open(real, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
    except OSError as exc:
        print(f"serial-capture: cannot open {real}: {exc.strerror}", file=sys.stderr)
        return 1
    try:
        try:
            attrs = termios.tcgetattr(fd)
            attrs[0] = 0
            attrs[1] = 0
            attrs[2] = (attrs[2] & ~(termios.CSIZE | termios.PARENB | termios.CSTOPB)) | termios.CS8 | termios.CLOCAL | termios.CREAD
            attrs[3] = 0
            attrs[4] = attrs[5] = BAUDS[args.baud]
            termios.tcsetattr(fd, termios.TCSANOW, attrs)
        except termios.error:
            pass  # a pty or other non-UART device: read it as it is
        data = bytearray()
        end = time.monotonic() + args.seconds
        while True:
            left = end - time.monotonic()
            if left <= 0:
                break
            ready, _, _ = select.select([fd], [], [], min(left, 0.5))
            if ready:
                try:
                    chunk = os.read(fd, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                data += chunk
    finally:
        os.close(fd)

    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    with os.fdopen(os.open(out, flags, 0o600), "wb") as handle:
        handle.write(bytes(data))
    print(f"captured {len(data)} byte(s) from {real} in {args.seconds} s to {out}")
    if not data:
        print("nothing was printed: check the cable, the boot-mode switches, the port number and that the "
              "board is powered; the console may only print during boot")
    return 0


if __name__ == "__main__":
    sys.exit(main())
