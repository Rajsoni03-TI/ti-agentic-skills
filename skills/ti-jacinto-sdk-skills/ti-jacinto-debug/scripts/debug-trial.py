#!/usr/bin/env python3
"""Repeat one scenario many times and judge each run: reset the board, run the workload, watch, collect.

  debug-trial.py ISSUE EXP SPEC.yaml --runs N [--baseline-rate R] [--continue-after-fail]

SPEC is a copy of assets/templates/trial.yaml. Each run records the UART (when uart.port is set), resets
the board, waits for a fresh boot (uptime shorter than the time since the reset), starts the workload
detached so it survives SSH, and polls for the pass or fail text. Verdicts are PASS, FAIL or
INCONCLUSIVE (the harness could not tell; never counted as a pass). After a FAIL the on-fail commands
run first and the trial STOPS with the board untouched, unless --continue-after-fail.

Needs permissions.target_write, plus power_cycle for boot.method: relay. Results go to the experiment's
evidence/ (logs, test_report.md) and commands.md. --baseline-rate is the failure rate before the change,
such as 0.3; the report then says how likely this many passes would be with no change at all.
"""
import argparse
import math
import re
import shlex
import sys
import time
from pathlib import Path

from debug_common import (DebugError, add_command_row, classify_target, experiment_dir, issue_dir, load_settings,
                          need_permission, new_log, now, parse_block)
from debug_relay import Relay, cut_power, max_cycles
from debug_remote import UartRecorder, check_remote_path, login, run_logged, scp_argv, ssh_argv, ssh_quiet

REMOTE = "/tmp/jdebug"
LOST_LIMIT = 3


def read_spec(path):
    spec = parse_block(Path(path).read_text())
    spec = {k: v if isinstance(v, dict) else {} for k, v in spec.items()}
    boot, work, verdict = (spec.setdefault(k, {}) for k in ("boot", "workload", "verdict"))
    spec.setdefault("files", {})
    if (boot.get("method") or "relay") not in ("relay", "reboot", "none"):
        raise DebugError("boot.method must be relay, reboot or none")
    if (verdict.get("on_timeout") or "inconclusive") not in ("inconclusive", "fail"):
        raise DebugError("verdict.on_timeout must be inconclusive or fail")
    if not verdict.get("pass_regex") and not verdict.get("fail_regex"):
        raise DebugError("give verdict.pass_regex, verdict.fail_regex or both; without them no run can be judged")
    if not work.get("start") and not verdict.get("pass_regex"):
        raise DebugError("a boot-only trial (no workload.start) needs verdict.pass_regex, for example 'login:'")
    return spec


def batch(spec_dir, name):
    if not name:
        return []
    lines = (spec_dir / str(name)).read_text().splitlines()
    return [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]


