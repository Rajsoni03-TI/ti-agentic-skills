#!/usr/bin/env bash
# Offline test of tidl-models-check.py on fake file systems, plus the real targetfs when present.
# Run: bash tests/test_tidl_models.sh
# shellcheck disable=SC2034  # out, err and rc are read by the condition strings passed to expect
set -u
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
tool="$repo/shared/ti-jacinto-sdk-skills/tidl-models-check.py"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
fails=0
expect() {
    if eval "$2"; then printf 'PASS %s\n' "$1"; else printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); fi
}
run() { python3 "$tool" "$@" >"$tmp/out.txt" 2>"$tmp/err.txt"; echo $?; }

root="$tmp/root"
va="$root/opt/vision_apps"
models="$va/test_data/psdkra/tidl_models"
mkdir -p "$va" "$models"
cat >"$va/app_od.cfg" <<'CFG'
# comment line /opt/vision_apps/test_data/psdkra/tidl_models/tidl_net_commented.bin
tidl_network_file_path /opt/vision_apps/test_data/psdkra/tidl_models/tidl_net_m1.bin
tidl_config_file_path  /opt/vision_apps/test_data/psdkra/tidl_models/tidl_io_m1_1.bin
input_file_path /opt/vision_apps/test_data/psdkra/app_od_images
CFG
printf 'x' >"$models/tidl_net_m1.bin"; printf 'x' >"$models/tidl_io_m1_1.bin"; mkdir -p "$va/test_data/psdkra/app_od_images"
rc="$(run --root "$root" --soc j784s4)"
expect "everything present and paired: exit 0" '[ "$rc" = "0" ] && grep -q "3 path(s) in 1 config(s): 0 missing, 0 model(s) without a partner" "$tmp/out.txt"'
expect "commented-out path is ignored" '! grep -q "commented" "$tmp/out.txt"'
expect "model and data kinds are told apart" 'grep -q "| model | .*tidl_net_m1.bin" "$tmp/out.txt" && grep -q "| data | .*app_od_images" "$tmp/out.txt"'

rm "$models/tidl_io_m1_1.bin"
rc="$(run --root "$root" --soc j784s4)"
expect "missing io file: exit 1, named" '[ "$rc" = "1" ] && grep -q "tidl_io_m1_1.bin. | MISSING" "$tmp/out.txt"'
expect "net without its io partner is reported" 'grep -q "tidl_net_m1.bin. | yes (no matching net/io partner)" "$tmp/out.txt"'

printf 'x' >"$models/tidl_io_m1_1.bin"; rmdir "$va/test_data/psdkra/app_od_images"
rc="$(run --root "$root" --soc j784s4)"
expect "missing data directory: exit 1" '[ "$rc" = "1" ] && grep -q "app_od_images. | MISSING" "$tmp/out.txt"'
mkdir "$va/test_data/psdkra/app_od_images"

mkdir -p "$tmp/real/opt/vision_apps/test_data/psdkra/tidl_models"
cp "$va/app_od.cfg" /dev/null
printf 'tidl_network_file_path /opt/vision_apps/test_data/psdkra/tidl_models/tidl_net_onnx_yolo_8200_416.bin\ntidl_config_file_path /opt/vision_apps/test_data/psdkra/tidl_models/tidl_io_onnx_yolo_8200_416_1.bin\n' >"$tmp/real/opt/vision_apps/app_yolo.cfg"
printf 'x' >"$tmp/real/opt/vision_apps/test_data/psdkra/tidl_models/tidl_net_onnx_yolo_8200_416.bin"
printf 'x' >"$tmp/real/opt/vision_apps/test_data/psdkra/tidl_models/tidl_io_onnx_yolo_8200_416_1.bin"
rc="$(run --root "$tmp/real" --soc j784s4)"
expect "the SDK's own yolo net/io names pair up" '[ "$rc" = "0" ] && grep -q "2 path(s) in 1 config(s): 0 missing, 0 model(s) without a partner" "$tmp/out.txt"'

rc="$(run --root "$root" --soc j784s4 --demo nothing)"
expect "--demo with no match: exit 2" '[ "$rc" = "2" ]'
rc="$(run --root "$tmp/empty" --soc j784s4)"
expect "root without opt/vision_apps: exit 2" '[ "$rc" = "2" ] && grep -q "must contain opt/vision_apps" "$tmp/err.txt"'
rc="$(run --root "$root" --soc am62x)"
expect "unsupported SoC: exit 2" '[ "$rc" = "2" ]'
rc="$(run --root "$root" --tools)"
expect "--tools without --psdk-path: exit 2" '[ "$rc" = "2" ]'

printf 'tidl_network_file_path /opt/vision_apps/test_data/psdkra/j721e/tidl_models/tidl_net_m2.bin\n' >"$va/app_other.cfg"
rc="$(run --root "$root" --soc j784s4 --demo other)"
expect "path naming another SoC is warned about" 'grep -q "warning: paths name a different SoC than j784s4: j721e" "$tmp/out.txt"'

before="$(find "$root" "$tmp/sdk" -type f 2>/dev/null | sort | xargs md5sum | md5sum)"
run --root "$root" --soc j784s4 >/dev/null
after="$(find "$root" "$tmp/sdk" -type f 2>/dev/null | sort | xargs md5sum | md5sum)"
expect "nothing is written" '[ "$before" = "$after" ]'

sdk="$tmp/sdk"
mkdir -p "$sdk/sdk_builder" "$sdk/c7x-mma-tidl/tidl_tools"
printf 'CICD_TAG="X.1"\n' >"$sdk/setup.sh"; : >"$sdk/sdk_builder/Makefile"
ln -s ../ti_dl/out/tidl_model_import.out "$sdk/c7x-mma-tidl/tidl_tools/tidl_model_import.out"
: >"$sdk/c7x-mma-tidl/tidl_tools/tidl_model_import.so"
rc="$(run --root "$root" --soc j784s4 --demo od --psdk-path "$sdk" --tools)"
expect "--tools: dangling link is a build-first warning, present file is ok" 'grep -q "warn .*tidl_model_import.out is a link to a build output that does not exist" "$tmp/out.txt" && grep -q "ok .*tidl_model_import.so present" "$tmp/out.txt"'

real="${PSDK_TEST_PATH:-}"
if [ -d "$real/targetfs/opt/vision_apps" ]; then
    rc="$(run --root "$real/targetfs" --soc j784s4 --demo front_cam)"
    expect "real targetfs: four models named by app_front_cam.cfg are reported (no data set installed)" '[ "$rc" = "1" ] && grep -q "4 path(s) in 1 config(s)" "$tmp/out.txt"'
fi

printf '\n%s failure(s)\n' "$fails"
[ "$fails" -eq 0 ]
