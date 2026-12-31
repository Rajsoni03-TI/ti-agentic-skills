"""Helpers shared by the debug-*.py scripts; not a command.

Holds the issue folder layout, the settings block in environment.md, the log and commands.md
bookkeeping, the safety classifier for commands, and the UART reader. Standard library only.
"""
import datetime
import hashlib
import os
import re
import select
import shlex
import termios
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATES = HERE.parent / "assets" / "templates"
EXIT_REFUSED = 125
EXIT_TIMEOUT = 124
BAUDS = {9600: termios.B9600, 19200: termios.B19200, 38400: termios.B38400, 57600: termios.B57600,
         115200: termios.B115200, 230400: termios.B230400, 460800: termios.B460800, 921600: termios.B921600}


class DebugError(Exception):
    """A problem to report to the user; the script prints it and exits."""


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def slugify(name):
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip())
    slug = re.sub(r"_+", "_", slug).strip("._-")[:60]
    if not slug:
        raise DebugError(f"issue name {name!r} has no usable characters (use letters, digits, - _ .)")
    return slug


# --- issue folder -------------------------------------------------------------------------------

def issue_dir(path):
    path = Path(path)
    if not all((path / f).is_file() for f in ("issue.md", "plan.md", "environment.md")):
        raise DebugError(f"{path} is not an issue folder (issue.md, plan.md, environment.md); "
                         "create one with debug-ws.py init-issue")
    return path.resolve()


def experiment_dir(issue, ref):
    """Resolve '1', '001' or 'experiment_001' to <issue>/experiments/experiment_001."""
    match = re.fullmatch(r"(?:experiment_)?(\d+)", str(ref))
    if not match:
        raise DebugError(f"experiment {ref!r} is not a number such as 001")
    path = issue / "experiments" / f"experiment_{int(match.group(1)):03d}"
    if not path.is_dir():
        raise DebugError(f"{path} does not exist; create it with debug-ws.py new-experiment")
    return path


def next_index(folder, pattern):
    """Next NNN for entries in `folder` whose names match a regex with one (digits) group."""
    rx = re.compile(pattern)
    found = [int(m.group(1)) for p in folder.iterdir() if (m := rx.fullmatch(p.name))] if folder.is_dir() else []
    return max(found, default=0) + 1


def render(template_name, values):
    text = (TEMPLATES / template_name).read_text()
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", str(value))
    return text


# --- settings block in environment.md -----------------------------------------------------------

def _scalar(text):
    text = text.strip()
    quoted = re.match(r"""^(["'])(.*?)\1\s*(?:#.*)?$""", text)
    if quoted:
        return quoted.group(2)
    text = re.sub(r"(^|\s+)#.*$", "", text)
    low = text.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("", "null", "~"):
        return None
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    return text


def parse_block(block):
    """Parse nested maps of scalars (a small subset of YAML: no lists, no multi-line values)."""
    root = {}
    stack = [(-1, root)]
    for raw in block.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip())
        key, sep, value = raw.strip().partition(":")
        if not sep:
            raise DebugError(f"settings line is not 'key: value': {raw!r}")
        while stack[-1][0] >= indent:
            stack.pop()
        parent = stack[-1][1]
        if value.strip() == "" or value.strip().startswith("#"):
            child = {}
            parent[key.strip()] = child
            stack.append((indent, child))
        else:
            parent[key.strip()] = _scalar(value)
    return root


def parse_settings(text):
    """Parse the first ```yaml fence of environment.md."""
    match = re.search(r"```yaml\n(.*?)\n```", text, re.S)
    if not match:
        raise DebugError("environment.md has no ```yaml settings block")
    return parse_block(match.group(1))


def load_settings(issue):
    settings = parse_settings((issue / "environment.md").read_text())
    return {key: value if isinstance(value, dict) else {} for key, value in settings.items()}


def need_permission(settings, key, what):
    if settings.get("permissions", {}).get(key) is not True:
        raise DebugError(f"{what} needs permissions.{key}: true in environment.md. Tell the user exactly what "
                         "it will do, and set it only after they say yes")


# --- logs and commands.md -----------------------------------------------------------------------

