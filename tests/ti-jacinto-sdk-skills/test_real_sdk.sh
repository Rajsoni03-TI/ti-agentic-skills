#!/usr/bin/env bash
# Runs the SDK-reading scripts against a real CICD checkout, read-only, for all five SoCs.
# Usage: PSDK_TEST_PATH=/path/to/Processor-SDK-TDA bash tests/test_real_sdk.sh
# Exits 77 (skipped) when PSDK_TEST_PATH is unset or has no sdk_builder.
# Asserts only what holds for any CICD checkout, built or not: it never expects a build output.
# shellcheck disable=SC2034  # out, err and rc are read by the condition strings passed to expect
set -u
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
shared="$repo/shared/ti-jacinto-sdk-skills"
sdk="${PSDK_TEST_PATH:-}"
if [ ! -f "$sdk/sdk_builder/Makefile" ]; then
    echo "SKIP no SDK at $sdk (set PSDK_TEST_PATH)"
    exit 77
fi
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
fails=0
expect() {
    if eval "$2"; then printf 'PASS %s\n' "$1"; else printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); fi
}
run() { "$@" >"$tmp/out.txt" 2>"$tmp/err.txt"; echo $?; }

declare -A cores=(
    [j721e]="C6x_1 C6x_2 C7x_1 MCU2_0 MCU2_1 MCU3_0 MCU3_1"
    [j721s2]="C7x_1 C7x_2 MCU2_0 MCU2_1 MCU3_0 MCU3_1"
    [j722s]="C7x_1 C7x_2 MCU2_0"
    [j742s2]="C7x_1 C7x_2 C7x_3 MCU2_0 MCU2_1 MCU3_0 MCU3_1 MCU4_0 MCU4_1"
    [j784s4]="C7x_1 C7x_2 C7x_3 C7x_4 MCU2_0 MCU2_1 MCU3_0 MCU3_1 MCU4_0 MCU4_1"
)
prefix=(j721e:j7 j721s2:j721s2 j722s:j722s j742s2:j742s2 j784s4:j784s4)

for entry in "${prefix[@]}"; do
    soc="${entry%%:*}"
    pre="${entry##*:}"
    rc="$(run python3 "$shared/gen-sdk-facts.py" --psdk-path "$sdk" --soc "$soc")"
    expect "$soc: gen-sdk-facts runs" '[ "$rc" = "0" ]'
    expect "$soc: SoC and cicd track reported" 'grep -q "| SoC | '"$soc"' |" "$tmp/out.txt" && grep -q "| Track | cicd |" "$tmp/out.txt"'
    for core in ${cores[$soc]}; do
        expect "$soc: $core enabled" 'grep -q "^Enabled cores: .*\b'"$core"'\b" "$tmp/out.txt"'
    done
    expect "$soc: firmware links use prefix $pre-" 'grep -q "\`'"$pre"'-c71_0-fw\`" "$tmp/out.txt" || grep -q "\`'"$pre"'-main-r5f0_0-fw\`" "$tmp/out.txt"'
    expect "$soc: memory map is parsed or explained" 'grep -q "^| Region | Address | Size |" "$tmp/out.txt" || grep -q "does not exist yet\|No .app_mem_map.h. found" "$tmp/out.txt"'
    expect "$soc: PROFILE and TARGET_SOC flags resolved" 'grep -q "| .PROFILE. |" "$tmp/out.txt" && grep -qi "| .TARGET_SOC. | .'"$soc"'. |" "$tmp/out.txt"'

    rc="$(run python3 "$shared/fw-plan.py" --psdk-path "$sdk" --soc "$soc")"
    expect "$soc: fw-plan runs" '[ "$rc" = "0" ]'
    for core in ${cores[$soc]}; do
        lc="$(echo "$core" | tr '[:upper:]' '[:lower:]')"
        expect "$soc: fw-plan lists $lc" 'grep -q "^| '"$lc"' |" "$tmp/out.txt"'
    done
done

# --card-root: a card tree is not part of the checkout, so build a small one in the temp dir.
card="$tmp/card"
mkdir -p "$card/usr/lib/firmware/vision_apps_evm"
printf 'x' >"$card/usr/lib/firmware/vision_apps_evm/vx_app_rtos_linux_mcu2_0.out"
ln -s vision_apps_evm/vx_app_rtos_linux_mcu2_0.out "$card/usr/lib/firmware/j784s4-main-r5f0_0-fw"
ln -s vision_apps_evm/gone.out "$card/usr/lib/firmware/j784s4-main-r5f0_1-fw"
rc="$(run python3 "$shared/fw-plan.py" --psdk-path "$sdk" --soc j784s4 --card-root "$card")"
expect "card: fw-plan runs with --card-root" '[ "$rc" = "0" ]'
expect "card: present image and link are reported" 'grep -q "^| mcu2_0 .*image present; link -> vision_apps_evm/vx_app_rtos_linux_mcu2_0.out" "$tmp/out.txt"'
expect "card: broken link is flagged" 'grep -q "^| mcu2_1 .*image missing; link -> vision_apps_evm/gone.out; link is broken" "$tmp/out.txt"'
expect "card: core with nothing on the card is flagged" 'grep -q "^| mcu3_0 .*image missing; link missing" "$tmp/out.txt"'
rc="$(run python3 "$shared/fw-plan.py" --psdk-path "$sdk" --soc j784s4 --card-root "$tmp/nope")"
expect "card: bad --card-root fails" '[ "$rc" != "0" ] && grep -q "not a directory" "$tmp/err.txt"'
rc="$(run python3 "$shared/fw-plan.py" --psdk-path "$sdk" --soc am62x)"
expect "fw-plan: unsupported SoC fails" '[ "$rc" != "0" ] && grep -q "unsupported SOC" "$tmp/err.txt"'

before="$(git -C "$sdk" status --porcelain 2>/dev/null | md5sum)"
run python3 "$shared/fw-plan.py" --psdk-path "$sdk" --soc j784s4 >/dev/null
after="$(git -C "$sdk" status --porcelain 2>/dev/null | md5sum)"
expect "SDK tree is unchanged by the scripts" '[ "$before" = "$after" ] && [ ! -e "$sdk/psdk_fw" ]'

printf '\n%s failure(s)\n' "$fails"
[ "$fails" -eq 0 ]
