#!/usr/bin/env bash
# Read-only check before running Processor-SDK-TDA setup.sh (CICD track).
#
# Usage: preflight-cicd.sh [--host-only] [DIR]
#   --host-only  check the machine only (before cloning); DIR is where the clone will go
#   DIR          a Processor-SDK-TDA checkout (searched upward from $PWD if omitted)
#
# With a checkout it also needs SOC (and optionally TISDK_IMAGE=adas) in the environment.
# Exits 1 if a required item is missing, including a checkout that is not at the tag
# named inside its setup.sh.

set -u

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
host_only=0
target=""

while [ $# -gt 0 ]; do
    case "$1" in
        --host-only)
            host_only=1
            shift
            ;;
        -h | --help)
            sed -n '2,11p' "${BASH_SOURCE[0]}"
            exit 0
            ;;
        -*)
            echo "preflight-cicd: unknown option $1" >&2
            exit 2
            ;;
        *)
            target="$1"
            shift
            ;;
    esac
done

fail=0
ok() { printf 'ok       %s\n' "$*"; }
warn() { printf 'warning  %s\n' "$*"; }
miss() {
    printf 'MISSING  %s\n' "$*"
    fail=1
}

os_id=""
os_ver=""
if [ -r /etc/os-release ]; then
    os_id="$(. /etc/os-release && printf '%s' "${ID:-}")"
    os_ver="$(. /etc/os-release && printf '%s' "${VERSION_ID:-}")"
fi
if [ "$os_id" = "ubuntu" ] && [ "$os_ver" = "22.04" ]; then
    ok "host is Ubuntu 22.04 (the tested host)"
else
    warn "host is ${os_id:-unknown} ${os_ver:-unknown}; the SDK is tested on Ubuntu 22.04 x86_64"
fi

if [ "$(uname -m)" = "x86_64" ]; then
    ok "host architecture x86_64"
else
    miss "host architecture $(uname -m); the SDK needs x86_64"
fi

for tool in git wget tar python3 make; do
    if command -v "$tool" >/dev/null 2>&1; then
        ok "$tool found"
    else
        miss "$tool not installed"
    fi
done

if git lfs version >/dev/null 2>&1; then
    ok "git-lfs found (the repository stores libraries and binaries in LFS)"
else
    miss "git-lfs not installed (sudo apt install git-lfs; then git lfs install)"
fi

if command -v sudo >/dev/null 2>&1; then
    ok "sudo found (setup_psdk_rtos.sh runs apt-get through sudo unless --skip_sudo)"
else
    warn "sudo not found; run setup_psdk_rtos.sh with --skip_sudo and install the packages yourself"
fi

proxy="${https_proxy:-${HTTPS_PROXY:-}}"
if [ -n "$proxy" ]; then
    ok "https proxy set: $proxy (wget, git, curl and apt need it configured separately)"
else
    warn "no https proxy in the environment; fine off a corporate network"
fi

if [ "$host_only" -eq 1 ]; then
    probe="${target:-$PWD}"
    while [ ! -d "$probe" ] && [ "$probe" != "/" ]; do
        probe="$(dirname "$probe")"
    done
    avail_kb="$(df -Pk "$probe" | awk 'NR==2 {print $4}')"
    need_kb=$((20 * 1024 * 1024))
    if [ -n "$avail_kb" ] && [ "$avail_kb" -ge "$need_kb" ]; then
        ok "free space $((avail_kb / 1024 / 1024)) GB under $probe (plan for 20 GB; the release docs require it)"
    else
        miss "free space ${avail_kb:-unknown} KB under $probe; plan for 20 GB"
    fi
    if [ "$fail" -ne 0 ]; then
        echo "preflight failed" >&2
        exit 1
    fi
    echo "preflight passed (host only)"
    exit 0
fi

# shellcheck source=jacinto-env.sh
if [ -n "$target" ]; then
    PSDK_PATH="$target"
    export PSDK_PATH
fi
if ! source "$here/jacinto-env.sh" 2>/dev/null; then
    # Re-run to show the reason; it is a short message.
    bash "$here/jacinto-env.sh" >/dev/null
    exit 1
fi

if [ "$JACINTO_TRACK" != "cicd" ]; then
    echo "preflight-cicd: $PSDK_PATH is a $JACINTO_TRACK tree; this check is for the CICD track" >&2
    exit 1
fi

printf 'SDK: %s (SOC=%s, setup.sh tag %s)\n' "$PSDK_PATH" "$SOC" "$JACINTO_VERSION"

avail_kb="$(df -Pk "$PSDK_PATH" | awk 'NR==2 {print $4}')"
need_kb=$((20 * 1024 * 1024))
if [ -n "$avail_kb" ] && [ "$avail_kb" -ge "$need_kb" ]; then
    ok "free space $((avail_kb / 1024 / 1024)) GB (plan for 20 GB)"
else
    miss "free space ${avail_kb:-unknown} KB on the checkout filesystem; plan for 20 GB"
fi

if [ -d "$PSDK_PATH/.git" ]; then
    head_tag="$(git -C "$PSDK_PATH" describe --tags --exact-match 2>/dev/null || true)"
    if [ "$head_tag" = "$JACINTO_VERSION" ]; then
        ok "checkout is at $head_tag, the tag setup.sh downloads for"
    elif [ -n "$head_tag" ]; then
        miss "checkout is at $head_tag but setup.sh downloads artifacts for $JACINTO_VERSION; git checkout the tag you want, then confirm setup.sh names it"
    else
        miss "checkout is not at a release tag; setup.sh downloads artifacts for $JACINTO_VERSION (git checkout $JACINTO_VERSION)"
    fi
    if ! git -C "$PSDK_PATH" diff --quiet HEAD -- setup.sh 2>/dev/null; then
        warn "setup.sh differs from the checked-out commit"
    fi
    dirty="$(git -C "$PSDK_PATH" status --porcelain 2>/dev/null | wc -l)"
    if [ "$dirty" -gt 0 ]; then
        warn "$dirty uncommitted change(s) in the working tree; a clean checkout of the tag is the supported state"
    else
        ok "working tree is clean"
    fi
    if git lfs version >/dev/null 2>&1; then
        pointers="$(git -C "$PSDK_PATH" lfs ls-files 2>/dev/null | awk '$2 == "-"' | wc -l)"
        if [ "$pointers" -eq 0 ]; then
            ok "no LFS pointer-only files"
        else
            miss "$pointers LFS file(s) are pointers, not content (git lfs pull)"
        fi
    fi
else
    warn "$PSDK_PATH is not a git checkout; cannot compare the tag (a source archive is fine if setup.sh names the tag you want)"
fi

if [ -x "$PSDK_PATH/setup.sh" ]; then
    ok "setup.sh present"
else
    miss "setup.sh missing or not executable"
fi

for f in "tisdk-adas-image-${SOC}-evm.tar.xz" "boot-adas-${SOC}-evm.tar.gz" "toolchain/linux-devkit-${SOC}.sh"; do
    if [ -f "$PSDK_PATH/$f" ]; then
        ok "$f already staged (setup.sh skips its download; verify its SHA-256 first)"
    else
        printf 'info     %s not staged; setup.sh will download it\n' "$f"
    fi
done

if [ "$fail" -ne 0 ]; then
    echo "preflight failed" >&2
    exit 1
fi
echo "preflight passed"
