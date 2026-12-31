#!/usr/bin/env bash
# Read-only check of what setup_psdk_rtos.sh leaves behind in a release RTOS tree or
# a Processor-SDK-TDA (CICD) checkout. CICD trees also get the extra checks for what
# setup.sh downloads (C7x libraries, TIDL libs).
#
# Usage: verify-setup.sh [--skip-linux] [--firmware-only] [PSDK_PATH]
#   --skip-linux     setup was run with --skip_linux; do not require targetfs/bootfs/toolchain
#   --firmware-only  setup was run with --firmware_only; implies --skip-linux and skips GCC
#
# Tool versions come from the SDK itself (.component_versions_<soc>_env), so nothing is
# hardcoded here. Exits 1 if a required item is missing.

set -u

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
skip_linux=0
firmware_only=0

while [ $# -gt 0 ]; do
    case "$1" in
        --skip-linux)
            skip_linux=1
            shift
            ;;
        --firmware-only)
            skip_linux=1
            firmware_only=1
            shift
            ;;
        -h | --help)
            sed -n '2,10p' "${BASH_SOURCE[0]}"
            exit 0
            ;;
        -*)
            echo "verify-setup: unknown option $1" >&2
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

fail=0
ok() { printf 'ok       %s\n' "$*"; }
miss() {
    printf 'MISSING  %s\n' "$*"
    fail=1
}

tools="${PSDK_TOOLS_PATH:-$HOME/ti}"
versions_file="$PSDK_PATH/.component_versions_${SOC}_env"

printf 'SDK: %s (SOC=%s, %s %s)\n' "$PSDK_PATH" "$SOC" "$JACINTO_TRACK" "$JACINTO_VERSION"

# Match a directory by glob; report the first hit.
have_dir() {
    local label="$1" pattern="$2" hit
    hit="$(find "$3" -mindepth 1 -maxdepth 1 -type d -name "$pattern" 2>/dev/null | sort | head -n 1)"
    if [ -n "$hit" ]; then
        ok "$label: $hit"
    else
        miss "$label ($3/$pattern)"
    fi
}

# Read NAME from the "export NAME=value" lines the SDK wrote; print nothing if absent.
component_version() {
    sed -n "s/^export $1=//p" "$versions_file" | head -n 1
}

# Check one tool directory at the exact version the SDK asked for.
have_tool() {
    local label="$1" prefix="$2" var="$3" suffix="${4:-}" ver
    ver="$(component_version "$var")"
    if [ -z "$ver" ]; then
        miss "$label: $var is not set in $(basename "$versions_file")"
    elif [ -d "$tools/${prefix}${ver}${suffix}" ]; then
        ok "$label: $tools/${prefix}${ver}${suffix}"
    else
        miss "$label: $tools/${prefix}${ver}${suffix} (the SDK wants $var=$ver)"
    fi
}

if [ -s "$versions_file" ]; then
    ok "component versions recorded in $(basename "$versions_file")"
    have_tool "TI ARM LLVM compiler" "ti-cgt-armllvm_" CGT_ARMLLVM_VERSION
    have_tool "C7x compiler" "ti-cgt-c7000_" CGT_C7X_VERSION
    if [ "$SOC" = "j721e" ]; then
        have_tool "C6x compiler" "ti-cgt-c6000_" CGT_C6X_VERSION
    fi
    if [ "$firmware_only" -eq 0 ]; then
        have_tool "GCC aarch64 bare-metal" "gcc-arm-" GCC_ARCH64_VERSION "-x86_64-aarch64-none-elf"
    fi
else
    miss "$(basename "$versions_file") (written by setup_psdk_rtos.sh unless --skip_tools)"
    echo "info     without it the exact compiler versions are unknown; showing what is in $tools"
    have_dir "TI ARM LLVM compiler (any version)" 'ti-cgt-armllvm_*' "$tools"
    have_dir "C7x compiler (any version)" 'ti-cgt-c7000_*' "$tools"
fi

if [ "$skip_linux" -eq 0 ]; then
    for d in targetfs bootfs; do
        if [ -d "$PSDK_PATH/$d" ] && [ -n "$(find "$PSDK_PATH/$d" -mindepth 1 -maxdepth 1 2>/dev/null | head -n 1)" ]; then
            ok "$d/ extracted"
        else
            miss "$d/ is missing or empty"
        fi
    done
    if [ -d "$PSDK_PATH/toolchain/sysroots" ]; then
        ok "toolchain/sysroots installed"
    else
        miss "toolchain/sysroots"
    fi
fi

for d in core-secdev-k3 protobuf-3.21.12; do
    if [ -d "$PSDK_PATH/$d" ]; then
        ok "$d"
    else
        miss "$d"
    fi
done
have_dir "opkg-utils" 'opkg-utils-*' "$PSDK_PATH"

if [ "$firmware_only" -eq 0 ]; then
    for d in trusted-firmware-a optee_os; do
        if [ -d "$PSDK_PATH/$d" ]; then
            ok "$d"
        else
            printf 'info     %s absent (expected only if --skip_atf_optee was used)\n' "$d"
        fi
    done
fi

if [ "$JACINTO_TRACK" = "cicd" ]; then
    mma="$PSDK_PATH/c7x-mma-tidl/mmalib-kernels/mmalib"
    if [ -L "$mma" ] && [ -d "$mma" ]; then
        ok "mmalib link resolves to $(readlink "$mma")"
        case "$(readlink "$mma")" in
            *"_${SOC}") ;;
            *) miss "mmalib link points at $(readlink "$mma"), which is not for $SOC" ;;
        esac
    elif [ -L "$mma" ]; then
        miss "mmalib link is dangling: $mma -> $(readlink "$mma")"
    else
        miss "mmalib link (c7x-mma-tidl/mmalib-kernels/mmalib)"
    fi
    if [ "$SOC" = "j721e" ]; then
        have_dir "dsplib (C66x)" 'dsplib_c66x_*' "$PSDK_PATH"
        have_dir "mathlib (C66x)" 'mathlib_c66x_*' "$PSDK_PATH"
    fi
    if [ -f "$PSDK_PATH/toolchain/linux-devkit.sh" ]; then
        ok "toolchain/linux-devkit.sh (renamed from linux-devkit-${SOC}.sh by setup.sh)"
    else
        miss "toolchain/linux-devkit.sh"
    fi
fi

if [ "$fail" -ne 0 ]; then
    echo "setup verification failed" >&2
    exit 1
fi
echo "setup verification passed"
