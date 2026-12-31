#!/usr/bin/env python3
"""Create and keep the debugging folder: issues, experiments, evidence and integrity.

  init-issue NAME --soc SOC [--title T] [--root DIR]   new Debugging/Issue_<name>/ from the templates
  new-experiment ISSUE --title T [--hypothesis H1]     next experiments/experiment_NNN/
  add-evidence ISSUE EXP FILE... [--as NAME]           copy files into the experiment's evidence/
  save-patch ISSUE EXP --repo DIR [--repo DIR]         git diff of each repository to fix_NNN.patch
  seal ISSUE EXP                                       write evidence/artifacts.sha256
  verify ISSUE [EXP]                                   check sealed files against artifacts.sha256
  status ISSUE                                         where the investigation stands

Writes only inside the issue folder. NAME is turned into a safe folder name. ISSUE is the path of an
Issue_<name> folder and EXP a number such as 1 or 001. DIR for --root defaults to ./Debugging.
"""
import argparse
import datetime
import re
import shutil
import subprocess
import sys
from pathlib import Path

from debug_common import (DebugError, experiment_dir, issue_dir, load_settings, new_log, next_index, render,
                          sha256_file, slugify)

SOCS = ("j721e", "j721s2", "j722s", "j742s2", "j784s4")
SEAL = "artifacts.sha256"


def today():
    return datetime.date.today().isoformat()


def cmd_init_issue(args):
    slug = slugify(args.name)
    if slug.lower().startswith("issue_"):
        slug = slug[6:]
    root = Path(args.root)
    issue = root / f"Issue_{slug}"
    if issue.exists():
        raise DebugError(f"{issue} exists; continue it (debug-ws.py status {issue}) or pick another name")
    (issue / "experiments").mkdir(parents=True)
    (issue / "attachments").mkdir()
    ignore = root / ".gitignore"
    if not ignore.exists():
        ignore.write_text("# Board logs can hold customer data: keep them out of git unless you mean to share them.\n*\n")
    values = {"ISSUE_TITLE": args.title or args.name, "ISSUE_FOLDER": issue.name, "DATE": today(), "SOC": args.soc}
    for name in ("issue.md", "plan.md", "environment.md", "final_conclusion.md"):
        (issue / name).write_text(render(name, values))
    print(issue)
    print("next: ask the user the questions in issue.md and environment.md, then write plan.md")


def cmd_new_experiment(args):
    issue = issue_dir(args.issue)
    number = next_index(issue / "experiments", r"experiment_(\d{3,})")
    exp = issue / "experiments" / f"experiment_{number:03d}"
    (exp / "evidence").mkdir(parents=True)
    values = {"NUMBER": f"{number:03d}", "TITLE": args.title, "ISSUE_FOLDER": issue.name, "DATE": today(),
              "HYPOTHESIS": args.hypothesis or ("baseline" if number == 1 else "<ID from plan.md>")}
    (exp / "experiment.md").write_text(render("experiment.md", values))
    (exp / "commands.md").write_text(render("commands.md", values))
    (exp / "evidence" / "test_report.md").write_text(render("test_report.md", values))
    print(exp)
    print("next: fill in the question, the prediction and the one change in experiment.md before running anything")


def evidence_dir(args):
    return experiment_dir(issue_dir(args.issue), args.experiment) / "evidence"


def cmd_add_evidence(args):
    evidence = evidence_dir(args)
    if args.as_name and len(args.files) != 1:
        raise DebugError("--as works with exactly one file")
    for source in map(Path, args.files):
        if not source.is_file():
            raise DebugError(f"{source} is not a file")
        name = Path(args.as_name or source.name).name
        target = evidence / name
        if target.exists() or name == SEAL:
            raise DebugError(f"{target} exists; evidence is never overwritten (use --as NAME)")
        shutil.copyfile(source, target)
        print(target)


def git(repo, *args):
    res = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=False)
    if res.returncode != 0:
        raise DebugError(f"git {' '.join(args)} failed in {repo}: {res.stderr.decode(errors='replace').strip()}")
    return res.stdout


def cmd_save_patch(args):
    evidence = evidence_dir(args)
    for repo in map(Path, args.repo):
        head = git(repo, "rev-parse", "HEAD").decode().strip()
        diff = git(repo, "diff", "--binary", "HEAD")
        untracked = git(repo, "ls-files", "--others", "--exclude-standard").decode().split("\n")
        untracked = [u for u in untracked if u]
        if not diff:
            print(f"{repo}: no changes against HEAD, no patch written", file=sys.stderr)
        else:
            number = next_index(evidence, r"fix_(\d{3,})\.patch")
            patch = evidence / f"fix_{number:03d}.patch"
            header = f"Repository: {repo.resolve()}\nBase commit: {head}\nApply in that repository with: git apply\n\n"
            patch.write_bytes(header.encode() + diff)
            print(patch)
        if untracked:
            print(f"warning: {repo}: {len(untracked)} untracked file(s) are not in the patch: "
                  f"{', '.join(untracked[:5])}; 'git add -N' them or copy them with add-evidence", file=sys.stderr)


def sealed_files(exp):
    evidence = exp / "evidence"
    files = sorted(p for p in evidence.rglob("*") if p.is_file() and p.name != SEAL)
    names = [p.relative_to(evidence).as_posix() for p in files]
    return names + [f"../{n}" for n in ("experiment.md", "commands.md") if (exp / n).is_file()]


