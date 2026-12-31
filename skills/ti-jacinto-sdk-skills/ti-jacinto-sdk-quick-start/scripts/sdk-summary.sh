#!/usr/bin/env bash
# Read-only summary of an existing Jacinto PSDK tree: track, version, SoC, which components
# are present, how far setup and build got, and the build flags the SDK defaults to.
#
# Usage: sdk-summary.sh [PSDK_PATH]
#   PSDK_PATH  the SDK root (the directory that contains sdk_builder/); searched upward
#              from $PWD if omitted. SOC must be set unless the directory name carries it.
#
# Prints sections to stdout and a one-line "next" suggestion. Never writes or runs builds.

set -u

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

case "${1:-}" in
    -h | --help)
        sed -n '2,9p' "${BASH_SOURCE[0]}"
        exit 0
        ;;
    -*)
        echo "sdk-summary: unknown option $1" >&2
        exit 2
        ;;
    "") ;;
    *)
        PSDK_PATH="$1"
        export PSDK_PATH
        ;;
esac

# shellcheck source=jacinto-env.sh
if ! source "$here/jacinto-env.sh"; then
    exit 1
fi

case "$JACINTO_TRACK" in
    cicd) JACINTO_SETUP_SKILL=cicd ;;
    dev) JACINTO_SETUP_SKILL=dev ;;
    *) JACINTO_SETUP_SKILL=release ;;
esac

row() { printf '%-22s %s\n' "$1" "$2"; }
present() { [ -e "$PSDK_PATH/$1" ] && echo "yes" || echo "no"; }

echo "== Identity"
row "path" "$PSDK_PATH"
row "track" "$JACINTO_TRACK"
if [ "$JACINTO_TRACK" = "dev" ]; then
    row "manifest revision" "$JACINTO_VERSION"
    row "manifest" "$(sed -n 's/.*<include name="\([^"]*\)".*/\1/p' "$PSDK_PATH/.repo/manifest.xml" 2>/dev/null | head -n 1)"
    row "component repos" "$(grep -c . "$PSDK_PATH/.repo/project.list" 2>/dev/null || echo unknown)"
elif [ "$JACINTO_TRACK" = "cicd" ]; then
    row "setup.sh tag" "$JACINTO_VERSION"
    if [ -d "$PSDK_PATH/.git" ]; then
        head_tag="$(git -C "$PSDK_PATH" describe --tags --exact-match 2>/dev/null || true)"
        row "checked-out tag" "${head_tag:-none (HEAD is not on a tag)}"
        row "git commit" "$(git -C "$PSDK_PATH" rev-parse --short HEAD 2>/dev/null)"
    fi
else
    row "RTOS package" "$JACINTO_VERSION"
fi
row "SOC" "$SOC"
row "image" "$TISDK_IMAGE"

echo
echo "== Components present"
if [ "$JACINTO_TRACK" = "cicd" ] || [ "$JACINTO_TRACK" = "dev" ]; then
    comps="app_kernels app_utils c7x-mma-tidl ethfw imaging ivision mcu_plus_sdk pdk platform
sdk_builder ti-perception-toolkit tiadalg tiovx video_io vision_apps vxlib"
else
    comps="app_utils c7x-mma-tidl ethfw imaging ivision mcusw sdl sdk_builder psdk_rtos
ti-perception-toolkit tiadalg tiovx video_io vision_apps vxlib VHWA"
fi
have=""
lack=""
for c in $comps; do
    if [ -d "$PSDK_PATH/$c" ]; then
        have="$have $c"
    else
        lack="$lack $c"
    fi
done
row "present" "${have:- none}"
[ -n "$lack" ] && row "not found" "$lack"
pdk="$(find "$PSDK_PATH" -mindepth 1 -maxdepth 1 -type d -name 'pdk_*' 2>/dev/null | sort | head -n 1)"
[ -n "$pdk" ] && row "pdk directory" "$(basename "$pdk")"

echo
echo "== Setup state"
row "targetfs/" "$(present targetfs)"
row "bootfs/" "$(present bootfs)"
row "toolchain/sysroots" "$(present toolchain/sysroots)"
row "component versions" "$(present ".component_versions_${SOC}_env")"
row "core-secdev-k3" "$(present core-secdev-k3)"
if [ -f "$PSDK_PATH/.component_versions_${SOC}_env" ]; then
    for v in CGT_ARMLLVM_VERSION CGT_C7X_VERSION GCC_ARCH64_VERSION; do
        val="$(sed -n "s/^export $v=//p" "$PSDK_PATH/.component_versions_${SOC}_env" | head -n 1)"
        row "$v" "${val:-unset}"
    done
fi

echo
echo "== Build state"
out="$PSDK_PATH/vision_apps/out"
if [ -d "$out" ]; then
    row "vision_apps/out" "present: $(find "$out" -mindepth 1 -maxdepth 2 -type d 2>/dev/null | wc -l) directories"
    row "target outputs" "$(find "$out" -mindepth 1 -maxdepth 1 -type d -printf '%f ' 2>/dev/null)"
else
    row "vision_apps/out" "absent (not built yet)"
fi

echo
echo "== Default build flags (sdk_builder/build_flags.mak; '?=' means a make or env override wins)"
flags="$PSDK_PATH/sdk_builder/build_flags.mak"
if [ -f "$flags" ]; then
    for name in PROFILE BUILD_TARGET_MODE BUILD_EMULATION_MODE BUILD_LINUX_MPU BUILD_QNX_MPU RTOS RTOS_SDK; do
        lines="$(grep -E "^[[:space:]]*${name}[[:space:]]*\??=" "$flags" 2>/dev/null || true)"
        count="$(printf '%s\n' "$lines" | grep -c . || true)"
        if [ "$count" -eq 0 ]; then
            row "$name" "not set in this file"
        elif [ "$count" -eq 1 ]; then
            row "$name" "$(printf '%s' "$lines" | sed 's/^[[:space:]]*//')"
        else
            row "$name" "set $count times, depends on SOC (see the file): $(printf '%s' "$lines" | sed 's/^[[:space:]]*//' | tr '\n' ';')"
        fi
    done
else
    row "build_flags.mak" "missing"
fi

echo
echo "== Next"
if [ ! -f "$PSDK_PATH/.component_versions_${SOC}_env" ]; then
    echo "setup has not run to completion: use ti-jacinto-sdk-setup-$JACINTO_SETUP_SKILL"
elif [ ! -d "$out" ]; then
    echo "setup looks done and nothing is built: use ti-jacinto-sdk-build"
else
    echo "a build exists: use ti-jacinto-deploy-sd to put it on an SD card, or ti-jacinto-diagnostic on a running target"
fi
