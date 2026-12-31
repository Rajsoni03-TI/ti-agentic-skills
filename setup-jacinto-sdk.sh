#!/usr/bin/env bash
# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026 Texas Instruments Incorporated
# Set up a workspace for the Jacinto SDK agent skills (Claude Code).
set -euo pipefail

prog="setup-jacinto-sdk.sh"

usage() {
    cat <<'USAGE'
Usage: ./setup-jacinto-sdk.sh --workspace DIR --soc SOC [options]

  --workspace DIR   Workspace to populate (created if missing) (required)
  --soc SOC         j721e | j721s2 | j722s | j742s2 | j784s4 (required)
  --track T         release | cicd | dev. release = packages from ti.com (any series), cicd = the
                    Processor-SDK-TDA checkout from github.com, dev = a workarea fetched with the
                    repo tool. Optional when --sdk is given or DIR is an existing workarea (detected)
  --series S        release track: the series to pin, for example 10_01_00 (default: the newest known)
  --hlos H          linux (default) | qnx
  --tag TAG         CICD tag, for example CICD.PSDK.ANALYTICS.12.01.00.01 (cicd track;
                    defaults to the newest tag this repo knows)
  --sdk DIR         Existing SDK tree (release RTOS tree, a Processor-SDK-TDA checkout or a
                    repo-tool workarea). Checked read-only and recorded in the profile
  --no-mcp          Do not write .mcp.json
  --install-mcp-deps  Create a virtualenv and pip install the docs MCP dependencies when
                    they are missing and uv is not installed (needs network; off by default)
  --force           Replace existing skills, profile and .mcp.json (the profile is backed up)
  -h, --help        Show this help

What it does:
  1. Copies every ti-jacinto-sdk-skills skill into DIR/.claude/skills
  2. Writes DIR/.claude/target-profile.yaml from the pinned version table
  3. Registers the ti-jacinto-sdk-docs MCP server in DIR/.mcp.json
It never downloads an SDK, runs a build, or touches anything outside DIR except an optional
virtualenv under ~/.cache with --install-mcp-deps.

Examples:
  ./setup-jacinto-sdk.sh --workspace ~/ws --soc j784s4 --track release
  ./setup-jacinto-sdk.sh --workspace ~/ws --soc j722s --sdk ~/Processor-SDK-TDA
  ./setup-jacinto-sdk.sh            (no --workspace: asks for a fresh or a dev workarea)

A dev workarea is an existing repo-tool workarea (a folder with .repo/). It is never created, it is
searched for an SDK tree (the folder itself, then its direct subfolders), its existing files are kept,
and the workspace is marked as the dev flow (track: dev) in the target profile. Running the script on
any existing repo-tool workarea, with or without the menu, marks it the same way.
USAGE
}

die() {
    echo "$prog: $*" >&2
    exit 2
}

