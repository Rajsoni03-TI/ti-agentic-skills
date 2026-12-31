"""Relay (power switch) control shared by debug-power.py and debug-trial.py; not a command.

Types: command (run on_cmd/off_cmd), http (GET on_url/off_url) and dli (Digital Loggers style web power
switch REST API). A password comes from the environment variable or file named in environment.md, never
from environment.md itself, and is never printed or logged.
"""
import os
import shlex
import time
import urllib.error
import urllib.parse
import urllib.request

from debug_common import DebugError
from debug_remote import quiet, ssh_quiet


class Relay:
    def __init__(self, settings):
        self.cfg = settings.get("relay", {})
        self.kind = self.cfg.get("type") or "none"
        if self.kind not in ("command", "http", "dli"):
            raise DebugError("relay.type is not set to command, http or dli in environment.md; without a relay, "
                             "ask the user to switch the power by hand")
        needed = {"command": ("on_cmd", "off_cmd"), "http": ("on_url", "off_url"), "dli": ("host", "outlet")}
        missing = [k for k in needed[self.kind] if self.cfg.get(k) in (None, "", {})]
        if missing:
            raise DebugError(f"relay type {self.kind} needs relay.{', relay.'.join(missing)} in environment.md")

    def _password(self):
        name, path = self.cfg.get("password_env"), self.cfg.get("password_file")
        if name:
            if str(name) not in os.environ:
                raise DebugError(f"environment variable {name} (relay.password_env) is not set")
            return os.environ[str(name)]
        if path:
            try:
                with open(os.path.expanduser(str(path)), encoding="utf-8") as handle:
                    return handle.readline().rstrip("\n")
            except OSError as exc:
                raise DebugError(f"cannot read relay.password_file: {exc.strerror}") from exc
        return ""

    def _open(self, url, method="GET", data=None, headers=None):
        handlers = [urllib.request.ProxyHandler({})]  # lab power switches are not behind the web proxy
        if self.cfg.get("user"):
            manager = urllib.request.HTTPPasswordMgrWithDefaultRealm()
            manager.add_password(None, url, str(self.cfg["user"]), self._password())
            handlers += [urllib.request.HTTPBasicAuthHandler(manager), urllib.request.HTTPDigestAuthHandler(manager)]
        request = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
        try:
            with urllib.request.build_opener(*handlers).open(request, timeout=20) as response:
                return response.read(4096).decode("utf-8", errors="replace")
        except (urllib.error.URLError, OSError, ValueError) as exc:
            reason = getattr(exc, "code", None) or getattr(exc, "reason", exc)
            raise DebugError(f"relay request failed: {reason}") from exc

    def _dli_url(self):
        host = str(self.cfg["host"])
        base = host if "://" in host else f"http://{host}"
        return f"{base}/restapi/relay/outlets/{int(self.cfg['outlet']) - 1}/state/"

    def _command(self, key):
        code, output = quiet(shlex.split(str(self.cfg[key])), 60)
        if code != 0:
            raise DebugError(f"relay.{key} failed with exit {code}: {output.strip()[-200:]}")
        return output.strip()

    def switch(self, on):
        if self.kind == "command":
            self._command("on_cmd" if on else "off_cmd")
        elif self.kind == "http":
            self._open(str(self.cfg["on_url" if on else "off_url"]))
        else:
            self._open(self._dli_url(), "PUT", urllib.parse.urlencode({"value": "true" if on else "false"}).encode(),
                       {"X-CSRF": "x"})

    def status(self):
        if self.kind == "command" and self.cfg.get("status_cmd"):
            return self._command("status_cmd")
        if self.kind == "http" and self.cfg.get("status_url"):
            return self._open(str(self.cfg["status_url"])).strip()
        if self.kind == "dli":
            return self._open(self._dli_url(), headers={"Accept": "application/json"}).strip()
        return "this relay has no status command or URL"


def cut_power(relay, settings, sync=True):
    """Switch off, wait off_seconds. A sync over SSH is tried first; a hung board just times out."""
    if sync and settings.get("ssh", {}).get("host"):
        ssh_quiet(settings, "sync", timeout=15)
    relay.switch(False)
    time.sleep(float(relay.cfg.get("off_seconds") if relay.cfg.get("off_seconds") is not None else 5))


def max_cycles(settings):
    return settings.get("relay", {}).get("max_cycles") or 100
