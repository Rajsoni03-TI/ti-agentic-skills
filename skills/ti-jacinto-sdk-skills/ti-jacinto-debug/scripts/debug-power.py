#!/usr/bin/env python3
"""Switch the board's power through the relay in environment.md, and record it.

  debug-power.py ISSUE EXP status
  debug-power.py ISSUE EXP on | off
  debug-power.py ISSUE EXP cycle [--capture] [--until REGEX] [--seconds N] [--stop-autoboot] [--no-sync]

on, off and cycle need permissions.power_cycle: true. A cycle first tries 'sync' over SSH (skip with
--no-sync), switches off, waits relay.off_seconds, and switches on. With --capture the UART is recorded
from before power on into evidence/target_logs_NNN.txt until --until matches or --seconds pass
(default relay.boot_wait_seconds). --stop-autoboot types spaces on the UART until a U-Boot prompt
appears. Capture and evidence from a failed boot should be taken BEFORE cycling again.
"""
import argparse
import re
import sys
import time

from debug_common import (EXIT_REFUSED, DebugError, add_command_row, experiment_dir, issue_dir, load_settings,
                          log_for, need_permission)
from debug_relay import Relay, cut_power
from debug_remote import UartRecorder

UBOOT_PROMPT = r"(^|\n)=> $"


def cycle(args, exp, settings, relay):
    boot_wait = args.seconds or settings.get("relay", {}).get("boot_wait_seconds") or 120
    until = re.compile(args.until or (UBOOT_PROMPT if args.stop_autoboot else r"(?!x)x"))
    log, recorder = None, None
    if args.capture or args.stop_autoboot or args.until:
        log = log_for(exp, "target")
        recorder = UartRecorder(settings, log, 10 ** 6, until, b" " if args.stop_autoboot else b"")
    started = time.monotonic()
    powered = True
    try:
        cut_power(relay, settings, sync=not args.no_sync)
        powered = False
        relay.switch(True)
        powered = True
        on_at = time.monotonic()
        if recorder:
            while time.monotonic() - on_at < boot_wait and recorder.thread.is_alive():
                time.sleep(0.2)
    finally:
        if recorder:
            recorder.stop()
        if not powered:
            print("debug-power: the board is left OFF; check it before switching on", file=sys.stderr)
    wanted = bool(args.until or args.stop_autoboot)
    note = f"off then on; {time.monotonic() - on_at:.0f} s watched"
    if wanted:
        note = f"matched after {recorder.taken:.1f} s of capture" if recorder.match else \
            f"NOT matched within {boot_wait} s of power on"
    code = 0 if not wanted or recorder.match else 1
    add_command_row(exp, "relay", "power", "cycle", code, time.monotonic() - started, log.name if log else "",
                    args.label or note)
    print(f"power cycled; {note}")
    if log:
        print(f"captured {recorder.total} byte(s) to {log}")
    return code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("issue")
    parser.add_argument("experiment")
    parser.add_argument("action", choices=("status", "on", "off", "cycle"))
    parser.add_argument("--capture", action="store_true")
    parser.add_argument("--until")
    parser.add_argument("--seconds", type=int)
    parser.add_argument("--stop-autoboot", action="store_true")
    parser.add_argument("--no-sync", action="store_true")
    parser.add_argument("--label", default="")
    args = parser.parse_args(argv)
    try:
        issue = issue_dir(args.issue)
        exp = experiment_dir(issue, args.experiment)
        settings = load_settings(issue)
        relay = Relay(settings)
        if args.action != "status":
            try:
                need_permission(settings, "power_cycle", f"switching the power ({args.action})")
            except DebugError as exc:
                add_command_row(exp, "relay", "refused", args.action, EXIT_REFUSED, 0, "", str(exc))
                print(f"debug-power: refused: {exc}", file=sys.stderr)
                return EXIT_REFUSED
        if args.action == "cycle":
            return cycle(args, exp, settings, relay)
        start = time.monotonic()
        if args.action == "status":
            result = relay.status()
        else:
            relay.switch(args.action == "on")
            result = f"switched {args.action}"
        add_command_row(exp, "relay", "read" if args.action == "status" else "power", args.action, 0,
                        time.monotonic() - start, "", args.label or result[:80])
        print(result)
        return 0
    except (DebugError, OSError, re.error) as exc:
        print(f"debug-power: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