need_value() {
    [[ $# -ge 2 && -n "$2" && "$2" != -* ]] || die "$1 needs a value (got '${2:-}')"
}

# Prompt on stdin and set REPLY; an empty answer takes the default.
ask() {
    local answer
    read -r -p "$1" answer \
        || die "no answer on stdin; pass --workspace and the other options instead"
    REPLY="${answer:-${2:-}}"
}

# Menu used when no --workspace is given: a fresh workarea or an existing dev workarea.
choose_workarea() {
    local found=() c i=1
    echo "$prog: choose a workarea" >&2
    echo "  1) fresh workarea: created if missing, SDK optional" >&2
    echo "  2) dev workarea: an existing folder used for development; its files are kept" >&2
    ask "Select 1 or 2: "
    case "$REPLY" in
        1) mode=fresh ;;
        2)
            mode=dev
            [[ $force -eq 0 ]] \
                || die "--force does not apply to a dev workarea; its existing files are kept"
            ;;
        *) die "choose 1 or 2, not '$REPLY'" ;;
    esac
    ask "Workspace path: "
    [[ -n "$REPLY" ]] || die "a workspace path is required"
    workspace="$REPLY"
    if [[ $mode == dev ]]; then
        [[ -d "$workspace" ]] || die "dev workarea '$workspace' does not exist"
        for c in "$workspace" "$workspace"/*/; do
            c="${c%/}"
            if [[ -f "$c/sdk_builder/Makefile" ]]; then found+=("$c"); fi
        done
        if [[ ${#found[@]} -eq 1 ]]; then
            sdk="${found[0]}"
            echo "$prog: found SDK tree $sdk" >&2
        elif [[ ${#found[@]} -gt 1 ]]; then
            echo "$prog: more than one SDK tree in $workspace:" >&2
            for c in "${found[@]}"; do
                echo "  $i) $c" >&2
                i=$((i + 1))
            done
            ask "Select the SDK tree number: "
            [[ "$REPLY" =~ ^[0-9]+$ && $REPLY -ge 1 && $REPLY -le ${#found[@]} ]] \
                || die "not a valid choice: '$REPLY'"
            sdk="${found[REPLY - 1]}"
        else
            echo "$prog: no SDK tree found in $workspace; continuing without one" >&2
        fi
    fi
    if [[ -z "$soc" ]]; then
        ask "SoC (j721e j721s2 j722s j742s2 j784s4): "
        soc="$REPLY"
    fi
    if [[ $mode == dev ]]; then
        [[ -z "$track" || "$track" == dev ]] \
            || die "a dev workarea is the dev flow; --track $track does not apply (use a fresh workarea)"
        track=dev
    elif [[ -z "$sdk" && -z "$track" ]]; then
        ask "SDK flow (release, cicd or dev): "
        track="$REPLY"
    fi
}

workspace="" soc="" track="" hlos="linux" tag="" sdk="" mode="fresh" series=""
no_mcp=0 install_deps=0 force=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --workspace) need_value "$@"; workspace=$2; shift 2 ;;
        --soc) need_value "$@"; soc=$2; shift 2 ;;
        --track) need_value "$@"; track=$2; shift 2 ;;
        --hlos) need_value "$@"; hlos=$2; shift 2 ;;
        --tag) need_value "$@"; tag=$2; shift 2 ;;
        --series) need_value "$@"; series=$2; shift 2 ;;
        --sdk) need_value "$@"; sdk=$2; shift 2 ;;
        --no-mcp) no_mcp=1; shift ;;
        --install-mcp-deps) install_deps=1; shift ;;
        --force) force=1; shift ;;
        -h | --help) usage; exit 0 ;;
        *) usage >&2; die "unknown argument: $1" ;;
    esac
done

if [[ -z "$workspace" ]]; then
    choose_workarea
fi
[[ -n "$soc" ]] || { usage >&2; die "--soc is required"; }

case "$soc" in
    j721e | j721s2 | j722s | j742s2 | j784s4) ;;
    *) die "unsupported --soc '$soc'; choose j721e, j721s2, j722s, j742s2 or j784s4" ;;
esac
case "$hlos" in
    linux | qnx) ;;
    *) die "--hlos must be linux or qnx" ;;
esac
case "$track" in
    "" | release | cicd | dev) ;;
    *) die "--track must be release, cicd or dev" ;;
esac
if [[ -n "$series" && ! "$series" =~ ^[0-9]{1,2}[._][0-9]{1,2}[._][0-9]{1,2}$ ]]; then
    die "--series '$series' is not a release series such as 10_01_00 or 10.1.0"
fi
if [[ -n "$tag" && ! "$tag" =~ ^CICD\.PSDK\.ANALYTICS\.[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    die "--tag '$tag' is not a CICD tag such as CICD.PSDK.ANALYTICS.12.01.00.01"
fi

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
skills_src="$repo/skills/ti-jacinto-sdk-skills"
shared="$repo/shared/ti-jacinto-sdk-skills"
server="$repo/mcp/jacinto-sdk-docs/server.py"
reqs="$repo/mcp/jacinto-sdk-docs/requirements.txt"

[[ -d "$skills_src" ]] || die "no skills found at $skills_src"
[[ -f "$shared/resolve-versions.py" ]] || die "missing $shared/resolve-versions.py"
command -v python3 >/dev/null 2>&1 || die "python3 is required"

# --- check the SDK tree (read-only) ------------------------------------------------------------
# An existing repo-tool workarea is the dev flow even when it was not named with --sdk.
if [[ -z "$sdk" && -d "$workspace/.repo" && -f "$workspace/sdk_builder/Makefile" ]]; then
    sdk="$workspace"
    echo "$prog: $workspace is a repo-tool workarea; using it as the SDK tree (dev flow)" >&2
fi
sdk_path=""
if [[ -n "$sdk" ]]; then
    [[ -d "$sdk" ]] || die "--sdk '$sdk' is not a directory"
    sdk_path="$(cd "$sdk" && pwd)"
    [[ -f "$sdk_path/sdk_builder/Makefile" ]] || die "$sdk_path has no sdk_builder/Makefile; pass the SDK root"
    detected=""
    if env_out="$(SOC="$soc" PSDK_PATH="$sdk_path" bash "$shared/jacinto-env.sh" 2>/dev/null)"; then
        detected="$(printf '%s\n' "$env_out" | sed -n 's/^JACINTO_TRACK=//p')"
    else
        # jacinto-env.sh exits non-zero here; with pipefail that would end the script silently.
        reason="$(SOC="$soc" PSDK_PATH="$sdk_path" bash "$shared/jacinto-env.sh" 2>&1 >/dev/null | tail -n 1)" || true
        die "cannot use --sdk: ${reason#jacinto-env: }"
    fi
    if [[ -z "$track" ]]; then
        track="$detected"
    elif [[ "$track" != "$detected" ]]; then
        die "--track $track but $sdk_path is a $detected tree; do not mix flows"
    fi
fi
[[ -n "$track" ]] || { usage >&2; die "--track is required unless --sdk is given"; }
if [[ -n "$tag" && "$track" != "cicd" ]]; then
    die "--tag only applies to the cicd track"
fi
if [[ -n "$series" && "$track" != "release" ]]; then
    die "--series only applies to the release track"
fi

# --- workspace ---------------------------------------------------------------------------------
mkdir -p "$workspace"
workspace="$(cd "$workspace" && pwd)"
[[ "$workspace" != "/" && "$workspace" != "$HOME" ]] || die "refusing to use '$workspace' as a workspace"
claude_dir="$workspace/.claude"
mkdir -p "$claude_dir/skills"

# 1. Skills
installed=0 skipped=0
for s in "$skills_src"/*/; do
    [[ -f "$s/SKILL.md" ]] || continue
    name="$(basename "$s")"
    dest="$claude_dir/skills/$name"
    if [[ -e "$dest" ]]; then
        if [[ $force -eq 1 ]]; then
            rm -rf "${claude_dir:?}/skills/${name:?}"
        else
            skipped=$((skipped + 1))
            continue
        fi
    fi
    cp -r "$s" "$dest"
    installed=$((installed + 1))
