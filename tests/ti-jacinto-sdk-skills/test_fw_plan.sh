#!/usr/bin/env bash
# Offline regression test for fw-plan.py on a fake CICD tree with built images, staged copies and a
# fake card root. Never touches a real SDK. Run: bash tests/test_fw_plan.sh
# shellcheck disable=SC2034  # out, err and rc are read by the condition strings passed to expect
set -u
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
plan="$repo/shared/ti-jacinto-sdk-skills/fw-plan.py"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
fails=0
expect() {
    if eval "$2"; then printf 'PASS %s\n' "$1"; else printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); fi
}
run() { python3 "$plan" "$@" >"$tmp/out.txt" 2>"$tmp/err.txt"; echo $?; }

sdk="$tmp/Processor-SDK-TDA"
mkdir -p "$sdk/sdk_builder/makerules"
printf 'CICD_TAG="CICD.PSDK.ANALYTICS.12.01.00.01"\n' >"$sdk/setup.sh"
printf 'sdk_show_config:\n\t# BUILD_CPU_MCU2_0=yes\n\t# BUILD_CPU_MCU1_0=no\n\t# BUILD_CPU_C7x_1=yes\n\t# TARGET_SOC=J784S4\n\t# C7X_TARGET=C7120\n\t# RTOS=FREERTOS\n\t# FIRMWARE_SUBFOLDER=vision_apps_evm\n\t# HS=0\n' \
    >"$sdk/sdk_builder/Makefile"
cat >"$sdk/sdk_builder/makerules/makefile_linux_arm.mak" <<'MK'
ifeq ($(BUILD_CPU_MCU1_0),yes)
	# copy remote firmware files for mcu1_0
	$(eval IMAGE_NAME := vx_app_rtos_linux_mcu1_0.out)
	ln -sr $(A)/$(IMAGE_NAME) $(B)/$(LINUX_FIRMWARE_PREFIX)-mcu-r5f0_0-fw
endif
ifeq ($(BUILD_CPU_MCU2_0),yes)
	# copy remote firmware files for mcu2_0
	$(eval IMAGE_NAME := vx_app_rtos_linux_mcu2_0.out)
	ln -sr $(A)/$(IMAGE_NAME) $(B)/$(LINUX_FIRMWARE_PREFIX)-main-r5f0_0-fw
endif
ifeq ($(BUILD_CPU_C7x_1),yes)
	# copy remote firmware files for c7x_1
	$(eval IMAGE_NAME := vx_app_rtos_linux_c7x_1.out)
	ln -sr $(A)/$(IMAGE_NAME) $(B)/$(LINUX_FIRMWARE_PREFIX)-c71_0-fw
endif
MK

rc="$(run --psdk-path "$sdk" --soc j784s4)"
expect "nothing built: runs and says build first" '[ "$rc" = "0" ] && grep -q "2 enabled core(s) have no built image" "$tmp/out.txt"'
expect "disabled core is not listed in the table" '! grep -q "^| mcu1_0" "$tmp/out.txt" && grep -q "mcu1_0 (off)" "$tmp/out.txt"'

out="$sdk/platform/out/J784S4"
mkdir -p "$out/R5F/FREERTOS/release" "$out/C7120/FREERTOS/release" "$out/R5F/FREERTOS/debug"
printf 'mcu2_0-built' >"$out/R5F/FREERTOS/release/vx_app_rtos_linux_mcu2_0.out"
printf 'c7x_1-built' >"$out/C7120/FREERTOS/release/vx_app_rtos_linux_c7x_1.out"
printf 'debug-only' >"$out/R5F/FREERTOS/debug/vx_app_rtos_linux_mcu2_0.out"
rc="$(run --psdk-path "$sdk" --soc j784s4)"
expect "built images are found with size" 'grep -q "^| mcu2_0 .* | 12 B, " "$tmp/out.txt" && grep -q "^| c7x_1 .* | 11 B, " "$tmp/out.txt"'
expect "no missing-build warning once built" '! grep -q "have no built image" "$tmp/out.txt"'
rc="$(run --psdk-path "$sdk" --soc j784s4 --profile debug)"
expect "--profile debug looks in the debug directory" 'grep -q "^| mcu2_0 .* | 10 B, " "$tmp/out.txt" && grep -q "1 enabled core(s) have no built image for profile debug" "$tmp/out.txt"'

staged="$sdk/psdk_fw/j784s4/vision_apps_evm"
mkdir -p "$staged"
printf 'mcu2_0-built' >"$staged/vx_app_rtos_linux_mcu2_0.out"
card="$tmp/card"
mkdir -p "$card/usr/lib/firmware/vision_apps_evm"
printf 'mcu2_0-built' >"$card/usr/lib/firmware/vision_apps_evm/vx_app_rtos_linux_mcu2_0.out"
ln -s vision_apps_evm/vx_app_rtos_linux_mcu2_0.out "$card/usr/lib/firmware/j784s4-main-r5f0_0-fw"
printf 'old' >"$card/usr/lib/firmware/vision_apps_evm/vx_app_rtos_linux_c7x_1.out"
printf 'staged-c7x' >"$staged/vx_app_rtos_linux_c7x_1.out"
rc="$(run --psdk-path "$sdk" --soc j784s4 --card-root "$card")"
expect "identical card image is reported as matching" 'grep -q "^| mcu2_0 .*image matches staged; link -> vision_apps_evm/vx_app_rtos_linux_mcu2_0.out" "$tmp/out.txt"'
expect "stale card image is flagged as differing" 'grep -q "^| c7x_1 .*image DIFFERS from staged; link missing" "$tmp/out.txt"'

before="$(find "$sdk" "$card" -type f -o -type l | sort | xargs -d '\n' stat -c '%n %s %Y' | md5sum)"
run --psdk-path "$sdk" --soc j784s4 --card-root "$card" >/dev/null
after="$(find "$sdk" "$card" -type f -o -type l | sort | xargs -d '\n' stat -c '%n %s %Y' | md5sum)"
expect "nothing is written to the SDK or the card" '[ "$before" = "$after" ]'

rc="$(run --psdk-path "$sdk" --soc j784s4 --profile fast)"
expect "invalid --profile is rejected" '[ "$rc" = "2" ]'

printf '\n%s failure(s)\n' "$fails"
[ "$fails" -eq 0 ]
