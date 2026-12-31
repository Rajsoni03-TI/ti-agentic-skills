#!/usr/bin/env python3
"""Run a command for an experiment and record it. Every command goes through the safety check first.

  debug-run.py ISSUE EXP target [options] -- "COMMAND"        over SSH (quote the line if it has pipes)
  debug-run.py ISSUE EXP target --batch FILE                  one command per line, over SSH
  debug-run.py ISSUE EXP host   [options] -- PROG ARGS...     on this host, without a shell
  debug-run.py ISSUE EXP push LOCAL REMOTE                    copy to the board, keeping a backup
  debug-run.py ISSUE EXP pull REMOTE [--as NAME]              copy from the board into evidence/
  debug-run.py ISSUE EXP live LOCAL REMOTE                    is the board really using this file?

Options: --label TEXT, --timeout SECONDS, --tail LINES, --capture N (append to log N),
         host only: --cwd DIR, --env NAME=VALUE (repeatable), --confirm "EXACT COMMAND"

Output goes to evidence/target_logs_NNN.txt or host_logs_NNN.txt and a row to commands.md. Read-only
commands run freely; anything else needs the matching permissions.* in environment.md. Commands that
destroy storage are never run. Exit status is the command's, 124 on timeout, 125 when refused.
"""
import argparse
import os
import shlex
import sys
from pathlib import Path

from debug_common import (EXIT_REFUSED, DebugError, add_command_row, classify_host, classify_target, experiment_dir,
                          issue_dir, load_settings, log_for, need_permission, next_index, sha256_file)
from debug_remote import check_remote_path, login, run_logged, scp_argv, ssh_argv, ssh_quiet, tail_lines


class Session:
    def __init__(self, args):
        self.args = args
        self.issue = issue_dir(args.issue)
        self.exp = experiment_dir(self.issue, args.experiment)
        self.settings = load_settings(self.issue)
        if not prediction_written(self.exp):
            print("debug-run: warning: experiment.md has no prediction yet; write it before looking at results",
                  file=sys.stderr)

    def refuse(self, where, command, reason):
        log = log_for(self.exp, "host" if where == "host" else "target", self.args.capture)
        with open(log, "a", encoding="utf-8") as handle:
            handle.write(f"### $ {command}\nrefused: {reason}\n")
        add_command_row(self.exp, where, "refused", command, EXIT_REFUSED, 0, log.name, reason)
        print(f"debug-run: refused: {reason}", file=sys.stderr)
        return EXIT_REFUSED

    def execute(self, where, klass, command, argv, log, timeout, env=None, cwd=None):
        before = log.stat().st_size
        code, seconds = run_logged(argv, log, timeout, env=env, cwd=cwd, header=command)
        add_command_row(self.exp, where, klass, command, code, seconds, log.name, self.args.label)
        with open(log, encoding="utf-8", errors="replace") as handle:
            handle.seek(before)
            print(tail_lines(handle.read(), self.args.tail))
        print(f"[log: {log}]")
        return code

    def target(self, command):
        klass, reason = classify_target(command)
        if klass == "blocked":
            return self.refuse("target", command, reason)
        if klass == "write":
            try:
                need_permission(self.settings, "target_write", f"this command ({reason})")
            except DebugError as exc:
                return self.refuse("target", command, str(exc))
        log = log_for(self.exp, "target", self.args.capture)
        return self.execute("target", klass, command, ssh_argv(self.settings, command), log,
                            self.args.timeout or 90)

    def host(self, argv):
        command = shlex.join(argv)
        klass, reason = classify_host(argv)
        if klass == "blocked":
            return self.refuse("host", command, reason)
        try:
            if klass == "build":
                need_permission(self.settings, "host_build", "a build")
            elif klass in ("write", "destructive"):
                need_permission(self.settings, "host_write", f"this command ({reason})")
        except DebugError as exc:
            return self.refuse("host", command, str(exc))
        if klass == "destructive" and self.args.confirm != command:
            return self.refuse("host", command, f"{reason}: show the user this exact command and, only after they "
                               f"agree, pass --confirm {shlex.quote(command)}")
        env = dict(os.environ)
        for item in self.args.env or []:
            name, sep, value = item.partition("=")
            if not sep:
                raise DebugError(f"--env needs NAME=VALUE, got {item!r}")
            env[name] = value
            command = f"{name}={shlex.quote(value)} {command}"
        log = log_for(self.exp, "host", self.args.capture)
        return self.execute("host", klass, command, argv, log, self.args.timeout or 14400, env=env, cwd=self.args.cwd)

    def remote_sha256(self, path):
        code, output = ssh_quiet(self.settings, f"sha256sum {shlex.quote(path)}")
        words = output.split()
        return words[0] if code == 0 and words else None

    def push(self, local, remote):
        local = Path(local)
        if not local.is_file():
            raise DebugError(f"{local} is not a file")
        check_remote_path(remote)
        command = f"push {local} {remote}"
        try:
            need_permission(self.settings, "target_write", "copying a file to the board")
        except DebugError as exc:
            return self.refuse("target", command, str(exc))
        log = log_for(self.exp, "target", self.args.capture)
        evidence = self.exp / "evidence"
        code, _ = ssh_quiet(self.settings, f"test -e {shlex.quote(remote)}")
        note = "new file on the board"
        if code == 0:
            number = next_index(evidence, r"backup_(\d{3,})_.*")
            backup = evidence / f"backup_{number:03d}_{Path(remote).name}"
            status = self.execute("target", "read", f"backup of {remote}",
                                  scp_argv(self.settings, f"{login(self.settings)}:{remote}", str(backup)), log, 600)
            if status != 0:
                raise DebugError(f"could not back up {remote}; nothing was changed on the board")
            note = f"previous file saved as {backup.name}"
        elif code != 1:
            raise DebugError("cannot reach the board over SSH; nothing was changed")
        status = self.execute("target", "write", command,
                              scp_argv(self.settings, str(local), f"{login(self.settings)}:{remote}"), log, 600)
        if status != 0:
            return status
        ssh_quiet(self.settings, "sync")
        wanted, got = sha256_file(local), self.remote_sha256(remote)
        verdict = "sha256 matches the local file" if got == wanted else f"MISMATCH: board has {got}, local is {wanted}"
        with open(log, "a", encoding="utf-8") as handle:
            handle.write(f"{wanted}  {local}\n{got}  {remote} (board)\n{verdict}\n{note}\n")
        print(f"{verdict}; {note}")
        return 0 if got == wanted else 1

    def pull(self, remote, name):
        check_remote_path(remote)
        target = self.exp / "evidence" / Path(name or Path(remote).name).name
        if target.exists():
            raise DebugError(f"{target} exists; evidence is never overwritten (use --as NAME)")
        log = log_for(self.exp, "target", self.args.capture)
        return self.execute("target", "read", f"pull {remote}",
                            scp_argv(self.settings, f"{login(self.settings)}:{remote}", str(target)), log, 600)

    def live(self, local, remote):
        """Compare a local build output with the file the board actually uses, following symlinks."""
        local = Path(local)
        if not local.is_file():
            raise DebugError(f"{local} is not a file")
        check_remote_path(remote)
        log = log_for(self.exp, "target", self.args.capture)
        code, output = ssh_quiet(self.settings, f"readlink -f {shlex.quote(remote)}")
        real = output.strip().splitlines()[-1] if code == 0 and output.strip() else ""
        got = self.remote_sha256(real) if real else None
        wanted = sha256_file(local)
        same = got is not None and got == wanted
        verdict = "SAME: the board uses this file" if same else \
            "DIFFERENT: the board is not using this file, so a result would not test it" if got else \
            "UNKNOWN: the board file could not be read"
        text = f"local  {wanted}  {local}\nboard  {got}  {remote} -> {real or '?'}\n{verdict}\n"
        with open(log, "a", encoding="utf-8") as handle:
            handle.write(f"### live-file check\n{text}")
        add_command_row(self.exp, "target", "read", f"live {local} {remote}", 0 if same else 1, 0, log.name,
                        verdict.split(":")[0])
        print(text + f"[log: {log}]")
        return 0 if same else 1