def cmd_seal(args):
    exp = experiment_dir(issue_dir(args.issue), args.experiment)
    evidence = exp / "evidence"
    names = sealed_files(exp)
    (evidence / SEAL).write_text("".join(f"{sha256_file(evidence / n)}  {n}\n" for n in names))
    print(f"sealed {len(names)} file(s) in {evidence / SEAL}")


def check_seal(exp):
    """Return a list of problems, or None when the experiment was never sealed."""
    evidence = exp / "evidence"
    seal = evidence / SEAL
    if not seal.is_file():
        return None
    listed, problems = set(), []
    for line in seal.read_text().splitlines():
        digest, _, name = line.partition("  ")
        listed.add(name)
        if not (evidence / name).is_file():
            problems.append(f"missing: {name}")
        elif sha256_file(evidence / name) != digest:
            problems.append(f"changed: {name}")
    problems += [f"added after sealing: {n}" for n in sealed_files(exp) if n not in listed]
    return problems


def experiments_of(issue):
    return sorted(p for p in (issue / "experiments").glob("experiment_*") if p.is_dir())


def cmd_verify(args):
    issue = issue_dir(args.issue)
    exps = [experiment_dir(issue, args.experiment)] if args.experiment else experiments_of(issue)
    bad = 0
    for exp in exps:
        problems = check_seal(exp)
        if problems is None:
            print(f"{exp.name}: not sealed")
            bad += 1
        elif problems:
            bad += 1
            print(f"{exp.name}: " + "; ".join(problems))
        else:
            print(f"{exp.name}: ok")
    return 1 if bad else 0


def blank_prompts(path):
    """Count template prompts nobody answered: '- Something:' with nothing after the colon."""
    return len(re.findall(r"^\s*(?:- |\d+\.\s)[^\n|]*:[ \t]*$", path.read_text(), re.M))


def field(path, label):
    match = re.search(rf"^- {label}:\s*(.*?)\s*(?:<!--.*)?$", path.read_text(), re.M)
    return match.group(1) if match else ""


def hypotheses(plan):
    section = re.search(r"^## 3\. Hypotheses\n(.*?)(?=^## )", plan.read_text(), re.M | re.S)
    rows = []
    for line in (section.group(1) if section else "").splitlines():
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line)[1:-1]]
        if len(cells) >= 9 and re.fullmatch(r"H\d+\w*", cells[0]) and cells[1]:
            rows.append((cells[0], cells[-2] or "open", cells[1]))
    return rows


def cmd_status(args):
    issue = issue_dir(args.issue)
    print(f"== {issue.name}")
    print(f"status: {field(issue / 'issue.md', 'Status') or '?'}")
    print(f"unanswered prompts: issue.md {blank_prompts(issue / 'issue.md')}, "
          f"plan.md {blank_prompts(issue / 'plan.md')}")
    settings = load_settings(issue)
    ssh, uart, relay = (settings.get(k, {}) for k in ("ssh", "uart", "relay"))
    print(f"access: ssh {ssh.get('host') or 'not set'}; uart {uart.get('port') or 'not set'}; "
          f"relay {relay.get('type') or 'none'}")
    granted = [k for k, v in settings.get("permissions", {}).items() if v is True]
    print(f"permissions granted: {', '.join(granted) or 'none'}")
    print("== Hypotheses (plan.md)")
    for ident, state, text in hypotheses(issue / "plan.md") or [("-", "-", "none written yet")]:
        print(f"{ident:<5}{state:<12}{text[:90]}")
    print("== Experiments")
    exps = experiments_of(issue)
    if not exps:
        print("none yet")
    for exp in exps:
        md = exp / "experiment.md"
        title = re.search(r"^# (.*)$", md.read_text(), re.M)
        problems = check_seal(exp)
        sealed = "not sealed" if problems is None else "sealed" if not problems else "SEAL BROKEN"
        print(f"{exp.name}  verdict: {field(md, 'Verdict') or '?':<14}{sealed:<12}{title.group(1) if title else ''}")
    conclusion = field(issue / "final_conclusion.md", "Outcome")
    print(f"== Conclusion: {'not written' if conclusion.startswith('<') else conclusion}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init-issue")
    p.add_argument("name")
    p.add_argument("--soc", required=True, choices=SOCS)
    p.add_argument("--title")
    p.add_argument("--root", default="Debugging")
    p.set_defaults(func=cmd_init_issue)
    p = sub.add_parser("new-experiment")
    p.add_argument("issue")
    p.add_argument("--title", required=True)
    p.add_argument("--hypothesis")
    p.set_defaults(func=cmd_new_experiment)
    p = sub.add_parser("add-evidence")
    p.add_argument("issue")
    p.add_argument("experiment")
    p.add_argument("files", nargs="+")
    p.add_argument("--as", dest="as_name")
    p.set_defaults(func=cmd_add_evidence)
    p = sub.add_parser("save-patch")
    p.add_argument("issue")
    p.add_argument("experiment")
    p.add_argument("--repo", action="append", required=True)
    p.set_defaults(func=cmd_save_patch)
    p = sub.add_parser("seal")
    p.add_argument("issue")
    p.add_argument("experiment")
    p.set_defaults(func=cmd_seal)
    p = sub.add_parser("verify")
    p.add_argument("issue")
    p.add_argument("experiment", nargs="?")
    p.set_defaults(func=cmd_verify)
    p = sub.add_parser("status")
    p.add_argument("issue")
    p.set_defaults(func=cmd_status)
    args = parser.parse_args(argv)
    try:
        return args.func(args) or 0
    except (DebugError, OSError) as exc:
        print(f"debug-ws: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
