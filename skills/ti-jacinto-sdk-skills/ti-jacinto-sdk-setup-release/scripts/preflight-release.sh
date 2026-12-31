#!/usr/bin/env bash
# Read-only check of a PSDK RTOS release tree before running setup_psdk_rtos.sh.
#
# Usage: preflight-release.sh [--skip-linux] [PSDK_PATH]
#   --skip-linux   do not require the Linux rootfs, bootfs and toolchain files
#                  (use with setup_psdk_rtos.sh --skip_linux or --firmware_only)
#   PSDK_PATH      the extracted RTOS tree; searched upward from $PWD if omitted
#
# Prints one line per check and exits 1 if a required item is missing.

set -u

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
skip_linux=0

while [ $# -gt 0 ]; do
    case "$1" in
        --skip-linux)
            skip_linux=1
            shift
            ;;
        -h | --help)
            sed -n '2,10p' "${BASH_SOURCE[0]}"
            exit 0
            ;;
        -*)
            echo "preflight-release: unknown option $1" >&2
            exit 2
            ;;
        *)
            PSDK_PATH="$1"
            export PSDK_PATH
            shift
            ;;
    esac
done

# shellcheck source=jacinto-env.sh
if ! source "$here/jacinto-env.sh"; then
    exit 1
fi

if [ "$JACINTO_TRACK" != "release" ]; then
    echo "preflight-release: $PSDK_PATH is a $JACINTO_TRACK tree; this check is for the release track" >&2
    exit 1
fi

fail=0
ok() { printf 'ok       %s\n' "$*"; }
warn() { printf 'warning  %s\n' "$*"; }
miss() {
    printf 'MISSING  %s\n' "$*"
    fail=1
}

printf 'SDK: %s (SOC=%s, release %s)\n' "$PSDK_PATH" "$SOC" "$JACINTO_VERSION"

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

avail_kb="$(df -Pk "$PSDK_PATH" | awk 'NR==2 {print $4}')"
need_kb=$((20 * 1024 * 1024))
if [ -n "$avail_kb" ] && [ "$avail_kb" -ge "$need_kb" ]; then
    ok "free space $((avail_kb / 1024 / 1024)) GB (need 20 GB)"
else
    miss "free space ${avail_kb:-unknown} KB on the SDK filesystem; the docs require 20 GB"
fi

if [ -x "$PSDK_PATH/sdk_builder/scripts/setup_psdk_rtos.sh" ]; then
    ok "sdk_builder/scripts/setup_psdk_rtos.sh present"
else
    miss "sdk_builder/scripts/setup_psdk_rtos.sh missing or not executable"
fi

if [ "$skip_linux" -eq 0 ]; then
    board="${SOC}-evm"
    rootfs="tisdk-${TISDK_IMAGE}-image-${board}.tar.xz"
    bootfs="boot-${TISDK_IMAGE}-${board}.tar.gz"
    if [ -d "$PSDK_PATH/targetfs" ]; then
        ok "targetfs/ already extracted"
    elif [ -f "$PSDK_PATH/$rootfs" ]; then
        ok "$rootfs present"
    else
        miss "$rootfs (download it from the Linux package page into $PSDK_PATH)"
    fi
    if [ -d "$PSDK_PATH/bootfs" ]; then
        ok "bootfs/ already extracted"
    elif [ -f "$PSDK_PATH/$bootfs" ]; then
        ok "$bootfs present"
    else
        miss "$bootfs (download it from the Linux package page into $PSDK_PATH)"
    fi
    if [ -d "$PSDK_PATH/toolchain/sysroots" ]; then
        ok "toolchain/sysroots already installed"
    elif [ -f "$PSDK_PATH/toolchain/linux-devkit.sh" ]; then
        ok "toolchain/linux-devkit.sh present"
    else
        miss "toolchain/linux-devkit.sh (setup_psdk_rtos.sh runs it from toolchain/)"
    fi
else
    ok "Linux files not required (--skip-linux)"
fi

for tool in wget git curl python3 make; do
    if command -v "$tool" >/dev/null 2>&1; then
        ok "$tool found"
    else
        miss "$tool not installed"
    fi
done

if command -v sudo >/dev/null 2>&1; then
    ok "sudo found (setup_psdk_rtos.sh runs apt-get through sudo unless --skip_sudo)"
else
    warn "sudo not found; use setup_psdk_rtos.sh --skip_sudo and install the packages yourself"
fi

proxy="${https_proxy:-${HTTPS_PROXY:-}}"
if [ -n "$proxy" ]; then
    ok "https proxy set: $proxy (wget, git, curl and apt need it configured separately)"
else
    warn "no https proxy in the environment; fine off a corporate network"
fi

tools="${PSDK_TOOLS_PATH:-$HOME/ti}"
if [ -d "$tools" ]; then
    printf 'info     tools dir %s holds: %s\n' "$tools" "$(find "$tools" -mindepth 1 -maxdepth 1 -printf '%f ' 2>/dev/null)"
else
    printf 'info     tools dir %s does not exist yet; setup will create it\n' "$tools"
fi

if [ "$fail" -ne 0 ]; then
    echo "preflight failed" >&2
    exit 1
fi
echo "preflight passed"
