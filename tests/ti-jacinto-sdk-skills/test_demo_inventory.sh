#!/usr/bin/env bash
# Offline test of demo-inventory.py on a fake SDK tree, plus a check on the real checkout when present.
# Run: bash tests/test_demo_inventory.sh
# shellcheck disable=SC2034  # out, err and rc are read by the condition strings passed to expect
set -u
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
tool="$repo/shared/ti-jacinto-sdk-skills/demo-inventory.py"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
fails=0
expect() {
    if eval "$2"; then printf 'PASS %s\n' "$1"; else printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); fi
}
run() { python3 "$tool" "$@" >"$tmp/out.txt" 2>"$tmp/err.txt"; echo $?; }

sdk="$tmp/Processor-SDK-TDA"
fs="$sdk/vision_apps/apps/basic_demos/app_linux_fs_files"
mkdir -p "$sdk/sdk_builder" "$fs/vision_apps_all" "$fs/vision_apps_evm" "$fs/vision_apps_lite"
printf 'CICD_TAG="X.1"\n' >"$sdk/setup.sh"
: >"$sdk/sdk_builder/Makefile"
printf '/opt/vision_apps/vx_app_tidl.out --cfg app_oc.cfg\n' >"$fs/vision_apps_evm/run_app_tidl.sh"
printf 'tidl_config_file_path /opt/vision_apps/test_data/tivx/tidl_models/io.bin\ninput_file_path /opt/vision_apps/test_data/psdkra/app_tidl\ndisplay_option 1\nis_interactive 1\n' >"$fs/vision_apps_evm/app_oc.cfg"
printf '/opt/vision_apps/vx_app_single_cam.out --cfg app_single_cam.cfg\n' >"$fs/vision_apps_evm/run_app_single_cam.sh"
printf 'sensor_index 0\nfile_read_enable 0\nis_interactive 0\n' >"$fs/vision_apps_evm/app_single_cam.cfg"
printf '/opt/vision_apps/vx_app_single_cam.out --cfg app_single_cam.cfg\n' >"$fs/vision_apps_lite/run_app_single_cam.sh"
printf 'sensor_index 0\nfile_read_enable 1\nis_interactive 0\n' >"$fs/vision_apps_lite/app_single_cam.cfg"
printf '/opt/vision_apps/vx_app_od_cam.out --cfg app_od_cam.cfg\n' >"$fs/vision_apps_evm/run_app_od_cam.sh"
printf 'display_option 1\n' >"$fs/vision_apps_evm/app_od_cam.cfg"
printf '/opt/vision_apps/vx_app_c7x_kernel.out --cfg app_c7x.cfg\n' >"$fs/vision_apps_all/run_app_c7x.sh"
printf 'input_file_1 /opt/vision_apps/test_data/psdkra/app_c7x/a.bin\n' >"$fs/vision_apps_all/app_c7x.cfg"
printf 'echo hello\n' >"$fs/vision_apps_evm/run_nothing.sh"
printf '# comment only /opt/vision_apps/vx_app_ignored.out\n' >"$fs/vision_apps_evm/run_commented.sh"

rc="$(run --psdk-path "$sdk" --soc j784s4)"
expect "runs on a fake tree" '[ "$rc" = "0" ]'
expect "evm folder for j784s4, lite folder not used" 'grep -q "vision_apps_all, vision_apps_evm" "$tmp/out.txt"'
expect "tidl demo: model folder, test data, loops, display" 'grep -q "^| run_app_tidl.sh | vx_app_tidl.out | app_oc.cfg | yes | files: psdkra/app_tidl; models: tivx/tidl_models | 1 |" "$tmp/out.txt"'
expect "camera config is a live sensor" 'grep -q "^| run_app_single_cam.sh .*| no | live sensor |" "$tmp/out.txt"'
expect "camera named but not in the config is flagged as likely" 'grep -q "^| run_app_od_cam.sh .*camera likely" "$tmp/out.txt"'
expect "c7x demo reads test data" 'grep -q "^| run_app_c7x.sh .*files: psdkra/app_c7x" "$tmp/out.txt"'
expect "scripts without a binary are skipped" '! grep -q "run_nothing\|run_commented\|vx_app_ignored" "$tmp/out.txt"'
expect "count is right" 'grep -q "^4 script(s) launch" "$tmp/out.txt"'

rc="$(run --psdk-path "$sdk" --soc j722s)"
expect "j722s uses the lite folder and its own config" 'grep -q "vision_apps_all, vision_apps_lite" "$tmp/out.txt" && grep -q "^| run_app_single_cam.sh .*| no | files (file_read_enable=1) |" "$tmp/out.txt"'
rc="$(run --psdk-path "$sdk" --soc j784s4 --demo tidl)"
expect "--demo filters" 'grep -q "^1 script(s)" "$tmp/out.txt"'
rc="$(run --psdk-path "$sdk" --soc am62x)"
expect "unsupported SoC fails" '[ "$rc" != "0" ]'

real="${PSDK_TEST_PATH:-}"
if [ -d "$real/vision_apps/apps/basic_demos/app_linux_fs_files" ]; then
    for soc in j721e j721s2 j722s j742s2 j784s4; do
        rc="$(run --psdk-path "$real" --soc "$soc")"
        expect "real checkout $soc: lists demos" '[ "$rc" = "0" ] && grep -qE "^[0-9]+ script\(s\) launch" "$tmp/out.txt" && grep -q "run_app_tidl_od_cam.sh\|run_app_tidl_od_cam_am62a.sh" "$tmp/out.txt"'
    done
    rc="$(run --psdk-path "$real" --soc j722s)"
    expect "real checkout j722s: lite folder, and an evm-only script is absent" 'grep -q "vision_apps_lite" "$tmp/out.txt" && ! grep -q "run_app_tidl_avp3.sh" "$tmp/out.txt"'
fi

printf '\n%s failure(s)\n' "$fails"
[ "$fails" -eq 0 ]
