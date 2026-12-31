#!/usr/bin/env python3
"""Record the board's UART, or type one line on it, and record that.

  debug-uart.py ISSUE EXP capture --seconds N [--until REGEX]        read only
  debug-uart.py ISSUE EXP send "LINE" [--seconds N] [--until REGEX] [--prompt linux|uboot]
  debug-uart.py ISSUE EXP send --login USER | --ctrl-c

A line that changes the board needs permissions.target_write: true, the same as over SSH; at a U-Boot
prompt only inspection commands (printenv, md, bdinfo ...) are read-only. --prompt says what the console
shows (default uart.prompt_kind). --login types a user name at a 'login:' prompt (no password is sent).
"""
import argparse
import re
import sys
import time

from debug_common import (EXIT_REFUSED, DebugError, Uart, add_command_row, capture_uart, classify_target,
                          classify_uboot, experiment_dir, issue_dir, load_settings, log_for, need_permission)
from debug_remote import tail_lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("issue")
    parser.add_argument("experiment")
    parser.add_argument("action", choices=("capture", "send"))
    parser.add_argument("line", nargs="?")
    parser.add_argument("--seconds", type=int)
    parser.add_argument("--until")
    parser.add_argument("--prompt", choices=("linux", "uboot"))
    parser.add_argument("--login")
    parser.add_argument("--ctrl-c", action="store_true")
    parser.add_argument("--capture-into", type=int, help="append to target_logs_NNN.txt")
    parser.add_argument("--label", default="")
    parser.add_argument("--tail", type=int, default=80)
    args = parser.parse_args(argv)
    try:
        issue = issue_dir(args.issue)
        exp = experiment_dir(issue, args.experiment)
        settings = load_settings(issue)
        uart = settings.get("uart", {})
        until = re.compile(args.until) if args.until else None
        sending = args.action == "send"
        data, shown = b"", "capture"
        if sending:
            if args.login:
                if not re.fullmatch(r"[a-z_][a-z0-9_-]*", args.login):
                    raise DebugError("--login takes a user name")
                data, shown, klass, reason = args.login.encode() + b"\n", f"login {args.login}", "uart", ""
            elif args.ctrl_c:
                data, shown, klass, reason = b"\x03", "ctrl-c", "write", "interrupts what is running on the console"
            elif args.line is None:
                raise DebugError("send needs a line (\"\" just presses Enter)")
            else:
                if "\n" in args.line or "\r" in args.line:
                    raise DebugError("send one line at a time")
                uboot = (args.prompt or uart.get("prompt_kind") or "linux") == "uboot"
                klass, reason = (classify_uboot if uboot else classify_target)(args.line)
                data, shown = args.line.encode() + b"\n", args.line
            if klass in ("write", "blocked"):
                try:
                    if klass == "blocked":
                        raise DebugError(reason)
                    need_permission(settings, "target_write", f"typing this on the console ({reason})")
                except DebugError as exc:
                    add_command_row(exp, "uart", "refused", shown, EXIT_REFUSED, 0, "", str(exc))
                    print(f"debug-uart: refused: {exc}", file=sys.stderr)
                    return EXIT_REFUSED
        elif not args.seconds:
            raise DebugError("capture needs --seconds")
        seconds = args.seconds or 5
        start = time.monotonic()
        with Uart(uart.get("port"), uart.get("baud") or 115200, write=sending) as port:
            log = log_for(exp, "target", args.capture_into)
            before = log.stat().st_size
            with open(log, "a", encoding="utf-8", errors="replace") as sink:
                sink.write(f"### uart {shown}\n")
                if sending:
                    port.write(data)
                total, match, _ = capture_uart(port, seconds, sink, until)
        note = args.label or ("" if not until else "matched" if match else "NOT matched")
        code = 0 if not until or match else 1
        add_command_row(exp, "uart", "uart", shown, code, time.monotonic() - start, log.name, note)
        with open(log, encoding="utf-8", errors="replace") as handle:
            handle.seek(before)
            print(tail_lines(handle.read(), args.tail))
        print(f"[{total} byte(s), log: {log}]")
        if not total:
            print("nothing received: check power, cable, boot switches and the port number")
        return code
    except (DebugError, OSError, re.error) as exc:
        print(f"debug-uart: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
