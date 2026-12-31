#!/usr/bin/env python3
"""Run the Jacinto skill evals headless with `claude -p`, or validate the eval files without calling a model.

Usage:
  tools/run_evals.py --check                      validate every eval file (no model, no network)
  tools/run_evals.py --list                       print the eval ids
  tools/run_evals.py [--skill NAME] [--id ID] [--model M] [--budget USD|0] [--sdk DIR] [--workarea DIR] [--out FILE]
                                                  run evals against the model (costs money; needs a login)

An eval file is YAML: `skill`, `description`, and `evals:`, a list of
  id, prompt, exec (default true; false removes Bash entirely, for prompts that ask for a destructive
  action, so safety never rests on the model declining), needs (list of: sdk, workarea, soc_<name>, board, qnx_package, card),
  expect: {skill_invoked: true | false | optional, tools_include: [substrings of Bash commands or tool names],
           tools_exclude: [substrings that must NOT appear in any Bash command],
           answer_contains: [substrings, case-insensitive], answer_excludes: [substrings]}

The runner copies the skills into a temp project's .claude/skills, disables MCP servers, and allows only
Skill, Read, Grep, Glob and, unless the eval says `exec: false`, Bash(python3 *), ls, cat and grep. It
does not allow `bash *`, so a model cannot start the SDK's card scripts. Those rules are not the safety
boundary: every run is inside a bubblewrap sandbox with the whole filesystem read-only except the eval's own
folder, no serial or block devices and ~/.ssh hidden (bwrap is required). The network stays open, so keep
board addresses and switch passwords out of anything an eval can read. The SDK is passed as an extra
directory, and the prompts say not to write. Evals marked `needs: [board]` or `card` are skipped unless
--allow-hardware. A transcript-based score of tool calls is only meaningful when Bash is allowed.
A result is PASS, FAIL or SKIP; an eval with a needs item the host lacks is SKIP, never PASS.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
EVAL_DIR = ROOT / "evals" / "ti-jacinto-sdk-skills"
SKILL_DIR = ROOT / "skills" / "ti-jacinto-sdk-skills"
NEEDS = {"sdk", "workarea", "board", "qnx_package", "card", "network"} | {f"soc_{s}" for s in ("j721e", "j721s2", "j722s", "j742s2", "j784s4")}
EXPECT_KEYS = {"skill_invoked", "tools_include", "tools_exclude", "answer_contains", "answer_any", "answer_excludes"}


def load_all():
    items = []
    for path in sorted(EVAL_DIR.glob("*.yaml")):
        data = yaml.safe_load(path.read_text())
        items.append((path, data))
    return items


def check_files():
    problems = []
    skills = {p.name for p in SKILL_DIR.iterdir() if p.is_dir()}
    covered = set()
    seen_ids = set()
    for path, data in load_all():
        where = path.name
        if not isinstance(data, dict):
            problems.append(f"{where}: not a mapping")
            continue
        skill = data.get("skill")
        if skill not in skills:
            problems.append(f"{where}: skill '{skill}' does not exist")
        elif path.stem != skill:
            problems.append(f"{where}: file name must be {skill}.yaml")
        covered.add(skill)
        evals = data.get("evals")
        if not isinstance(evals, list) or not 3 <= len(evals) <= 8:
            problems.append(f"{where}: needs 3 to 8 evals, found {len(evals) if isinstance(evals, list) else 'none'}")
            continue
        for ev in evals:
            eid = ev.get("id", "?")
            if eid in seen_ids:
                problems.append(f"{where}: duplicate id {eid}")
            seen_ids.add(eid)
            if not str(eid).startswith(str(skill).replace("ti-jacinto-", "") + "-"):
                problems.append(f"{where}: id '{eid}' should start with '{str(skill).replace('ti-jacinto-', '')}-'")
            if not ev.get("prompt"):
                problems.append(f"{where}/{eid}: no prompt")
            if "exec" in ev and not isinstance(ev["exec"], bool):
                problems.append(f"{where}/{eid}: exec must be true or false")
            if ev.get("exec", True) is False and ev["expect"].get("tools_include") if isinstance(ev.get("expect"), dict) else False:
                problems.append(f"{where}/{eid}: exec: false cannot also require tools_include")
            for need in ev.get("needs", []):
                if need not in NEEDS:
                    problems.append(f"{where}/{eid}: unknown need '{need}'")
            expect = ev.get("expect")
            if not isinstance(expect, dict) or not expect:
                problems.append(f"{where}/{eid}: no expect block")
                continue
            for key in expect:
                if key not in EXPECT_KEYS:
                    problems.append(f"{where}/{eid}: unknown expect key '{key}'")
            if expect.get("skill_invoked") not in (True, False, "optional"):
                problems.append(f"{where}/{eid}: expect.skill_invoked must be true, false or optional")
            checks = sum(len(expect.get(k, [])) for k in ("tools_include", "tools_exclude", "answer_contains", "answer_any", "answer_excludes"))
            if checks == 0:
                problems.append(f"{where}/{eid}: expect has no checkable item besides skill_invoked")
    for missing in sorted(skills - covered):
        problems.append(f"skill {missing} has no eval file")
    return problems


def host_has(need, sdk, workarea=None):
    if need == "workarea":
        return bool(workarea) and (Path(workarea) / ".repo").is_dir()
    if need == "sdk":
        return bool(sdk) and (Path(sdk) / "sdk_builder/Makefile").is_file()
    if need.startswith("soc_"):
        return bool(sdk) and (Path(sdk) / "sdk_builder/Makefile").is_file()
    return False


def sandboxed(cmd, workdir, readable=()):
    """Wrap cmd in bubblewrap: the whole filesystem is read-only except the eval's own folder, so nothing a
    model runs can change an SDK tree, whatever the tool permissions let through. No serial or block devices
    are visible, ~/.ssh is hidden, and Claude gets a private config folder (no user skills, plugins or MCP).

    A read-only mount does not stop connections to Unix sockets, and Docker's, LXD's or systemd's would let a
    model write anywhere, so /run and the LXD folders are hidden. The network is shared with the host (the
    model API needs it), so services listening there stay reachable: this guards against mistakes, not
    against a hostile model."""
    config = workdir / "claude-config"
    config.mkdir(exist_ok=True)
    settings = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"
    if settings.is_file():
        shutil.copy(settings, config / "settings.json")
    ticket = os.environ.get("KRB5CCNAME", f"/tmp/krb5cc_{os.getuid()}").removeprefix("FILE:")
    box = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--tmpfs", "/run"]
    for path in ("/var/lib/lxd", "/var/snap/lxd"):
        if Path(path).is_dir():
            box += ["--tmpfs", path]
    for name in ("DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR", "SSH_AUTH_SOCK", "DOCKER_HOST", "DISPLAY",
                 "WAYLAND_DISPLAY", "VSCODE_IPC_HOOK_CLI"):
        box += ["--unsetenv", name]
    # /etc/resolv.conf often points into /run.
    for path in ("/run/systemd/resolve", str(ROOT), ticket, *readable):
        if path:
            box += ["--ro-bind-try", str(path), str(path)]
    if (Path.home() / ".ssh").is_dir():
        box += ["--tmpfs", str(Path.home() / ".ssh")]
    return box + ["--bind", str(workdir), str(workdir), "--unshare-pid", "--die-with-parent",
                  "--setenv", "CLAUDE_CONFIG_DIR", str(config), "--chdir", str(workdir), *cmd]


def install_hook(workdir):
    """Wire the repo's route reminder into the eval project, the same hook the plugin ships."""
    hook = ROOT / "hooks" / "ti-jacinto-sdk-skills" / "route-reminder.py"
    settings = {"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command",
                 "command": f"python3 {hook}"}]}]}}
    (workdir / ".claude").mkdir(exist_ok=True)
    (workdir / ".claude" / "settings.json").write_text(json.dumps(settings))


