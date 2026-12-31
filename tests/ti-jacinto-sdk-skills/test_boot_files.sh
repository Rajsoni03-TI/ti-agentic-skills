#!/usr/bin/env bash
# Offline regression test for boot-files.py on fake boot directories. Never touches a real SD card.
# Run: bash tests/test_boot_files.sh
# shellcheck disable=SC2034  # out, err and rc are read by the condition strings passed to expect
set -u
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
tool="$repo/shared/ti-jacinto-sdk-skills/boot-files.py"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
fails=0
expect() {
    if eval "$2"; then printf 'PASS %s\n' "$1"; else printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); fi
}
run() { python3 "$tool" "$@" >"$tmp/out.txt" 2>"$tmp/err.txt"; echo $?; }
mk() { rm -rf "$tmp/b" "$tmp/r"; mkdir -p "$tmp/b" "$tmp/r/boot/dtb/ti"; }

mk
printf 'gp' >"$tmp/b/tiboot3.bin"; cp "$tmp/b/tiboot3.bin" "$tmp/b/tiboot3-j784s4-gp-evm.bin"
printf 'hs' >"$tmp/b/tiboot3-j784s4-hs-evm.bin"; printf 'hsfs' >"$tmp/b/tiboot3-j784s4-hs-fs-evm.bin"
: >"$tmp/b/tispl.bin"; : >"$tmp/b/u-boot.img"
printf 'dorprocboot=1\nname_overlays=ti/k3-j784s4-vision-apps.dtbo\n' >"$tmp/b/uEnv.txt"
: >"$tmp/r/boot/dtb/ti/k3-j784s4-vision-apps.dtbo"
rc="$(run "$tmp/b" --root-dir "$tmp/r")"
expect "U-Boot flow with overlay present: no problems, SoC guessed" '[ "$rc" = "0" ] && grep -q "SoC: j784s4" "$tmp/out.txt" && grep -q "^ok       U-Boot flow" "$tmp/out.txt"'
expect "tiboot3.bin is matched to the GP variant by hash" 'grep -q "byte-identical to the GP variant" "$tmp/out.txt"'
expect "overlay found is reported ok" 'grep -q "^ok       overlay ti/k3-j784s4-vision-apps.dtbo exists" "$tmp/out.txt"'

rm "$tmp/r/boot/dtb/ti/k3-j784s4-vision-apps.dtbo"
rc="$(run "$tmp/b" --root-dir "$tmp/r")"
expect "missing overlay is a PROBLEM, exit 1" '[ "$rc" = "1" ] && grep -q "^PROBLEM  overlay ti/k3-j784s4-vision-apps.dtbo not found" "$tmp/out.txt"'
rc="$(run "$tmp/b")"
expect "no --root-dir: overlay check is skipped with a hint" '[ "$rc" = "0" ] && grep -q "pass --root-dir" "$tmp/out.txt"'

printf 'hs-fs' >"$tmp/b/tiboot3.bin"; printf 'hsfs' >"$tmp/b/tiboot3.bin"
rc="$(run "$tmp/b")"
expect "tiboot3.bin matched to HS-FS" 'grep -q "byte-identical to the HS-FS variant" "$tmp/out.txt"'
printf 'custom' >"$tmp/b/tiboot3.bin"
rc="$(run "$tmp/b")"
expect "unknown tiboot3.bin is flagged as custom" 'grep -q "matches none of the variants" "$tmp/out.txt"'

printf 'dorprocboot=0\n' >"$tmp/b/uEnv.txt"
rc="$(run "$tmp/b")"
expect "dorprocboot=0 with U-Boot flow is a warning" '[ "$rc" = "0" ] && grep -q "^warn     dorprocboot=0 with the U-Boot flow" "$tmp/out.txt"'
rm "$tmp/b/uEnv.txt"
rc="$(run "$tmp/b")"
expect "no uEnv.txt is a warning" 'grep -q "^warn     no uEnv.txt" "$tmp/out.txt"'

mk
: >"$tmp/b/tiboot3.bin"; : >"$tmp/b/tifs.bin"; : >"$tmp/b/app"; : >"$tmp/b/lateapp1"; : >"$tmp/b/lateapp2"
: >"$tmp/b/atf_optee.appimage"; : >"$tmp/b/ifs_qnx.appimage"
printf 'dorprocboot=1\n' >"$tmp/b/uEnv.txt"
rc="$(run "$tmp/b" --soc j784s4)"
expect "SBL flow with dorprocboot=1 is a PROBLEM" '[ "$rc" = "1" ] && grep -q "^PROBLEM  dorprocboot=1 with the SBL flow" "$tmp/out.txt"'
expect "SBL QNX files are recognised" 'grep -q "^ok       SBL flow" "$tmp/out.txt" && grep -q "QNX files present" "$tmp/out.txt"'
printf 'dorprocboot=0\n' >"$tmp/b/uEnv.txt"
rc="$(run "$tmp/b" --soc j784s4)"
expect "SBL flow with dorprocboot=0 passes" '[ "$rc" = "0" ]'
rm "$tmp/b/app"
rc="$(run "$tmp/b" --soc j784s4)"
expect "SBL flow without app: still SBL, app named missing" '[ "$rc" = "1" ] && grep -q "SBL flow but missing: app" "$tmp/out.txt"'
rm "$tmp/b/lateapp1" "$tmp/b/lateapp2"; : >"$tmp/b/app"
rc="$(run "$tmp/b" --soc j784s4)"
expect "no lateapps is a warning" 'grep -q "^warn     no lateapp1 or lateapp2" "$tmp/out.txt"'

mk; : >"$tmp/b/tispl.bin"; : >"$tmp/b/u-boot.img"
rc="$(run "$tmp/b")"
expect "missing tiboot3.bin is a PROBLEM" '[ "$rc" = "1" ] && grep -q "tiboot3.bin is missing" "$tmp/out.txt"'
mk; : >"$tmp/b/tiboot3.bin"; : >"$tmp/b/tispl.bin"; : >"$tmp/b/u-boot.img"; : >"$tmp/b/app"
rc="$(run "$tmp/b")"
expect "U-Boot and SBL files together: warned, not guessed" 'grep -q "cannot tell which flow" "$tmp/out.txt"'
mk; : >"$tmp/b/tiboot3.bin"
rc="$(run "$tmp/b")"
expect "tiboot3.bin alone is a PROBLEM" '[ "$rc" = "1" ] && grep -q "neither U-Boot files" "$tmp/out.txt"'

before="$(find "$tmp" -type f | sort | xargs md5sum | md5sum)"
run "$tmp/b" >/dev/null
after="$(find "$tmp" -type f | sort | xargs md5sum | md5sum)"
expect "nothing is written" '[ "$before" = "$after" ]'

rc="$(run "$tmp/nowhere")"
expect "missing directory is exit 2" '[ "$rc" = "2" ]'
rc="$(run "$tmp/b" --soc am62x)"
expect "unsupported SoC is exit 2" '[ "$rc" = "2" ] && grep -q "unsupported SOC" "$tmp/err.txt"'
rc="$(run "$tmp/b" --root-dir "$tmp/nope")"
expect "bad --root-dir is exit 2" '[ "$rc" = "2" ]'

printf '\n%s failure(s)\n' "$fails"
[ "$fails" -eq 0 ]
