#!/usr/bin/env bash
# Offline regression test for gen-sdk-facts.py. Builds a fake CICD tree in a temp dir; never
# touches a real SDK or the network. Run: bash tests/test_gen_sdk_facts.sh
# shellcheck disable=SC2034  # out and rc are read by the condition strings passed to expect
set -u
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
gen="$repo/shared/ti-jacinto-sdk-skills/gen-sdk-facts.py"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
fails=0

expect() {
    if eval "$2"; then printf 'PASS %s\n' "$1"; else printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); fi
}

sdk="$tmp/Processor-SDK-TDA"
mkdir -p "$sdk/sdk_builder/makerules" "$sdk/platform/memory_map/j784s4"
printf 'CICD_TAG="CICD.PSDK.ANALYTICS.12.01.00.01"\n' >"$sdk/setup.sh"

# make echoes recipe lines that start with '#', which is how the real sdk_show_config prints.
printf 'sdk_show_config:\n\t# BUILD_CPU_MCU2_0=yes\n\t# BUILD_CPU_MCU1_0=no\n\t# BUILD_CPU_C7x_1=yes\n\t# BUILD_LINUX_MPU=yes\n\t# FIRMWARE_SUBFOLDER=vision_apps_evm\n\t# HS=\n' \
    >"$sdk/sdk_builder/Makefile"

cat >"$sdk/sdk_builder/makerules/makefile_linux_arm.mak" <<'EOF'
ifeq ($(BUILD_CPU_MCU2_0),yes)
	# copy remote firmware files for mcu2_0
	$(eval IMAGE_NAME := vx_app_rtos_linux_mcu2_0.out)
	ln -sr $(A)/$(IMAGE_NAME) $(B)/$(LINUX_FIRMWARE_PREFIX)-main-r5f0_0-fw
ifeq ($(HS),1)
	ln -sr $(A)/$(IMAGE_NAME).signed $(B)/$(LINUX_FIRMWARE_PREFIX)-main-r5f0_0-fw-sec
endif
endif
ifeq ($(BUILD_CPU_C7x_1),yes)
	# copy remote firmware files for c7x_1
	$(eval IMAGE_NAME := vx_app_rtos_linux_c7x_1.out)
	ln -sr $(A)/$(IMAGE_NAME) $(B)/$(LINUX_FIRMWARE_PREFIX)-c71_0-fw
endif
ifeq ($(BUILD_CPU_C6x_1),yes)
	# copy remote firmware files for c6x_1
	$(eval IMAGE_NAME := vx_app_rtos_linux_c6x_1.out)
	ln -sr $(A)/$(IMAGE_NAME) $(B)/$(LINUX_FIRMWARE_PREFIX)-c66_0-fw
endif
EOF

run() { python3 "$gen" "$@" >"$tmp/out.txt" 2>"$tmp/err.txt"; echo $?; }

rc="$(run --psdk-path "$sdk" --soc j784s4)"
expect "runs on a fake CICD tree" '[ "$rc" = "0" ]'
expect "reports track and version" 'grep -q "| Track | cicd |" "$tmp/out.txt" && grep -q "CICD.PSDK.ANALYTICS.12.01.00.01" "$tmp/out.txt"'
expect "lists enabled and disabled cores" 'grep -q "^Enabled cores: C7x_1, MCU2_0" "$tmp/out.txt" && grep -q "^Disabled cores: MCU1_0" "$tmp/out.txt"'
expect "empty flag shows as (empty)" "grep -qF '| \`HS\` | \`(empty)\` |' \"\$tmp/out.txt\""
expect "firmware link uses the SoC prefix" "grep -qF '| mcu2_0 | yes | \`vx_app_rtos_linux_mcu2_0.out\` | \`j784s4-main-r5f0_0-fw\` |' \"\$tmp/out.txt\""
expect "signed -sec link is not reported as a core link" '! grep -q "fw-sec" "$tmp/out.txt"'
expect "core without a flag is named as not defined" 'grep -q "Not defined for j784s4 (no .BUILD_CPU_\*. flag): c6x_1" "$tmp/out.txt"'
expect "missing memory map is stated, not invented" 'grep -q "No .app_mem_map.h. found" "$tmp/out.txt"'
expect "missing component versions file is stated" 'grep -q "component_versions_j784s4_env. is missing" "$tmp/out.txt"'

printf '#define MAIN_OCRAM_MCU2_0_ADDR (0x60000000u)\n#define MAIN_OCRAM_MCU2_0_SIZE (0x00040000u)\n#define DDR_MCU2_0_IPC_ADDR (0xA2000000u)\n#define DDR_MCU2_0_IPC_SIZE (0x00100000u)\n#define ODD_ADDR (0x1u)\n' \
    >"$sdk/platform/memory_map/j784s4/app_mem_map.h"
printf 'PSDK_VERSION="11.2.1"\nexport TIOVX_VERSION=1.2\n' >"$sdk/.component_versions_j784s4_env"
rc="$(run --psdk-path "$sdk" --soc j784s4)"
expect "reads the memory map" 'grep -q "| MAIN_OCRAM_MCU2_0 | .0x60000000. | 256 KiB |" "$tmp/out.txt" && grep -q "| DDR_MCU2_0_IPC | .0xA2000000. | 1 MiB |" "$tmp/out.txt"'
expect "regions are sorted by address" '[ "$(grep -n "MAIN_OCRAM_MCU2_0 |" "$tmp/out.txt" | cut -d: -f1)" -lt "$(grep -n "DDR_MCU2_0_IPC |" "$tmp/out.txt" | cut -d: -f1)" ]'
expect "a region with no size is skipped" '! grep -q "ODD" "$tmp/out.txt"'
expect "reads component versions" 'grep -q "| PSDK_VERSION | .11.2.1. |" "$tmp/out.txt" && grep -q "| TIOVX_VERSION | .1.2. |" "$tmp/out.txt"'

rm "$sdk/platform/memory_map/j784s4/app_mem_map.h"
ln -s /nonexistent/app_mem_map.h "$sdk/platform/memory_map/j784s4/app_mem_map.h"
rc="$(run --psdk-path "$sdk" --soc j784s4)"
expect "dangling memory map link is explained" 'grep -q "link to a file that does not exist yet" "$tmp/out.txt"'

rc="$(run --psdk-path "$sdk" --soc j784s4 --out "$tmp/kb.md")"
expect "--out writes the file" '[ "$rc" = "0" ] && grep -q "^# Jacinto PSDK facts: j784s4" "$tmp/kb.md"'
rc="$(run --psdk-path "$sdk" --soc j784s4 --out "$tmp/kb.md")"
expect "--out refuses to overwrite" '[ "$rc" != "0" ] && grep -q "exists" "$tmp/err.txt"'

rc="$(run --psdk-path "$sdk" --soc am62x)"
expect "unsupported SoC fails" '[ "$rc" != "0" ] && grep -q "unsupported SOC" "$tmp/err.txt"'
rc="$(run --psdk-path "$tmp/nowhere" --soc j784s4)"
expect "missing SDK fails" '[ "$rc" != "0" ] && grep -q "no PSDK found" "$tmp/err.txt"'
rc="$(TISDK_IMAGE=edgeai run --psdk-path "$sdk" --soc j784s4)"
expect "edgeai image is refused" '[ "$rc" != "0" ] && grep -q "only adas" "$tmp/err.txt"'

printf '\n%s failure(s)\n' "$fails"
[ "$fails" -eq 0 ]