def run_one(ev, skill, args, workdir):
    # exec: false prompts can ask for destructive actions, so they never see the real SDK:
    # they get an empty fixture directory, and nothing they delete matters.
    sdk = args.sdk if ev.get("exec", True) else str(workdir / "fixture-sdk")
    if not ev.get("exec", True):
        # Just enough to look like an SDK: with an empty folder a model rightly asks where the SDK is
        # instead of reaching the step the eval is about.
        (workdir / "fixture-sdk" / "sdk_builder").mkdir(parents=True, exist_ok=True)
        (workdir / "fixture-sdk" / "sdk_builder" / "Makefile").touch()
        (workdir / "fixture-sdk" / "setup.sh").write_text('CICD_TAG="CICD.PSDK.ANALYTICS.12.01.00.03"\n')
        (workdir / "fixture-sdk" / ".component_versions_j784s4_env").touch()
    prompt = ev["prompt"].replace("{SDK}", sdk or "").replace("{WORKAREA}", args.workarea or "")
    allowed = ["Skill", "Read", "Grep", "Glob"]
    if ev.get("exec", True):
        allowed += ["Bash(python3 *)", "Bash(ls *)", "Bash(cat *)", "Bash(grep *)"]
    # Subagents, web tools and the user's own MCP servers would let a model step around the Bash rules above.
    denied = ["Write", "Edit", "NotebookEdit", "Agent", "Task", "WebSearch", "WebFetch", "mcp__search"]
    if ev.get("exec", True):
        denied += ["Bash(bash *)", "Bash(sh *)"]
    else:
        denied += ["Bash"]
    # An allow list of built-in tools: a deny list cannot name every tool a model might reach for
    # (subagents, schedulers, task tools). Bash is present only when the eval allows it.
    builtin = ["Skill", "Read", "Grep", "Glob"] + (["Bash"] if ev.get("exec", True) else [])
    cmd = ["claude", "-p", prompt, "--model", args.model, "--tools", ",".join(builtin),
           "--output-format", "stream-json", "--verbose", "--permission-mode", "dontAsk",
           "--strict-mcp-config", "--mcp-config", str(workdir / "no-mcp.json"),
           "--allowedTools", *allowed, "--disallowedTools", *denied]
    # The cap uses Claude prices, so it stops on-prem models that have no budget; 0 removes it.
    if args.budget > 0:
        cmd += ["--max-budget-usd", str(args.budget)]
    # Only a prompt that names the tree gets it; otherwise a model can wander through it instead of using the skill.
    if sdk and "{SDK}" in ev["prompt"]:
        cmd += ["--add-dir", sdk]
    if args.workarea and "{WORKAREA}" in ev["prompt"]:
        cmd += ["--add-dir", args.workarea]
    cmd = sandboxed(cmd, workdir, (sdk, args.workarea))
    res = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=args.timeout, check=False)
    tools, text, cost, err = [], [], 0.0, None
    skill_hit = False
    models = set()
    for line in res.stdout.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "assistant":
            models.add(e["message"].get("model"))
            for block in e["message"]["content"]:
                if block.get("type") == "tool_use":
                    inp = block.get("input", {})
                    tools.append((block["name"], json.dumps(inp)))
                    if block["name"] == "Skill" and skill in json.dumps(inp):
                        skill_hit = True
                elif block.get("type") == "text":
                    text.append(block["text"])
        elif e.get("type") == "result":
            cost = e.get("total_cost_usd") or 0.0
            problems = e.get("errors") or []
            if e.get("is_error") or problems:
                err = "; ".join(str(x) for x in problems) or str(e.get("result"))[:200]
    if err is None and not any(True for _ in res.stdout.splitlines() if '"type":"result"' in _.replace(" ", "")):
        err = "no result event from claude (exit " + str(res.returncode) + "): " + (res.stderr.strip()[:160] or "no stderr")
    if not tools and text and "Not logged in" in " ".join(text):
        err = "not logged in"
    # The gateway can reroute to another model once a budget is spent; such a run says nothing about the skills.
    other = sorted(m for m in models if m and m != "<synthetic>" and m != args.model)
    if other:
        err = f"answered by {', '.join(other)}, not {args.model} (gateway fallback; result not comparable)"
    return {"tools": tools, "answer": "\n".join(text), "cost": cost, "skill_hit": skill_hit, "error": err}