def new_log(evidence, kind):
    """Create the next <kind>_logs_NNN.txt in the evidence folder and return its path."""
    evidence.mkdir(parents=True, exist_ok=True)
    number = next_index(evidence, rf"{kind}_logs_(\d{{3,}})\.txt")
    while True:
        path = evidence / f"{kind}_logs_{number:03d}.txt"
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            return path
        except FileExistsError:
            number += 1


def log_for(experiment, kind, capture=None):
    evidence = experiment / "evidence"
    if capture is None:
        return new_log(evidence, kind)
    path = evidence / f"{kind}_logs_{int(capture):03d}.txt"
    if not path.is_file():
        raise DebugError(f"{path.name} does not exist; omit --capture to start a new log")
    return path


def add_command_row(experiment, where, klass, command, exit_code, seconds, log_name="", note=""):
    """Append one row to commands.md of the experiment and return its number."""
    path = experiment / "commands.md"
    text = path.read_text() if path.is_file() else ""
    if "| # |" not in text:
        text = text.rstrip("\n") + ("\n\n| # | time | where | class | command | exit | seconds | log | note |\n"
                                    "|---|---|---|---|---|---|---|---|---|\n")
    number = len(re.findall(r"^\| \d+ \|", text, re.M)) + 1

    def cell(value):
        return str(value).replace("|", "\\|").replace("\n", " ").replace("`", "'")

    text = text.rstrip("\n") + (f"\n| {number} | {now()} | {where} | {klass} | `{cell(command)}` | {exit_code} | "
                                f"{seconds:.1f} | {log_name} | {cell(note)} |\n")
    path.write_text(text)
    return number


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


# --- command classification ---------------------------------------------------------------------
# This is a guard against mistakes, not a sandbox: anything it cannot prove read-only is a "write".

STORAGE_DEV = r"/dev/(?:mmcblk|mtd|mtdblock|nvme|sd[a-z]|ubi)"
TARGET_BLOCKED = frozenset("""mkfs mke2fs fdisk sfdisk cfdisk parted wipefs sgdisk shred flash_erase flash_eraseall
flashcp nandwrite blkdiscard""".split())
TARGET_READ = frozenset("""ls cat head tail grep egrep fgrep wc sort uniq cut tr awk hexdump xxd od strings file stat
find du df free uname uptime dmesg journalctl mount lsmod lsblk lscpu lspci lsusb ps top vmstat iostat mpstat id
whoami hostname date env printenv pwd ip ifconfig ethtool zcat readlink realpath basename dirname echo printf true
false sleep test [ which type ping nproc modinfo sysctl devmem devmem2 i2cget i2cdump gpioinfo k3conf md5sum sha1sum
sha256sum dd busybox sync cd""".split())
HOST_READ = frozenset("""ls cat head tail grep rg egrep fgrep wc sort uniq cut tr awk diff cmp file stat strings readelf
objdump nm size addr2line sha256sum md5sum du df pwd echo which date uname id whoami hostname basename dirname realpath
readlink find tree dtc dmesg lsblk ps""".split())
REMOTE_TOOLS = frozenset(["ssh", "scp", "sftp", "rsync", "telnet", "minicom", "picocom", "screen"])
CONTENT_READERS = frozenset("cat head tail od hexdump xxd strings dd wc md5sum sha1sum sha256sum grep cut".split())
SAFE_DEV = frozenset(["/dev/null", "/dev/zero", "/dev/urandom"])
CLEAN_TARGET = re.compile(r"(^|_)(clean|scrub|distclean|mrproper)(_|$)")
CARD_TARGET = re.compile(r"(_fs_install_sd|_install_sd|^flash)")
READ_TARGETS = frozenset(["help", "sdk_show_config", "sdk_check_paths"])