class Trial:
    def __init__(self, args):
        self.args = args
        issue = issue_dir(args.issue)
        self.exp = experiment_dir(issue, args.experiment)
        self.evidence = self.exp / "evidence"
        self.settings = load_settings(issue)
        self.spec_dir = Path(args.spec).resolve().parent
        self.spec = read_spec(args.spec)
        self.boot, self.work = self.spec["boot"], self.spec["workload"]
        self.method = self.boot.get("method") or "relay"
        verdict, files = self.spec["verdict"], self.spec["files"]
        self.pass_re = verdict.get("pass_regex") and re.compile(str(verdict["pass_regex"]))
        self.fail_re = verdict.get("fail_regex") and re.compile(str(verdict["fail_regex"]))
        self.on_timeout = "FAIL" if verdict.get("on_timeout") == "fail" else "INCONCLUSIVE"
        self.before = batch(self.spec_dir, files.get("before_batch"))
        self.on_fail = batch(self.spec_dir, files.get("on_fail_batch"))
        self.push = [self.spec_dir / p for p in str(files.get("push") or "").split()]
        self.pull = [check_remote_path(p) for p in str(files.get("pull") or "").split()]
        self.relay = Relay(self.settings) if self.method == "relay" else None
        self.check_permissions()

    def check_permissions(self):
        if self.work.get("start") or self.method == "reboot":
            ssh_argv(self.settings, "true")
        need_permission(self.settings, "target_write", "a trial (it runs a workload on the board)")
        if self.method == "relay":
            need_permission(self.settings, "power_cycle", "a trial with boot.method: relay")
            if self.args.runs > max_cycles(self.settings):
                raise DebugError(f"--runs {self.args.runs} is more than relay.max_cycles {max_cycles(self.settings)}")
        commands = [str(self.work.get(k)) for k in ("setup", "logger", "start") if self.work.get(k)]
        for command in commands + self.before + self.on_fail:
            klass, reason = classify_target(command)
            if klass == "blocked":
                raise DebugError(f"refusing the whole trial: {command!r}: {reason}")
        missing = [str(p) for p in self.push if not p.is_file()]
        if missing:
            raise DebugError(f"files.push not found: {', '.join(missing)}")

    def remote(self, command, log, timeout=90):
        return run_logged(ssh_argv(self.settings, command), log, timeout, header=command)[0]

    def reset(self):
        if self.method == "relay":
            cut_power(self.relay, self.settings)
            self.relay.switch(True)
        elif self.method == "reboot":
            ssh_quiet(self.settings, "sync; reboot", timeout=20)
        return time.monotonic()

    def wait_ready(self, reset_at, uart):
        """Return (state, reason): ready (SSH answers on a fresh boot), PASS, FAIL or a timeout verdict."""
        limit = float(self.boot.get("ready_seconds") or 180)
        while time.monotonic() - reset_at < limit:
            text = uart.text() if uart else ""
            if self.fail_re and self.fail_re.search(text):
                return "FAIL", "fail text on the UART during boot"
            if not self.work.get("start"):
                if self.pass_re.search(text):
                    return "PASS", "pass text on the UART"
            else:
                code, output = ssh_quiet(self.settings, "cat /proc/uptime", timeout=20)
                fields = output.split()
                if code == 0 and fields and (self.method == "none"
                                             or float(fields[0]) < time.monotonic() - reset_at + 15):
                    return "ready", ""
            time.sleep(2)
        return self.on_timeout, f"the board was not ready {limit:.0f} s after the reset"

    def start_detached(self, command, name, log):
        directory = shlex.quote(str(self.work.get("dir") or "/tmp"))
        setup = f"{self.work['setup']} >/dev/null 2>&1; " if self.work.get("setup") else ""
        line = (f"cd {directory} && {{ {setup}U=; command -v stdbuf >/dev/null 2>&1 && U='stdbuf -oL -eL'; "
                f"setsid $U sh -c {shlex.quote(command)} >{REMOTE}/{name}.log 2>&1 </dev/null & "
                f"echo $! >{REMOTE}/{name}.pid; }}")
        return self.remote(line, log)

    def watch(self, uart):
        """Poll the board until the workload passes, fails, exits or times out; return (verdict, reason)."""
        limit = float(self.work.get("timeout_seconds") or 300)
        step = float(self.work.get("poll_seconds") or 5)
        verdict = self.spec["verdict"]
        greps = ""
        for key, mark in (("fail_regex", "F"), ("pass_regex", "P")):
            if verdict.get(key):
                greps += f"grep -a -h -E -m1 -e {shlex.quote(str(verdict[key]))} app.log logger.log 2>/dev/null; "
            greps += f"echo @@{mark}; "
        check = f"cd {REMOTE} && {{ {greps}kill -0 $(cat app.pid) 2>/dev/null && echo @@RUN || echo @@EXIT; }}"
        start, lost = time.monotonic(), 0
        while time.monotonic() - start < limit:
            time.sleep(step)
            if self.fail_re and uart and self.fail_re.search(uart.text()):
                return "FAIL", "fail text on the UART"
            code, output = ssh_quiet(self.settings, check, timeout=30)
            if code != 0 or "@@P" not in output:
                lost += 1
                if lost >= LOST_LIMIT:
                    return self.on_timeout, f"lost contact with the board {lost} times in a row"
                continue
            lost = 0
            failed, rest = output.split("@@F", 1)
            passed, state = rest.split("@@P", 1)
            if failed.strip():
                return "FAIL", f"fail text: {failed.strip()[:120]}"
            if passed.strip():
                return "PASS", "pass text seen"
            if "@@EXIT" in state:
                if self.pass_re:
                    return "FAIL", "the workload exited without the pass text"
                return "PASS", "the workload exited and no fail text was seen"
        return self.on_timeout, f"still running after {limit:.0f} s"

    def run_once(self, number):
        log = new_log(self.evidence, "target")
        uart, uart_log, started = None, None, time.monotonic()
        if self.settings.get("uart", {}).get("port"):
            uart_log = new_log(self.evidence, "target")
            uart = UartRecorder(self.settings, uart_log, 10 ** 6)
        try:
            state, reason = self.wait_ready(self.reset(), uart)
            if state == "ready":
                state, reason = self.run_workload(uart, log)
            if state == "FAIL":
                for command in self.on_fail:
                    self.remote(command, log)
            self.collect(number, log)
        finally:
            if uart:
                uart.stop()
        return state, reason, time.monotonic() - started, log, uart_log

    def run_workload(self, uart, log):
        time.sleep(float(self.boot.get("settle_seconds") or 0))
        if self.remote(f"mkdir -p {REMOTE} && rm -f {REMOTE}/*.log {REMOTE}/*.pid", log) != 0:
            return "INCONCLUSIVE", "could not prepare the board"
        for path in self.push:
            argv = scp_argv(self.settings, str(path), f"{login(self.settings)}:{REMOTE}/{path.name}")
            if run_logged(argv, log, 120, header=f"push {path.name}")[0] != 0:
                return "INCONCLUSIVE", f"could not copy {path.name}"
        for command in self.before:
            self.remote(command, log)
        if self.work.get("logger"):
            self.start_detached(str(self.work["logger"]), "logger", log)
            time.sleep(3)
        if self.start_detached(str(self.work["start"]), "app", log) != 0:
            return "INCONCLUSIVE", "could not start the workload"
        return self.watch(uart)

    def collect(self, number, log):
        if self.work.get("start"):
            self.remote(f"tail -n 4000 {REMOTE}/app.log {REMOTE}/logger.log 2>/dev/null", log)
        for path in self.pull:
            target = self.evidence / f"{log.stem}_run{number}_{Path(path).name}"
            argv = scp_argv(self.settings, f"{login(self.settings)}:{path}", str(target))
            run_logged(argv, log, 300, header=f"pull {path}")


