#!/usr/bin/env bash
# Offline test of ipc-cores.py on a fake SDK, plus the real checkout for all five SoCs when present.
# Run: bash tests/test_ipc_cores.sh
# shellcheck disable=SC2034  # out, err and rc are read by the condition strings passed to expect
set -u
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
tool="$repo/shared/ti-jacinto-sdk-skills/ipc-cores.py"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
fails=0
expect() {
    if eval "$2"; then printf 'PASS %s\n' "$1"; else printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); fi
}
run() { python3 "$tool" "$@" >"$tmp/out.txt" 2>"$tmp/err.txt"; echo $?; }

sdk="$tmp/sdk"
mkdir -p "$sdk/sdk_builder/makerules" "$sdk/app_utils/utils/ipc/include"
printf 'CICD_TAG="X.1"\n' >"$sdk/setup.sh"
cat >"$sdk/app_utils/utils/ipc/include/app_ipc.h" <<'H'
#if defined (SOC_J784S4)
#define APP_IPC_CPU_MPU1_0  ( 0u)
#define APP_IPC_CPU_MCU1_0  ( 1u)
#define APP_IPC_CPU_MCU2_0  ( 2u)
#define APP_IPC_CPU_C7x_1   ( 3u)
#define APP_IPC_CPU_MAX     ( 4u)
#define APP_IPC_CPU_INVALID (0xFFu)
#endif
#if defined (SOC_J721E)
#define APP_IPC_CPU_MPU1_0  ( 0u)
#define APP_IPC_CPU_MCU2_0  ( 1u)
#define APP_IPC_CPU_MAX     ( 2u)
#endif
H
cat >"$sdk/sdk_builder/makerules/makefile_linux_arm.mak" <<'MK'
ifeq ($(BUILD_CPU_MCU1_0),yes)
	# copy remote firmware files for mcu1_0
	$(eval IMAGE_NAME := a.out)
	ln -sr x $(LINUX_FIRMWARE_PREFIX)-mcu-r5f0_0-fw
endif
ifeq ($(BUILD_CPU_MCU2_0),yes)
	# copy remote firmware files for mcu2_0
	$(eval IMAGE_NAME := b.out)
	ln -sr x $(LINUX_FIRMWARE_PREFIX)-main-r5f0_0-fw
endif
ifeq ($(BUILD_CPU_C7x_1),yes)
	# copy remote firmware files for c7x_1
	$(eval IMAGE_NAME := c.out)
	ln -sr x $(LINUX_FIRMWARE_PREFIX)-c71_0-fw
endif
MK
mkmake() { # lines of "# FLAG=value" for sdk_show_config
    { printf 'sdk_show_config:\n'; for l in "$@"; do printf '\t# %s\n' "$l"; done; } >"$sdk/sdk_builder/Makefile"
}

mkmake BUILD_CPU_MPU1=yes BUILD_CPU_MCU1_0=no BUILD_CPU_MCU2_0=yes BUILD_CPU_C7x_1=yes
rc="$(run --psdk-path "$sdk" --soc j784s4)"
expect "consistent fake SoC: exit 0, no problems" '[ "$rc" = "0" ] && grep -q "RESULT: no problems found" "$tmp/out.txt"'
expect "ids, macros and links are joined per core" 'grep -q "^| MCU2_0 | 2 | yes | ENABLE_IPC_MCU2_0 | .j784s4-main-r5f0_0-fw. |" "$tmp/out.txt" && grep -q "^| C7x_1 | 3 | yes | ENABLE_IPC_C7x_1 | .j784s4-c71_0-fw. |" "$tmp/out.txt"'
expect "an off core in the table is listed, not failed" 'grep -q "^| MCU1_0 | 1 | no | - | .*in the IPC table, off in this build" "$tmp/out.txt"'
expect "the MPU entry is not listed as a remote core" '! grep -q "^| MPU1" "$tmp/out.txt"'

mkmake BUILD_CPU_MPU1=yes BUILD_CPU_MCU1_0=no BUILD_CPU_MCU2_0=yes BUILD_CPU_C7x_1=yes BUILD_CPU_C7x_2=yes
rc="$(run --psdk-path "$sdk" --soc j784s4)"
expect "enabled core with no IPC id: PROBLEM, exit 1" '[ "$rc" = "1" ] && grep -q "^| C7x_2 | - | yes .*PROBLEM: enabled but no IPC id" "$tmp/out.txt"'

mkmake BUILD_CPU_MPU1=yes BUILD_CPU_MCU1_0=no BUILD_CPU_MCU2_0=yes BUILD_CPU_C7x_1=yes
sed -i '/c71_0-fw/d' "$sdk/sdk_builder/makerules/makefile_linux_arm.mak"
rc="$(run --psdk-path "$sdk" --soc j784s4)"
expect "enabled core with no firmware link rule: PROBLEM" '[ "$rc" = "1" ] && grep -q "C7x_1 | 3 | yes .*PROBLEM: enabled but no firmware link rule" "$tmp/out.txt"'

mkmake BUILD_CPU_MPU1=yes BUILD_CPU_MCU2_0=yes
rc="$(run --psdk-path "$sdk" --soc j721e)"
expect "other SoC block of the same header is used" '[ "$rc" = "0" ] && grep -q "^| MCU2_0 | 1 | yes" "$tmp/out.txt"'
rc="$(run --psdk-path "$sdk" --soc j722s)"
expect "SoC with no table in the header: exit 1 and says so" '[ "$rc" = "1" ] && grep -q "no IPC id table for j722s" "$tmp/err.txt"'
rc="$(run --psdk-path "$sdk" --soc am62x)"
expect "unsupported SoC: exit 2" '[ "$rc" = "2" ]'
rc="$(run --psdk-path "$sdk" --soc j784s4 --header "$tmp/none.h")"
expect "missing header: exit 2" '[ "$rc" = "2" ]'

before="$(find "$sdk" -type f | sort | xargs md5sum | md5sum)"
run --psdk-path "$sdk" --soc j721e >/dev/null
after="$(find "$sdk" -type f | sort | xargs md5sum | md5sum)"
expect "nothing is written" '[ "$before" = "$after" ]'

real="${PSDK_TEST_PATH:-}"
if [ -f "$real/app_utils/utils/ipc/include/app_ipc.h" ]; then
    for soc in j721e j721s2 j722s j742s2 j784s4; do
        rc="$(run --psdk-path "$real" --soc "$soc")"
        expect "real checkout $soc: every enabled core has an id and a link" '[ "$rc" = "0" ] && grep -q "RESULT: no problems found" "$tmp/out.txt"'
    done
    rc="$(run --psdk-path "$real" --soc j722s)"
    expect "real j722s: MCU_R5F is reported as having no build flag" 'grep -q "MCU_R5F | 5 | (no flag) .*no BUILD_CPU_ flag" "$tmp/out.txt"'
fi

printf '\n%s failure(s)\n' "$fails"
[ "$fails" -eq 0 ]