done
echo "$prog: installed $installed skill(s) in $claude_dir/skills"
[[ $skipped -gt 0 ]] && echo "$prog: left $skipped existing skill(s) unchanged (use --force to replace)"

# 2. Target profile
profile="$claude_dir/target-profile.yaml"
if [[ -e "$profile" && $force -ne 1 ]]; then
    echo "$prog: $profile exists; left unchanged (use --force to replace)"
else
    if [[ -e "$profile" ]]; then
        cp "$profile" "$profile.bak"
        echo "$prog: backed up the old profile to $profile.bak"
    fi
    gen=(python3 "$shared/resolve-versions.py" profile --soc "$soc" --track "$track" --hlos "$hlos")
    [[ -n "$tag" ]] && gen+=(--tag "$tag")
    [[ -n "$series" ]] && gen+=(--series "$series")
    [[ -n "$sdk_path" ]] && gen+=(--psdk-path "$sdk_path")
    if [[ "$track" == dev && -n "$sdk_path" ]]; then
        # Record which manifest and revision the workarea follows (read-only).
        wa="$(python3 "$shared/workarea-info.py" "$sdk_path" --no-status --json 2>/dev/null || true)"
        wa_manifest="$(printf '%s' "$wa" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("manifest") or "")' 2>/dev/null || true)"
        wa_revision="$(printf '%s' "$wa" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("revision") or "")' 2>/dev/null || true)"
        [[ -n "$wa_manifest" ]] && gen+=(--manifest "$wa_manifest")
        [[ -n "$wa_revision" ]] && gen+=(--revision "$wa_revision")
    fi
    tmp="$(mktemp "$claude_dir/.profile.XXXXXX")"
    if "${gen[@]}" >"$tmp"; then
        mv "$tmp" "$profile"
    else
        rm -f "$tmp"
        die "could not generate the target profile"
    fi
    echo "$prog: wrote $profile ($soc, $track, $hlos)"
