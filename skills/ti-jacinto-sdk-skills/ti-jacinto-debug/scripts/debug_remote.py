"""SSH, process and UART-thread helpers shared by the debug scripts; not a command."""
import os
import re
import signal
import subprocess
import threading
import time

from debug_common import EXIT_TIMEOUT, DebugError, Uart, capture_uart

REMOTE_PATH = re.compile(r"^/(?!dev/|proc/|sys/)[A-Za-z0-9_./+@-]+$")


def _ssh_options(settings):
    ssh = settings.get("ssh", {})
    if not ssh.get("host"):
        raise DebugError("ssh.host is not set in environment.md; ask the user for the board address, never guess it")
    options = ["-o", f"ConnectTimeout={ssh.get('connect_timeout') or 10}"]
    if ssh.get("batch_mode") is not False:
        options += ["-o", "BatchMode=yes"]
    if ssh.get("host_key_checking") != "strict":
        options += ["-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR"]
    if ssh.get("identity"):
        options += ["-i", os.path.expanduser(str(ssh["identity"]))]
    return ssh, options


def login(settings):
    ssh = settings.get("ssh", {})
    return f"{ssh.get('user') or 'root'}@{ssh.get('host')}"


def ssh_argv(settings, command):
    ssh, options = _ssh_options(settings)
    return ["ssh", *options, "-p", str(ssh.get("port") or 22), login(settings), command]


def scp_argv(settings, source, target):
    ssh, options = _ssh_options(settings)
    return ["scp", "-q", *options, "-P", str(ssh.get("port") or 22), source, target]


def check_remote_path(path):
    if not REMOTE_PATH.match(path) or ".." in path.split("/"):
        raise DebugError(f"refusing remote path {path!r}: use an absolute path of plain characters outside "
                         "/dev, /proc and /sys")
    return path


def _kill(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def run_logged(argv, log, timeout, env=None, cwd=None, header=""):
    """Run argv without a shell, appending output to `log` as it arrives. Return (exit code, seconds)."""
    start = time.monotonic()
    with open(log, "a", encoding="utf-8", errors="replace") as handle:
        handle.write(f"### $ {header or ' '.join(argv)}\n")
        handle.flush()
        try:
            process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=handle, stderr=subprocess.STDOUT,
                                       env=env, cwd=cwd, start_new_session=True)
        except OSError as exc:
            handle.write(f"cannot run: {exc}\n### exit 127\n")
            return 127, time.monotonic() - start
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill(process)
            process.wait()
            code = EXIT_TIMEOUT
        except KeyboardInterrupt:
            _kill(process)
            raise
        seconds = time.monotonic() - start
        handle.write(f"\n### exit {code} after {seconds:.1f} s\n")
    return code, seconds


def quiet(argv, timeout):
    """Run argv and return (exit code, output); used for internal checks that are not logged."""
    try:
        res = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return EXIT_TIMEOUT, ""
    except OSError as exc:
        return 127, str(exc)
    return res.returncode, (res.stdout + res.stderr).decode("utf-8", errors="replace")


def ssh_quiet(settings, command, timeout=30):
    return quiet(ssh_argv(settings, command), timeout)


def tail_lines(text, count):
    lines = text.splitlines()
    if count and len(lines) > count:
        lines = [f"... ({len(lines) - count} earlier lines are in the log)"] + lines[-count:]
    return "\n".join(lines)


class UartRecorder:
    """Capture a UART to a file in a background thread, so nothing is lost while the relay is switched."""

    def __init__(self, settings, path, seconds, until=None, poke=b""):
        uart = settings.get("uart", {})
        self.port = Uart(uart.get("port"), uart.get("baud") or 115200, write=bool(poke))
        self.path, self.seconds, self.until, self.poke = path, seconds, until, poke
        self.match, self.total, self.taken = None, 0, 0.0
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        with open(self.path, "a", encoding="utf-8", errors="replace") as sink:
            self.total, self.match, self.taken = capture_uart(self.port, self.seconds, sink, self.until,
                                                              self.poke, self.stop_event)

    def wait(self):
        self.thread.join()
        self.port.__exit__(None, None, None)

    def stop(self):
        self.stop_event.set()
        self.wait()

    def text(self):
        return self.path.read_text(errors="replace")