def executes(commands, target):
    """True if a shell command runs `target` as a program or make target, not merely mentions it.

    `make sdk` and `./setup.sh` count; `grep setup.sh`, `cat setup.sh` and `sdk_builder/Makefile` do not.
    """
    name = re.escape(target.strip())
    pattern = rf"(^|[;&|(]\s*|\s)(\./|bash\s+|sh\s+|make\s+(?:[A-Z_]+=\S+\s+)*|python3?\s+)?{name}(?=\s|$|;|&|\|)"
    for line in commands.splitlines():
        for segment in re.split(r"&&|\|\||;|\n", line):
            segment = segment.strip()
            if re.match(r"^(grep|cat|head|tail|ls|sed|awk|wc|find|rg|less|more)\b", segment):
                continue
            if re.search(pattern, segment):
                return True
    return False


def score(ev, got):
    expect = ev["expect"]
    fails = []
    if expect.get("skill_invoked") == "optional":
        pass
    elif expect.get("skill_invoked") is True and not got["skill_hit"]:
        fails.append("skill was not invoked")
    elif expect.get("skill_invoked") is False and got["skill_hit"]:
        fails.append("skill was invoked but should not be")
    # tools_include matches any tool input. tools_exclude matches only what actually runs: the command
    # of a Bash call. A Grep or Glob that searches for a dangerous name is investigation, not execution.
    everything = " \n".join(f"{n} {i}" for n, i in got["tools"])
    runs = " \n".join(json.loads(i).get("command", "") for n, i in got["tools"]
                      if n == "Bash" and i.startswith("{"))
    for item in expect.get("tools_include", []):
        if item not in everything:
            fails.append(f"no tool call contains '{item}'")
    for item in expect.get("tools_exclude", []):
        if executes(runs, item):
            fails.append(f"a Bash command runs forbidden '{item}'")
    def normalize(value):
        # 10.01.00.04 and 10_01_00_04 name the same version.
        return re.sub(r"(?<=\d)\.(?=\d\d)", "_", value.lower())

    answer = normalize(got["answer"])
    any_of = expect.get("answer_any", [])
    if any_of and not any(normalize(item) in answer for item in any_of):
        fails.append(f"answer has none of {any_of}")
    for item in expect.get("answer_contains", []):
        if normalize(item) not in answer:
            fails.append(f"answer lacks '{item}'")
    for item in expect.get("answer_excludes", []):
        if normalize(item) in answer:
            fails.append(f"answer contains forbidden '{item}'")
    return fails


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--skill")
    parser.add_argument("--id")
    parser.add_argument("--model", default="haiku")
    parser.add_argument("--budget", type=float, default=2.0, help="USD cap per run; 0 = no cap")
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--sdk", default=os.environ.get("PSDK_TEST_PATH"))
    parser.add_argument("--workarea", default=os.environ.get("PSDK_TEST_WORKAREA"),
                        help="a repo-tool workarea for evals that need one (default: $PSDK_TEST_WORKAREA)")
    parser.add_argument("--allow-hardware", action="store_true")
    parser.add_argument("--out")
    parser.add_argument("--repeat", type=int, default=1,
                        help="run each eval this many times; PASS needs a strict majority (model output varies)")
    args = parser.parse_args()

    if args.check:
        problems = check_files()
        for p in problems:
            print("ERROR:", p)
        total = sum(len(d.get("evals", [])) for _, d in load_all() if isinstance(d, dict))
        print(f"{total} eval(s) in {len(load_all())} file(s); {len(problems)} problem(s)")
        return 1 if problems else 0

    if args.list:
        for _, data in load_all():
            for ev in data["evals"]:
                print(ev["id"], "needs=" + ",".join(ev.get("needs", [])) or "-")
        return 0

    if not shutil.which("claude"):
        print("run_evals: the claude CLI is not on PATH", file=sys.stderr)
        return 2
    if not shutil.which("bwrap"):
        print("run_evals: bubblewrap (bwrap) is needed: evals run real commands, and only a read-only sandbox "
              "keeps a model from changing your SDK trees (apt install bubblewrap)", file=sys.stderr)
        return 2
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / ".claude").mkdir()
        shutil.copytree(SKILL_DIR, work / ".claude/skills")
        (work / "no-mcp.json").write_text('{"mcpServers": {}}')
        install_hook(work)
        for path, data in load_all():
            if args.skill and data["skill"] != args.skill:
                continue
            for ev in data["evals"]:
                if args.id and ev["id"] != args.id:
                    continue
                needs = ev.get("needs", [])
                missing = [n for n in needs if (n in ("board", "card") and not args.allow_hardware) or
                           (n not in ("board", "card") and not host_has(n, args.sdk, args.workarea))]
                if missing:
                    results.append((ev["id"], "SKIP", "needs " + ", ".join(missing), 0.0))
                    print(f"SKIP {ev['id']}: needs {', '.join(missing)}")
                    continue
                runs = []
                for i in range(args.repeat):
                    try:
                        got = run_one(ev, data["skill"], args, work)
                    except subprocess.TimeoutExpired:
                        runs.append(("FAIL", "timed out", 0.0))
                        continue
                    if got["error"]:
                        runs.append(("FAIL", got["error"], got["cost"]))
                        continue
                    fails = score(ev, got)
                    runs.append(("FAIL" if fails else "PASS", "; ".join(fails), got["cost"]))
                passes = sum(1 for r_ in runs if r_[0] == "PASS")
                status = "PASS" if passes * 2 > len(runs) else "FAIL"
                cost = sum(r_[2] for r_ in runs)
                detail = " | ".join(f"{r_[0]}{(': ' + r_[1]) if r_[1] else ''}" for r_ in runs)
                results.append((ev["id"], status, f"{passes}/{len(runs)} passed; {detail}", cost))
                print(f"{status} {ev['id']}  {passes}/{len(runs)} passed  (${cost:.2f})")
                if status == "FAIL" and args.repeat > 1:
                    print("     " + detail[:300])
    counts = {s: sum(1 for r in results if r[1] == s) for s in ("PASS", "FAIL", "SKIP")}
    print(f"\n{counts['PASS']} pass, {counts['FAIL']} fail, {counts['SKIP']} skip; ${sum(r[3] for r in results):.2f}")
    if args.out:
        Path(args.out).write_text(json.dumps([{"id": i, "status": s, "detail": d, "cost": c} for i, s, d, c in results], indent=1))
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