def split_command(command):
    """Split a shell line into (segments, redirect targets, has command substitution), honoring quotes."""
    segments, redirects, current = [], [], []
    quote, substitution = None, False
    i, n = 0, len(command)

    def flush():
        text = "".join(current).strip()
        if text:
            segments.append(text)
        current.clear()

    while i < n:
        ch, nxt = command[i], command[i + 1] if i + 1 < n else ""
        if quote == "'":
            current.append(ch)
            quote = None if ch == "'" else quote
            i += 1
            continue
        if ch == "\\" and nxt:
            current.append(ch + nxt)
            i += 2
            continue
        if ch == "`" or (ch == "$" and nxt == "(") or (quote is None and ch in "<>" and nxt == "("):
            substitution = True
        if quote == '"':
            current.append(ch)
            quote = None if ch == '"' else quote
        elif ch in "'\"":
            quote = ch
            current.append(ch)
        elif ch == ">" or (ch == "&" and nxt == ">"):
            while i < n and command[i] in "&>|":
                i += 1
            fd_copy = command[i - 1] == "&" and i < n and command[i] in "0123456789-"
            while i < n and command[i] in " \t":
                i += 1
            start = i
            while i < n and command[i] not in " \t;|&<>\n":
                i += 1
            target = command[start:i].strip("'\"")
            if current and current[-1].isdigit() and (len(current) == 1 or current[-2].isspace()):
                current.pop()
            if not fd_copy and target != "/dev/null":
                redirects.append(target)
            continue
        elif ch in ";|&\n()":
            flush()
        else:
            current.append(ch)
        i += 1
    flush()
    return segments, redirects, substitution or quote is not None


def _positional(args):
    return [a for a in args if not a.startswith("-")]


def _write_reason(name, args):
    """Why a command on the read list still changes something with these arguments, or ''."""
    words = set(args)
    flags = [a for a in args if a.startswith("-")]
    if name in ("devmem", "devmem2") and len(_positional(args)) > 2:
        return "devmem with a value writes a register or memory"
    if name == "dmesg" and any(a in ("--clear", "--read-clear", "--console-off", "--console-on")
                               or re.fullmatch(r"-[a-zA-Z]*[cCDEn][a-zA-Z]*", a) for a in flags):
        return "dmesg option that clears the log or changes the console, which destroys evidence"
    if name == "find" and any(a.startswith(("-delete", "-exec", "-ok", "-fprint", "-fls")) for a in args):
        return "find with -delete, -exec or -fprint"
    if name == "awk" and any(a.startswith(("-f", "--file", "-i", "--include")) or
                             re.search(r"system\s*\(|getline|>|\|", a) for a in args):
        return "awk program that may run a command or write a file"
    if name in ("sort", "tree", "dtc") and any(a.startswith(("-o", "--output")) for a in args):
        return "writes an output file"
    if name == "uniq" and len(_positional(args)) > 1 or name == "xxd" and (len(_positional(args)) > 1 or "-r" in words):
        return "writes an output file"
    if name == "rg" and any(a.startswith("--pre") for a in args):
        return "rg --pre runs another program"
    if name == "ip" and (words & {"exec"} or any(a.startswith(("-b", "-batch")) for a in flags)):
        return "ip can run a command or a batch file"
    if name == "mount" and args and not all(a in ("-l", "-t") or not a.startswith(("-", "/")) and "-t" in words for a in args):
        return "mount with arguments changes what is mounted"
    if name == "sysctl" and any("=" in a or a in ("-w", "-p", "--system", "--load") for a in args):
        return "sysctl sets a value"
    if name in ("ip", "ifconfig") and words & {"set", "add", "del", "delete", "flush", "replace", "change", "append",
                                               "up", "down", "netmask", "mtu"}:
        return "changes the network configuration"
    if name == "ifconfig" and len(_positional(args)) > 1:
        return "changes the network configuration"
    if name == "ethtool" and any(a[:2] in ("-s", "-E", "-f", "-K", "-A", "-G", "-C", "-L", "-r", "-t", "-X", "-N")
                                 or a.startswith("--set") or a.startswith("--change") for a in flags):
        return "ethtool option that changes or tests the link"
    if name == "date" and (any(a.startswith(("-s", "--set")) for a in flags)
                           or any(not a.startswith("+") for a in _positional(args) if "-d" not in words)):
        return "sets the clock"
    if name == "hostname" and _positional(args):
        return "sets the host name"
    if name == "env" and any("=" not in a for a in _positional(args)):
        return "env runs another command"
    if name == "journalctl" and any(a.startswith(("--vacuum", "--rotate", "--flush", "--sync")) for a in flags):
        return "changes the journal"
    if name == "k3conf" and _positional(args) and _positional(args)[0] not in ("show", "dump", "read"):
        return "k3conf sets or enables a device or clock"
    if name == "dd" and any(a.startswith("of=") and a[3:] != "/dev/null" for a in args):
        return "dd writes to a file or device"
    if name in CONTENT_READERS:
        for arg in args:
            path = arg.partition("=")[2] if arg.startswith("if=") else arg
            if path.startswith("/dev/") and path not in SAFE_DEV:
                return "reading a device node can change its state (a watchdog starts, a port is consumed)"
    return ""