fi

# 3. MCP registration
write_mcp_json() {
    # args: command, then server args and optional proxy as JSON-safe values via python
    local out="$workspace/.mcp.json"
    if [[ -e "$out" && $force -ne 1 ]]; then
        echo "$prog: $out exists; left unchanged (use --force to replace)"
        return
    fi
    local proxy="${HTTPS_PROXY:-${https_proxy:-}}"
    if [[ "$proxy" == *@* ]]; then
        echo "$prog: WARNING: HTTPS_PROXY contains credentials, so it was not written to .mcp.json;" \
            "set it in the environment the agent runs in" >&2
        proxy=""
    fi
    python3 - "$out" "$proxy" "$@" <<'PY'
import json, sys
out, proxy, command, *args = sys.argv[1:]
entry = {"command": command, "args": args}
if proxy:
    entry["env"] = {"HTTPS_PROXY": proxy}
with open(out, "w", encoding="utf-8") as fh:
    json.dump({"mcpServers": {"ti-jacinto-sdk-docs": entry}}, fh, indent=2)
    fh.write("\n")
PY
    echo "$prog: wrote $out"
}

deps_present() {
    "$1" -c 'import mcp, httpx, bs4, snowballstemmer' >/dev/null 2>&1
}

register_mcp() {
    [[ -f "$server" ]] || { echo "$prog: WARNING: $server not found; MCP not registered" >&2; return; }
    if command -v uv >/dev/null 2>&1; then
        write_mcp_json uv run --no-project --with-requirements "$reqs" "$server"
        return
    fi
    if deps_present python3; then
        write_mcp_json "$(command -v python3)" "$server"
        return
    fi
    local venv="${XDG_CACHE_HOME:-$HOME/.cache}/ti-agentic-skills/jacinto-docs-mcp-venv"
    if [[ -x "$venv/bin/python" ]] && deps_present "$venv/bin/python"; then
        write_mcp_json "$venv/bin/python" "$server"
        return
    fi
    if [[ $install_deps -eq 1 ]]; then
        echo "$prog: creating $venv and installing the docs MCP dependencies (network)"
        if python3 -m venv "$venv" && "$venv/bin/pip" install -q -r "$reqs" && deps_present "$venv/bin/python"; then
            write_mcp_json "$venv/bin/python" "$server"
            return
        fi
        rm -rf "$venv"
        echo "$prog: WARNING: could not install the dependencies; MCP not registered" >&2
        return
    fi
    echo "$prog: WARNING: uv is not installed and python3 lacks the docs MCP dependencies" \
        "(mcp, httpx, beautifulsoup4, snowballstemmer), so .mcp.json was not written." >&2
    echo "$prog: install uv, or run: python3 -m pip install -r $reqs, or rerun with --install-mcp-deps" >&2
}

if [[ $no_mcp -eq 1 ]]; then
    echo "$prog: MCP registration skipped (--no-mcp)"
else
    register_mcp
fi

echo "$prog: ready. Next: cd $workspace && claude, then ask it to orient you in the Jacinto SDK"
