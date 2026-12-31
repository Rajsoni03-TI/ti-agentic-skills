#!/usr/bin/env bash
# Offline regression test for qnx-plan.py on fake trees: a stand-in tools_path.mak that follows the
# real QNX path rules, a fake QNX SDP and a fake PSDK QNX package. Never touches a real SDK or SDP.
# Run: bash tests/test_qnx_plan.sh
# shellcheck disable=SC2034  # out, err and rc are read by the condition strings passed to expect
set -u
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
plan="$repo/shared/ti-jacinto-sdk-skills/qnx-plan.py"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
fails=0
expect() {
    if eval "$2"; then printf 'PASS %s\n' "$1"; else printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); fi
}
run() { HOME="$tmp/home" python3 "$plan" "$@" >"$tmp/out.txt" 2>"$tmp/err.txt"; echo $?; }

sdk="$tmp/Processor-SDK-TDA"
mkdir -p "$sdk/sdk_builder" "$tmp/home"
printf 'CICD_TAG="X.1"\n' >"$sdk/setup.sh"
# Like the real platform_build_flags.mak: with BUILD_QNX_MPU=yes it includes the package's build file.
cat >"$sdk/sdk_builder/Makefile" <<'MK'
include $(PSDK_PATH)/sdk_builder/tools_path.mak
ifeq ($(BUILD_QNX_MPU),yes)
include $(PSDK_QNX_PATH)/qnx/psdk_qnx_build.mk
endif
sdk_show_config:
	# BUILD_QNX_MPU=$(BUILD_QNX_MPU)
	# PROFILE=release
MK
cat >"$sdk/sdk_builder/tools_path.mak" <<'MK'
export PSDK_QNX_PATH ?= $(PSDK_PATH)/psdkqa
export PSDK_QNX_BUILD_PATH ?= $(PSDK_QNX_PATH)/qnx
export QNX_FS_PATH ?= $(PSDK_QNX_PATH)/qnxfs
export QNX_BOOT_PATH ?= $(PSDK_QNX_PATH)/bootfs/
export QNX_SDP_VERSION ?= 800
ifeq ($(QNX_SDP_VERSION),800)
    export QNX_BASE ?= $(HOME)/qnx800
    export QNX_CROSS_COMPILER_TOOL ?= aarch64-unknown-nto-qnx8.0.0-
    export QNX_TARGET ?= $(QNX_BASE)/target/qnx
else
    export QNX_BASE ?= $(HOME)/qnx710
    export QNX_CROSS_COMPILER_TOOL ?= aarch64-unknown-nto-qnx7.1.0-
    export QNX_TARGET ?= $(QNX_BASE)/target/qnx7
endif
export QNX_HOST ?= $(QNX_BASE)/host/linux/x86_64
QNX_SD_FS_ROOT_PATH ?= /media/$(USER)/rootfs
QNX_SD_FS_QNX_PATH ?= /media/$(USER)/qnxfs
QNX_SD_FS_BOOT_PATH ?= /media/$(USER)/boot
MK

rc="$(run --psdk-path "$sdk" --soc j784s4)"
expect "nothing installed: not ready, exit 1" '[ "$rc" = "1" ] && grep -q "^Not ready: 7 required" "$tmp/out.txt"'
expect "default is SDP 8.0 under HOME/qnx800" 'grep -q "QNX_SDP_VERSION=800" "$tmp/out.txt" && grep -q "QNX SDP: $tmp/home/qnx800" "$tmp/out.txt"'
expect "missing package is explained, not fetched" 'grep -q "separate download" "$tmp/out.txt"'
expect "flags failure is reported with the expected reason" 'grep -q "without the PSDK QNX package this is expected" "$tmp/out.txt"'
expect "card mount points come from tools_path.mak" 'grep -q "QNX_SD_FS_QNX_PATH=/media/${USER:-$(id -un)}/qnxfs" "$tmp/out.txt"'

rc="$(run --psdk-path "$sdk" --soc j721e QNX_SDP_VERSION=710)"
expect "QNX_SDP_VERSION=710 switches to qnx710 and the 7.1 compiler and sysroot" 'grep -q "$tmp/home/qnx710/target/qnx7" "$tmp/out.txt" && grep -q "aarch64-unknown-nto-qnx7.1.0-gcc" "$tmp/out.txt"'

sdp="$tmp/sdp"
mkdir -p "$sdp/host/linux/x86_64/usr/bin" "$sdp/target/qnx" "$sdk/psdkqa/qnx"
: >"$sdp/host/linux/x86_64/usr/bin/aarch64-unknown-nto-qnx8.0.0-gcc"
rc="$(run --psdk-path "$sdk" --soc j784s4 QNX_BASE="$sdp")"
expect "SDP present, package build file absent: still not ready" '[ "$rc" = "1" ] && grep -q "^MISSING  psdk_qnx_build.mk" "$tmp/out.txt" && grep -q "^ok       QNX cross compiler" "$tmp/out.txt"'
: >"$sdk/psdkqa/qnx/psdk_qnx_build.mk"
rc="$(run --psdk-path "$sdk" --soc j784s4 QNX_BASE="$sdp")"
expect "everything present: ready, exit 0" '[ "$rc" = "0" ] && grep -q "^Ready to configure a QNX build" "$tmp/out.txt"'
expect "resolved flags are printed once the package exists" 'grep -q "^  BUILD_QNX_MPU=yes" "$tmp/out.txt"'

rm "$sdp/host/linux/x86_64/usr/bin/aarch64-unknown-nto-qnx8.0.0-gcc"
rc="$(run --psdk-path "$sdk" --soc j784s4 QNX_BASE="$sdp")"
expect "missing cross compiler alone makes it not ready" '[ "$rc" = "1" ] && grep -q "^MISSING  QNX cross compiler" "$tmp/out.txt"'

before="$(find "$tmp" -type f -o -type d | sort | md5sum)"
run --psdk-path "$sdk" --soc j784s4 QNX_BASE="$sdp" >/dev/null
after="$(find "$tmp" -type f -o -type d | sort | md5sum)"
expect "nothing is created or removed" '[ "$before" = "$after" ]'

rc="$(run --psdk-path "$sdk" --soc j784s4 'X=$(shell id)')"
expect "make expressions are rejected" '[ "$rc" = "2" ] && grep -q "only NAME=value" "$tmp/err.txt"'
rc="$(run --psdk-path "$sdk" --soc j784s4 QNX_BASE='/a b')"
expect "values with spaces are rejected" '[ "$rc" = "2" ]'
rc="$(run --psdk-path "$sdk" --soc am62x)"
expect "unsupported SoC fails" '[ "$rc" != "0" ] && grep -q "unsupported SOC" "$tmp/err.txt"'

printf '\n%s failure(s)\n' "$fails"
[ "$fails" -eq 0 ]
