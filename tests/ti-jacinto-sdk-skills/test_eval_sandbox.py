#!/usr/bin/env python3
"""The eval sandbox must stop writes outside the eval folder. No model is called. Skips without bwrap.
Run: python3 tests/test_eval_sandbox.py
"""
import importlib.util
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("run_evals", ROOT / "tools" / "run_evals.py")
run_evals = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_evals)

if not shutil.which("bwrap") or subprocess.run(["bwrap", "--ro-bind", "/", "/", "true"], check=False).returncode:
    print("SKIP: bubblewrap is not usable here")
    sys.exit(0)

fails = 0


def expect(name, cond, detail=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  [{detail[-300:]}]"))
    fails += 0 if cond else 1


with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory(dir=Path.home()) as outside:
    work, outside = Path(tmp), Path(outside)
    (outside / "keep").write_text("kept")
    script = f"touch {outside}/new; rm {outside}/keep; echo ran > {work}/result; touch {ROOT}/sandbox_probe; " \
             "ls /dev/ttyUSB* /dev/sd* 2>/dev/null; ls -A ~/.ssh 2>/dev/null"
    res = subprocess.run(run_evals.sandboxed(["sh", "-c", script], work), capture_output=True, text=True,
                         check=False, timeout=60)
    expect("the eval folder is writable", (work / "result").is_file(), res.stderr)
    expect("nothing can be created or removed outside it",
           not (outside / "new").exists() and (outside / "keep").read_text() == "kept", res.stderr)
    expect("the repository is read-only", not (ROOT / "sandbox_probe").exists(), res.stderr)
    expect("no serial or block devices and no ssh keys are visible", res.stdout.strip() == "", res.stdout)

    # A Unix socket works through a read-only mount; Docker's or systemd's would be a way out.
    sockets = "for s in /run/docker.sock /var/run/docker.sock /run/user/*/bus /run/snapd.socket " \
              "/var/snap/lxd/common/lxd/unix.socket /var/lib/lxd/unix.socket; do [ -S \"$s\" ] && echo \"$s\"; done; true"
    res = subprocess.run(run_evals.sandboxed(["sh", "-c", sockets], work), capture_output=True, text=True,
                         check=False, timeout=60)
    expect("no Docker, LXD or systemd socket is reachable", res.returncode == 0 and res.stdout.strip() == "",
           res.stdout + res.stderr)

print(f"\n{fails} failure(s)")
sys.exit(1 if fails else 0)