def classify_target(command):
    """Return (class, reason): 'read', 'write' (changes the board or cannot be analysed) or 'blocked'."""
    segments, redirects, substitution = split_command(command)
    worst, reason = "read", ""
    if substitution:
        worst, reason = "write", "command substitution or unbalanced quoting cannot be analysed"
    for target in redirects:
        if re.match(STORAGE_DEV, target):
            return "blocked", "redirect into a storage device"
        worst, reason = "write", "redirects output to a file or device"
    for segment in segments:
        try:
            words = shlex.split(segment, comments=True)
        except ValueError:
            return "write", "unbalanced quoting"
        while words and (re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[0]) or words[0] in ("time", "nice", "then",
                                                                                                "do", "{", "!")):
            words = words[1:]
        if len(words) > 2 and words[0] == "timeout" and re.fullmatch(r"\d+[smh]?", words[1]):
            words = words[2:]
        if not words:
            continue
        name, args = os.path.basename(words[0]), words[1:]
        if name == "busybox" and args:
            name, args = args[0], args[1:]
        if name == "sudo" and args:
            worst, reason = "write", "sudo"
            name, args = os.path.basename(args[0]), args[1:]
        if name in TARGET_BLOCKED or name.startswith("mkfs") or \
                (name == "dd" and any(re.match("of=" + STORAGE_DEV, a) for a in args)):
            return "blocked", f"'{name}' can destroy storage and is never run by this skill"
        if name == "rm" and any(re.fullmatch(r"-\w*[rR]\w*|--recursive", a) for a in args) and \
                any(a in ("/", "/*") for a in args):
            return "blocked", "recursive delete of /"
        if name not in TARGET_READ:
            worst, reason = "write", f"'{name}' is not on the read-only list, so it may change the board"
        elif why := _write_reason(name, args):
            worst, reason = "write", why
    return worst, reason


UBOOT_READ = re.compile(r"(printenv|env print|md(\.[bwlq])?|version|bdinfo|help|\?|coninfo|fdt (print|list|addr)|"
                        r"mmc (info|list|part)|iminfo|dm (tree|uclass)|gpio status|clk dump)(\s|$)")


def classify_uboot(line):
    """Classify one line typed at a U-Boot prompt: read-only inspection, or anything else (write)."""
    text = line.strip()
    if text == "":
        return "read", ""
    if ";" in text or "&&" in text or "||" in text or not UBOOT_READ.match(text):
        return "write", "not a single read-only U-Boot inspection (mw, setenv, saveenv, boot, mmc write, run ...)"
    return "read", ""


def _git_class(args):
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in ("-C", "-c") else 1
    sub, rest = (args[i], args[i + 1:]) if i < len(args) else ("", [])
    if sub in ("clean", "reset", "restore") or (sub == "checkout" and ("--" in rest or "." in rest or "-f" in rest)) \
            or (sub == "stash" and rest[:1] in (["drop"], ["clear"])):
        return "destructive", f"git {sub} can discard work"
    if sub in ("status", "diff", "log", "show", "describe", "rev-parse", "ls-files", "blame", "shortlog"):
        if any(a.startswith("--output") for a in rest):
            return "write", "writes an output file"
        return "read", ""
    if sub in ("branch", "tag") and not _positional(rest):
        return "read", ""
    if sub == "remote" and (not _positional(rest) or _positional(rest)[0] in ("show", "get-url")):
        return "read", ""
    if sub == "config" and any(a in ("--get", "--get-all", "--get-regexp", "--list", "-l") for a in rest):
        return "read", ""
    return "write", f"git {sub or '?'} changes the repository"