def wilson(failed, total):
    z = 1.96
    p = failed / total
    centre = p + z * z / (2 * total)
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    scale = 1 + z * z / total
    return max(0.0, (centre - half) / scale), min(1.0, (centre + half) / scale)


def summary(results, baseline):
    passed, failed = results.count("PASS"), results.count("FAIL")
    other = len(results) - passed - failed
    lines = [f"Passed {passed}, failed {failed}, inconclusive {other} (of {len(results)} runs)."]
    judged = passed + failed
    if not judged:
        return lines + ["No run could be judged: fix the harness before drawing any conclusion."]
    low, high = wilson(failed, judged)
    lines.append(f"Failure rate {failed}/{judged} = {failed / judged:.0%} (95% interval {low:.0%} to {high:.0%}).")
    if not failed:
        lines.append(f"With {passed} passes and no failure, the rate is below {1 - 0.05 ** (1 / passed):.0%} with 95% "
                     "confidence; this does not show the problem is gone.")
    if baseline and not failed:
        chance = (1 - baseline) ** passed
        needed = math.ceil(math.log(0.05) / math.log(1 - baseline))
        lines.append(f"If the rate were still {baseline:.0%}, {passed} passes in a row would happen by chance "
                     f"{chance:.1%} of the time; {needed} passes in a row are needed to get below 5%.")
    return lines


def append(report, text):
    with open(report, "a", encoding="utf-8") as handle:
        handle.write(text)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("issue")
    parser.add_argument("experiment")
    parser.add_argument("spec")
    parser.add_argument("--runs", type=int, required=True)
    parser.add_argument("--baseline-rate", type=float)
    parser.add_argument("--continue-after-fail", action="store_true")
    args = parser.parse_args(argv)
    if args.runs < 1 or (args.baseline_rate is not None and not 0 < args.baseline_rate < 1):
        parser.error("--runs must be at least 1 and --baseline-rate between 0 and 1")
    try:
        trial = Trial(args)
        report = trial.evidence / "test_report.md"
        append(report, f"\n## Trial {now()}: {Path(args.spec).name}, boot.method {trial.method}\n\n"
                       "| Run | Result | Reason | Seconds | Log | UART log |\n|---|---|---|---|---|---|\n")
        results = []
        for number in range(1, args.runs + 1):
            state, reason, seconds, log, uart_log = trial.run_once(number)
            results.append(state)
            reason = reason.replace("|", "\\|").replace("\n", " ")
            uart_name = uart_log.name if uart_log else "-"
            append(report, f"| {number} | {state} | {reason} | {seconds:.0f} | `{log.name}` | `{uart_name}` |\n")
            add_command_row(trial.exp, "trial", "power" if trial.method == "relay" else "write",
                            f"trial run {number}/{args.runs}", 0 if state == "PASS" else 1, seconds, log.name, state)
            print(f"run {number}/{args.runs}: {state} ({reason}; {seconds:.0f} s)", flush=True)
            if state == "FAIL" and not args.continue_after_fail:
                print("stopped after a failure; the board was not reset: collect what you need before the next run")
                break
        text = summary(results, args.baseline_rate)
        append(report, "\n" + "\n".join(text) + "\n")
        print("\n".join(text))
        print(f"[report: {report}]")
        return 0 if results and all(r == "PASS" for r in results) else 1
    except (DebugError, OSError, re.error, ValueError) as exc:
        print(f"debug-trial: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