def prediction_written(exp):
    text = (exp / "experiment.md").read_text() if (exp / "experiment.md").is_file() else ""
    return "If the hypothesis is true, we will see: \n" not in text


def batch_commands(path):
    lines = Path(path).read_text().splitlines()
    return [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--label", default="")
    common.add_argument("--timeout", type=int)
    common.add_argument("--tail", type=int, default=80)
    common.add_argument("--capture", type=int)
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("issue")
    parser.add_argument("experiment")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("target", parents=[common])
    p.add_argument("--batch")
    p = sub.add_parser("host", parents=[common])
    p.add_argument("--cwd")
    p.add_argument("--env", action="append")
    p.add_argument("--confirm")
    p = sub.add_parser("push", parents=[common])
    p.add_argument("local")
    p.add_argument("remote")
    p = sub.add_parser("pull", parents=[common])
    p.add_argument("remote")
    p.add_argument("--as", dest="as_name")
    p = sub.add_parser("live", parents=[common])
    p.add_argument("local")
    p.add_argument("remote")
    return parser


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    command = []
    if "--" in argv:
        split = argv.index("--")
        argv, command = argv[:split], argv[split + 1:]
    args = build_parser().parse_args(argv)
    try:
        session = Session(args)
        if args.cmd != "host":
            ssh_argv(session.settings, "true")  # fail on missing SSH settings before any log file is created
        if args.cmd == "target":
            if args.batch:
                if not args.capture:
                    args.capture = int(log_for(session.exp, "target").stem.rsplit("_", 1)[1])
                codes = [session.target(line) for line in batch_commands(args.batch)]
                return next((c for c in codes if c == EXIT_REFUSED), 0)
            if not command:
                raise DebugError("put the command after --")
            return session.target(command[0] if len(command) == 1 else shlex.join(command))
        if args.cmd == "host":
            return session.host(command)
        if args.cmd == "push":
            return session.push(args.local, args.remote)
        if args.cmd == "pull":
            return session.pull(args.remote, args.as_name)
        return session.live(args.local, args.remote)
    except (DebugError, OSError) as exc:
        print(f"debug-run: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