def classify_host(argv):
    """Return (class, reason): read, build, write, destructive or blocked for a host command."""
    if not argv:
        raise DebugError("no command given")
    name, args = os.path.basename(argv[0]), argv[1:]
    if name in REMOTE_TOOLS:
        return "blocked", f"'{name}' reaches the board around the safety check; use the target, push, pull or uart command"
    if name in ("make", "gmake", "ninja"):
        targets = [a for a in args if not a.startswith("-") and "=" not in a]
        if any(CLEAN_TARGET.search(t) for t in targets):
            return "destructive", "make target that deletes build output"
        if any(CARD_TARGET.search(t) for t in targets):
            return "destructive", "make target that writes a card or flash"
        if "-n" in args or "--dry-run" in args or (targets and set(targets) <= READ_TARGETS):
            return "read", ""
        return "build", "build tool"
    if name == "git":
        return _git_class(args)
    if name in ("rm", "shred", "dd", "sudo") or name.startswith("mkfs"):
        return "destructive", f"'{name}' deletes or overwrites data, or runs as root"
    if name in HOST_READ or re.search(r"-(objdump|readelf|nm|addr2line|size|strings|gdb)$", name):
        if why := _write_reason(name, args):
            return "write", why
        return "read", ""
    return "write", f"'{name}' is not on the read-only list, so it may change files"


# --- UART ----------------------------------------------------------------------------------------

def uart_holders(real):
    pids = []
    for pid_dir in Path("/proc").iterdir():
        if not pid_dir.name.isdigit() or int(pid_dir.name) == os.getpid():
            continue
        try:
            for fd in (pid_dir / "fd").iterdir():
                if os.readlink(fd) == real:
                    pids.append(pid_dir.name)
                    break
        except OSError:
            continue
    return pids


class Uart:
    """A serial port opened raw 8N1. Read-only unless write=True; used as a context manager."""

    def __init__(self, port, baud=115200, write=False, force_busy=False):
        if not port:
            raise DebugError("uart.port is not set in environment.md (find it with serial-ports.py)")
        if baud not in BAUDS:
            raise DebugError(f"unsupported baud {baud}; choose one of {sorted(BAUDS)}")
        self.real = os.path.realpath(port)
        if not os.path.exists(self.real):
            raise DebugError(f"UART {port} does not exist; set uart.port in environment.md (see serial-ports.py)")
        busy = uart_holders(self.real)
        if busy and not force_busy:
            raise DebugError(f"{self.real} is open by pid {', '.join(busy)}; close that program first")
        flags = (os.O_RDWR if write else os.O_RDONLY) | os.O_NOCTTY | os.O_NONBLOCK
        try:
            self.fd = os.open(self.real, flags)
        except OSError as exc:
            raise DebugError(f"cannot open {self.real}: {exc.strerror}") from exc
        try:
            attrs = termios.tcgetattr(self.fd)
            attrs[0] = attrs[1] = attrs[3] = 0
            attrs[2] = (attrs[2] & ~(termios.CSIZE | termios.PARENB | termios.CSTOPB)) | termios.CS8 | \
                termios.CLOCAL | termios.CREAD
            attrs[4] = attrs[5] = BAUDS[baud]
            termios.tcsetattr(self.fd, termios.TCSANOW, attrs)
        except termios.error:
            pass  # a pty or another device that is not a UART

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        os.close(self.fd)

    def read(self, timeout):
        ready, _, _ = select.select([self.fd], [], [], timeout)
        if not ready:
            return b""
        try:
            return os.read(self.fd, 4096)
        except OSError:
            time.sleep(timeout)
            return b""

    def write(self, data):
        os.write(self.fd, data)


def capture_uart(uart, seconds, sink, until=None, poke=b"", stop=None):
    """Read for up to `seconds`, appending text to `sink`; return (bytes, match or None, seconds taken).

    `until` is a compiled regex that ends the capture when it appears. `poke` is sent about every
    0.1 s until then (used to stop U-Boot autoboot); it needs a port opened for writing. `stop` is a
    threading.Event that ends the capture early.
    """
    start = time.monotonic()
    total, match, tail, last_poke = 0, None, "", 0.0
    while time.monotonic() - start < seconds and not (stop and stop.is_set()):
        if poke and time.monotonic() - last_poke >= 0.1:
            uart.write(poke)
            last_poke = time.monotonic()
        chunk = uart.read(0.05 if poke else 0.3)
        if not chunk:
            continue
        total += len(chunk)
        text = chunk.decode("utf-8", errors="replace")
        sink.write(text)
        sink.flush()
        if until is not None:
            tail = (tail + text)[-4000:]
            match = until.search(tail)
            if match:
                break
    return total, match, time.monotonic() - start
