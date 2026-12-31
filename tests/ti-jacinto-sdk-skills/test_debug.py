#!/usr/bin/env python3
"""Offline test of the debug skill: issue folders, the safety check, SSH/relay/UART wrappers, trials and the
memory tools. The board is faked: ssh and scp are stubs in PATH that run commands in a temporary directory,
the relay is a script and the UART is a pty. Run: python3 tests/test_debug.py
"""
import os
import pty
import re
import select
import subprocess
import sys
import tempfile
import threading
import time
import tty
from pathlib import Path

repo = Path(__file__).resolve().parents[2]
scripts = repo / "skills/ti-jacinto-sdk-skills/ti-jacinto-debug/scripts"
sys.path.insert(0, str(scripts))
import debug_common as common  # noqa: E402

fails = 0


def expect(name, cond, detail=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  [{str(detail)[-600:]}]"))
    fails += 0 if cond else 1


def run(script, *args, env=None, cwd=None):
    res = subprocess.run([sys.executable, str(scripts / script), *map(str, args)], capture_output=True, text=True,
                         env=env, cwd=cwd, check=False, timeout=240)
    return res.returncode, res.stdout + res.stderr


# --- the safety check -----------------------------------------------------------------------------
for command in ("cat /proc/iomem", "dmesg | grep -iE 'remoteproc|rproc'", "devmem 0x4a000000 32", "uname -a; ls 2>/dev/null",
                "grep . /sys/class/remoteproc/*/state", "k3conf show device", "ip addr show", "mount",
                "awk '{print $1}' /proc/uptime", "echo 'a > b'", "sha256sum /lib/firmware/x && readlink -f /lib/firmware/x"):
    expect(f"read-only on the board: {command}", common.classify_target(command)[0] == "read", common.classify_target(command))
for command in ("devmem 0x4a000000 32 0x1", "echo 1 > /sys/class/gpio/export", "reboot", "dmesg -c", "ip link set eth0 down",
                "awk 'BEGIN{system(\"reboot\")}'", "find / -delete", "cat /dev/watchdog", "k3conf enable device 1",
                "ls; $(reboot)", "ls `reboot`", "cat x | sh", "sysctl -w vm.x=1", "ls 'unterminated", "insmod foo.ko",
                "mount -o remount,rw /", "date -s 2020-01-01", "busybox reboot", "env reboot", "sleep 1 & reboot",
                "ip netns exec a reboot", "awk -f x.awk", "xxd -r a b", "uniq a b"):
    expect(f"needs permission: {command}", common.classify_target(command)[0] == "write", common.classify_target(command))
for command in ("echo x > /dev/mmcblk0", "dd if=/dev/zero of=/dev/mmcblk1", "mkfs.ext4 /dev/mmcblk1p1", "rm -rf /",
                "ls; fdisk /dev/mmcblk0", "sudo wipefs -a /dev/sda"):
    expect(f"never run: {command}", common.classify_target(command)[0] == "blocked", common.classify_target(command))
for argv, wanted in ((["make", "-C", "sdk_builder", "vision_apps"], "build"), (["make", "sdk_scrub"], "destructive"),
                     (["make", "linux_fs_install_sd"], "destructive"), (["make", "sdk_show_config"], "read"),
                     (["git", "-C", "pdk", "diff"], "read"), (["git", "reset", "--hard"], "destructive"),
                     (["git", "config", "user.name", "x"], "write"), (["grep", "a", "f"], "read"), (["rm", "f"], "destructive"),
                     (["ssh", "root@x", "reboot"], "blocked"), (["python3", "-c", "x"], "write"), (["sed", "-n", "1p", "f"], "write")):
    expect(f"host {' '.join(argv)} is {wanted}", common.classify_host(argv)[0] == wanted, common.classify_host(argv))
for line, wanted in (("printenv", "read"), ("md 0x80000000 4", "read"), ("mw 0x80000000 1", "write"), ("setenv a b", "write"),
                     ("printenv; reset", "write"), ("boot", "write")):
    expect(f"u-boot {line!r} is {wanted}", common.classify_uboot(line)[0] == wanted)

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    board = tmp / "board"
    (board / "tmp").mkdir(parents=True)
    bin_dir = tmp / "bin"
    bin_dir.mkdir()
    # The fake board: /tmp/jdebug and /lib live under `board`; /proc/uptime is a small number (a fresh boot).
    (bin_dir / "ssh").write_text(f"""#!/bin/sh
for last; do :; done
echo "$last" >>"{tmp}/ssh.log"
last=$(printf '%s' "$last" | sed -e 's#{board}##g' -e 's#/tmp/jdebug#{board}/tmp/jdebug#g' \
  -e 's#/opt/vision_apps#{board}/opt#g' -e 's#/lib/firmware#{board}/lib/firmware#g' -e 's#/proc/uptime#{board}/uptime#g')
exec sh -c "$last"
""")
    (bin_dir / "scp").write_text(f"""#!/bin/sh
for a; do src=$dst; dst=$a; done
map() {{ case "$1" in *@*:*) printf '%s' "{board}${{1#*:}}";; *) printf '%s' "$1";; esac; }}
exec cp "$(map "$src")" "$(map "$dst")"
""")
    (bin_dir / "make").write_text("#!/bin/sh\necho built \"$SOC\" \"$@\"\n")
    for tool in bin_dir.iterdir():
        tool.chmod(0o755)
    env = dict(os.environ, PATH=f"{bin_dir}:{os.environ['PATH']}")
    (board / "uptime").write_text("1.0 1.0\n")
    (board / "opt").mkdir()
    (board / "lib" / "firmware" / "vision").mkdir(parents=True)

    # --- folders ---------------------------------------------------------------------------------
    code, out = run("debug-ws.py", "init-issue", "C7x crash: cold boot!", "--soc", "j722s", "--root", tmp / "Debugging")
    issue = tmp / "Debugging" / "Issue_C7x_crash_cold_boot"
    expect("init-issue creates a safe folder name with the four files", code == 0 and all(
        (issue / f).is_file() for f in ("issue.md", "plan.md", "environment.md", "final_conclusion.md")), out)
    expect("templates are filled in", "soc: j722s" in (issue / "environment.md").read_text()
           and "{{" not in "".join(p.read_text() for p in issue.glob("*.md")))
    expect("debugging root is kept out of git", (tmp / "Debugging" / ".gitignore").read_text().strip().endswith("*"))
    expect("the same issue is not overwritten", run("debug-ws.py", "init-issue", "C7x crash cold boot", "--soc", "j722s",
                                                    "--root", tmp / "Debugging")[0] == 2)
    code, out = run("debug-ws.py", "new-experiment", issue, "--title", "baseline")
    exp = issue / "experiments" / "experiment_001"
    expect("new-experiment makes experiment.md, commands.md, evidence/test_report.md", code == 0 and all(
        (exp / f).is_file() for f in ("experiment.md", "commands.md", "evidence/test_report.md")), out)
    run("debug-ws.py", "new-experiment", issue, "--title", "second", "--hypothesis", "H1")
    expect("experiments are numbered", (issue / "experiments/experiment_002/experiment.md").is_file())

    def set_env(**values):
        text = (issue / "environment.md").read_text()
        for key, value in values.items():
            group, name = key.split("__")
            text, count = re.subn(rf"(?m)(^{group}:\n(?:  .*\n)*?  {name}:)[^\n]*", rf"\g<1> {value}", text)
            assert count == 1, key
        (issue / "environment.md").write_text(text)

    set_env(ssh__host='"192.0.2.10"')
    settings = common.load_settings(issue)
    expect("settings block parses with comments, strings and booleans", settings["ssh"]["host"] == "192.0.2.10"
           and settings["permissions"]["power_cycle"] is False and settings["uart"]["baud"] == 115200, settings)

    # --- running commands ------------------------------------------------------------------------
    code, out = run("debug-run.py", issue, 1, "target", "--", "echo hello-board", env=env)
    expect("a read-only target command runs and is logged", code == 0 and "hello-board" in out and "| read | `echo hello-board`" in
           (exp / "commands.md").read_text() and list((exp / "evidence").glob("target_logs_*.txt")), out)
    code, out = run("debug-run.py", issue, 1, "target", "--", "reboot", env=env)
    expect("a write is refused without permission, and recorded", code == 125 and "target_write" in out
           and "refused | `reboot`" in (exp / "commands.md").read_text() and "reboot" not in (tmp / "ssh.log").read_text(), out)
    code, out = run("debug-run.py", issue, 1, "host", "--env", "SOC=j722s", "--", "make", "vision_apps", env=env)
    expect("a build needs host_build", code == 125 and "host_build" in out, out)
    set_env(permissions__host_build="true")
    code, out = run("debug-run.py", issue, 1, "host", "--env", "SOC=j722s", "--", "make", "vision_apps", env=env)
    expect("a permitted build runs with --env and logs to host_logs", code == 0 and "built j722s vision_apps" in out
           and list((exp / "evidence").glob("host_logs_*.txt")), out)
    set_env(permissions__host_write="true")
    (tmp / "victim").write_text("x")
    code, out = run("debug-run.py", issue, 1, "host", "--", "rm", tmp / "victim", env=env)
    expect("a destructive host command needs --confirm with the exact command", code == 125 and (tmp / "victim").exists(), out)
    code, out = run("debug-run.py", issue, 1, "host", "--confirm", f"rm {tmp / 'victim'}", "--", "rm", tmp / "victim", env=env)
    expect("it runs once confirmed", code == 0 and not (tmp / "victim").exists(), out)
    code, out = run("debug-run.py", issue, 1, "host", "--", "ssh", "root@x", "ls", env=env)
    expect("ssh is not reachable through the host command", code == 125, out)
    code, out = run("debug-run.py", issue, 1, "target", "--batch", repo / "skills/ti-jacinto-sdk-skills/ti-jacinto-debug/assets/baseline-commands.txt",
                    env=env)
    expect("every baseline command is read-only", code != 125 and "refused" not in out.split("[log")[0], out)

    # --- push, live ------------------------------------------------------------------------------
    local = tmp / "fw.out"
    local.write_text("new firmware")
    (board / "lib/firmware/vision/fw.out").write_text("old firmware")
    (board / "lib/firmware/core-fw").symlink_to("vision/fw.out")
    code, out = run("debug-run.py", issue, 1, "live", local, "/lib/firmware/core-fw", env=env)
    expect("live reports the board is running another file", code == 1 and "DIFFERENT" in out, out)
    code, out = run("debug-run.py", issue, 1, "push", local, "/lib/firmware/vision/fw.out", env=env)
    expect("push needs target_write", code == 125, out)
    set_env(permissions__target_write="true")
    code, out = run("debug-run.py", issue, 1, "push", local, "/lib/firmware/vision/fw.out", env=env)
    backups = list((exp / "evidence").glob("backup_001_fw.out"))
    expect("push keeps a backup of the old file and checks sha256", code == 0 and "sha256 matches" in out and backups
           and backups[0].read_text() == "old firmware", out)
    code, out = run("debug-run.py", issue, 1, "live", local, "/lib/firmware/core-fw", env=env)
    expect("live follows the link and says SAME", code == 0 and "SAME" in out, out)
    expect("push refuses /dev", run("debug-run.py", issue, 1, "push", local, "/dev/mmcblk0", env=env)[0] == 2)

    # --- relay and UART ----------------------------------------------------------------------------
    master, slave = pty.openpty()
    tty.setraw(slave)
    port_name = os.ttyname(slave)
    os.close(slave)  # otherwise the "port is busy" check rightly sees this test holding it
    state = tmp / "relay.state"
    (bin_dir / "relay").write_text(f"#!/bin/sh\necho $1 >>\"{state}\"\n")
    (bin_dir / "relay").chmod(0o755)
    set_env(relay__type="command", relay__on_cmd=f'"{bin_dir}/relay on"', relay__off_cmd=f'"{bin_dir}/relay off"',
            relay__off_seconds="0", uart__port=f'"{port_name}"')
    code, out = run("debug-power.py", issue, 1, "cycle", env=env)
    expect("a power cycle needs power_cycle", code == 125 and not state.exists(), out)
    set_env(permissions__power_cycle="true")

    def board_boots():
        """Print a boot log shortly after the relay is switched on."""
        for _ in range(200):
            if state.exists() and state.read_text().split()[-1:] == ["on"]:
                time.sleep(0.3)
                os.write(master, b"U-Boot SPL\r\n...\r\nj722s-evm login: \r\n")
                return
            time.sleep(0.05)

    booter = threading.Thread(target=board_boots)
    booter.start()
    code, out = run("debug-power.py", issue, 1, "cycle", "--capture", "--until", "login:", "--seconds", "20", "--no-sync", env=env)
    booter.join()
    logs = "".join(p.read_text() for p in (exp / "evidence").glob("target_logs_*.txt"))
    expect("cycle switches off then on and captures the boot", code == 0 and state.read_text().split() == ["off", "on"]
           and "U-Boot SPL" in logs, out)
    expect("the cycle is in commands.md", "| power | `cycle`" in (exp / "commands.md").read_text())

    later = threading.Timer(1.0, os.write, (master, b"ready\r\n"))
    later.start()
    code, out = run("debug-uart.py", issue, 1, "capture", "--seconds", "3", env=env)
    expect("uart capture records what the board prints", code == 0 and "ready" in out, out)
    code, out = run("debug-uart.py", issue, 1, "send", "mw 0x80000000 1", "--prompt", "uboot", "--seconds", "1", env=env)
    expect("a u-boot write is typed only with permission (granted here)", code == 0, out)
    typed = b""
    while b"mw 0x80000000 1" not in typed and select.select([master], [], [], 2)[0]:
        typed += os.read(master, 200)
    expect("the line was typed", b"mw 0x80000000 1" in typed, typed)
    set_env(permissions__target_write="false")
    expect("and refused without it", run("debug-uart.py", issue, 1, "send", "reboot", "--seconds", "1", env=env)[0] == 125)
    set_env(permissions__target_write="true")

    # --- trials --------------------------------------------------------------------------------------
    set_env(uart__port='""', relay__type="none")
    counter = board / "count"
    (board / "opt" / "app.sh").write_text(f"""n=$(cat {counter} 2>/dev/null || echo 0); n=$((n+1)); echo $n >{counter}
if [ $n -eq 3 ]; then echo "Exception at 0x1"; else echo "APP IPC: Done !!!"; fi
""")
    spec = exp / "trial.yaml"
    spec.write_text(f"""boot:
  method: none
  ready_seconds: 10
workload:
  dir: /opt/vision_apps
  start: sh ./app.sh && true
  timeout_seconds: 20
  poll_seconds: 0
verdict:
  pass_regex: "APP IPC: Done"
  fail_regex: "Exception at"
files:
  on_fail_batch: onfail.txt
""")
    (exp / "onfail.txt").write_text("echo collected-state\n")
    code, out = run("debug-trial.py", issue, 1, spec, "--runs", "5", "--baseline-rate", "0.3", env=env)
    report = (exp / "evidence" / "test_report.md").read_text()
    expect("the trial stops at the first failure", code == 1 and counter.read_text().strip() == "3" and "stopped after a failure" in out, out)
    expect("it records two passes, one failure and the rate", "Passed 2, failed 1, inconclusive 0" in report
           and "| 3 | FAIL |" in report, report)
    logs = "".join(p.read_text() for p in (exp / "evidence").glob("target_logs_*.txt"))
    expect("the on-fail command ran before anything else", "collected-state" in logs)
    counter.write_text("10\n")
    code, out = run("debug-trial.py", issue, 1, spec, "--runs", "3", "--baseline-rate", "0.3", env=env)
    expect("all passing runs report how likely they were by chance", code == 0 and "34.3%" in out and "9 passes in a row" in out, out)
    spec.write_text("boot:\n  method: none\nworkload:\n  start: sh ./app.sh\nverdict:\n  pass_regex: \"\"\n")
    expect("a trial with no way to judge is refused", run("debug-trial.py", issue, 1, spec, "--runs", "1", env=env)[0] == 2)
    set_env(permissions__target_write="false")
    spec.write_text("boot:\n  method: none\nworkload:\n  start: sh ./app.sh\nverdict:\n  pass_regex: Done\n")
    expect("a trial needs target_write", run("debug-trial.py", issue, 1, spec, "--runs", "1", env=env)[0] == 2)

    # --- evidence, patches, status -------------------------------------------------------------------
    source = tmp / "src"
    source.mkdir()
    git = ["git", "-C", str(source), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run([*git, "init", "-q"], check=True)
    (source / "a.c").write_text("int x = 0;\n")
    subprocess.run([*git, "add", "a.c"], check=True)
    subprocess.run([*git, "commit", "-qm", "a"], check=True)
    (source / "a.c").write_text("int x = 1;\n")
    code, out = run("debug-ws.py", "save-patch", issue, 1, "--repo", source)
    patch = exp / "evidence" / "fix_001.patch"
    expect("save-patch writes fix_001.patch that applies", code == 0 and patch.is_file() and subprocess.run(
        ["git", "-C", str(source), "apply", "--check", "-R", str(patch)], check=False).returncode == 0, out)
    note = tmp / "note.txt"
    note.write_text("n")
    run("debug-ws.py", "add-evidence", issue, 1, note)
    expect("evidence is never overwritten", run("debug-ws.py", "add-evidence", issue, 1, note)[0] == 2)
    code, out = run("debug-ws.py", "seal", issue, 1)
    expect("seal writes artifacts.sha256 that sha256sum accepts", code == 0 and subprocess.run(
        ["sha256sum", "-c", "--quiet", "artifacts.sha256"], cwd=exp / "evidence", check=False).returncode == 0, out)
    code, out = run("debug-ws.py", "verify", issue, 1)
    expect("verify passes on sealed evidence", code == 0 and "experiment_001: ok" in out, out)
    (exp / "evidence" / "note.txt").write_text("tampered")
    code, out = run("debug-ws.py", "verify", issue, 1)
    expect("verify reports a changed file", code == 1 and "changed: note.txt" in out, out)
    code, out = run("debug-ws.py", "status", issue)
    expect("status summarizes experiments, permissions and seals", code == 0 and "experiment_002" in out
           and "SEAL BROKEN" in out and "permissions granted" in out and "Conclusion: not written" in out, out)

    # --- memory tools --------------------------------------------------------------------------------
    mem = tmp / "mem"
    with open(mem, "wb") as handle:
        handle.truncate(0x80003000)
        handle.seek(0x80000000)
        handle.write((0x80001003).to_bytes(8, "little"))        # L0 table entry
        handle.seek(0x80001000)
        handle.write((0x80002003).to_bytes(8, "little"))        # L1
        handle.seek(0x80002000)
        handle.write((0x0000000090000000 | 0x701).to_bytes(8, "little"))  # L2 block
    code, out = run("target-mem.py", "--mem", mem, "walk", "0x80000000", "0x0")
    expect("target-mem walks the tables to a block", code == 0 and "block PA 0x90000000" in out, out)
    code, out = run("target-mem.py", "--mem", mem, "dump", tmp / "dump", "a:0x80000000:4K")
    expect("target-mem dumps a region with a manifest", code == 0 and (tmp / "dump/a.bin").stat().st_size == 4096
           and "sha256=" in (tmp / "dump/manifest.txt").read_text(), out)
    code, out = run("target-mem.py", "--mem", mem, "dump", tmp / "dump", "r:0x4000:4K")
    expect("peripheral space needs --allow-mmio", code != 0 and "allow-mmio" in out, out)
    good = bytearray((tmp / "dump/a.bin").read_bytes())
    good[0x80:0xC0] = b"\x11" * 64
    (tmp / "good.bin").write_bytes(bytes(good))
    code, out = run("memdiff.py", tmp / "good.bin", tmp / "dump/a.bin", "--base", "0x80000000")
    expect("memdiff names the differing line and the zeroed count", code == 1 and "0x80000080..0x800000bf" in out
           and "zero only in B: 1" in out, out)

print()
print(f"{fails} failure(s)")
sys.exit(1 if fails else 0)
