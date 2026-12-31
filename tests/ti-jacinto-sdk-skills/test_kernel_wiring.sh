#!/usr/bin/env bash
# Offline test of kernel-wiring.py: a fake SDK with one fully wired kernel, then each link removed in
# turn must be reported missing and by name. Also runs on the real checkout when present.
# Run: bash tests/test_kernel_wiring.sh
# shellcheck disable=SC2034  # out, err and rc are read by the condition strings passed to expect
set -u
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
tool="$repo/shared/ti-jacinto-sdk-skills/kernel-wiring.py"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
fails=0
expect() {
    if eval "$2"; then printf 'PASS %s\n' "$1"; else printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); fi
}
run() { python3 "$tool" "$@" >"$tmp/out.txt" 2>"$tmp/err.txt"; echo $?; }

build() {
    rm -rf "$tmp/sdk"
    sdk="$tmp/sdk"
    mod="$sdk/app_kernels/kernels/img_proc"
    mkdir -p "$sdk/sdk_builder" "$mod/include/TI" "$mod/host" "$mod/target/c7x/my_kern" "$sdk/platform/rtos/j784s4/common/src"
    printf 'CICD_TAG="X.1"\n' >"$sdk/setup.sh"
    : >"$sdk/sdk_builder/Makefile"
    printf '#define TIVX_C7X_KERNEL_MY_KERN_NAME "com.ti.img_proc.c7x.my_kern"\n' >"$mod/include/TI/tivx_img_proc_kernels.h"
    printf 'void x(void){ vxGetKernelByName(c, TIVX_C7X_KERNEL_MY_KERN_NAME); }\n' >"$mod/host/tivx_my_kern.c"
    printf 'CSOURCES += tivx_my_kern.c\n' >"$mod/host/concerto.mak"
    printf 'void tivxRegisterMyKernC7xKernels(void){}\n' >"$mod/target/c7x/my_kern/vx_my_kern_target.c"
    printf 'TARGET := vx_target_kernels_my_kern\n' >"$mod/target/c7x/my_kern/concerto.mak"
    printf 'void init(void){ tivxRegisterMyKernC7xKernels(); }\n' >"$sdk/platform/rtos/j784s4/common/src/app_init.c"
    printf 'SYS_STATIC_LIBS += vx_target_kernels_my_kern\n' >"$sdk/platform/rtos/j784s4/concerto_c7x_inc.mak"
}

build
rc="$(run my_kern --psdk-path "$sdk" --soc j784s4)"
expect "fully wired fake kernel passes" '[ "$rc" = "0" ] && ! grep -q "^MISSING" "$tmp/out.txt" && grep -q "All links found" "$tmp/out.txt"'

build; rm "$mod/include/TI/tivx_img_proc_kernels.h"
rc="$(run my_kern --psdk-path "$sdk" --soc j784s4)"
expect "no name macro: not declared" '[ "$rc" = "1" ] && grep -q "^MISSING  kernel name macro" "$tmp/out.txt"'
build; rm "$mod/host/tivx_my_kern.c"
rc="$(run my_kern --psdk-path "$sdk" --soc j784s4)"
expect "no host source is named" '[ "$rc" = "1" ] && grep -q "^MISSING  host source" "$tmp/out.txt"'
build; rm "$mod/target/c7x/my_kern/vx_my_kern_target.c"
rc="$(run my_kern --psdk-path "$sdk" --soc j784s4)"
expect "no target source is named" '[ "$rc" = "1" ] && grep -q "^MISSING  target source" "$tmp/out.txt"'
build; printf 'CSOURCES += other.c\n' >"$mod/host/concerto.mak"
rc="$(run my_kern --psdk-path "$sdk" --soc j784s4)"
expect "host file not in concerto.mak is named" '[ "$rc" = "1" ] && grep -q "^MISSING  host build rule" "$tmp/out.txt"'
build; printf 'CSOURCES := $(call all-c-files)\n' >"$mod/host/concerto.mak"
rc="$(run my_kern --psdk-path "$sdk" --soc j784s4)"
expect "all-c-files counts as compiled" '[ "$rc" = "0" ]'
build; rm "$mod/target/c7x/my_kern/concerto.mak"
rc="$(run my_kern --psdk-path "$sdk" --soc j784s4)"
expect "no target concerto.mak is named" '[ "$rc" = "1" ] && grep -q "^MISSING  target build rule" "$tmp/out.txt"'
build; printf 'void x(void){}\n' >"$mod/host/tivx_my_kern.c"
rc="$(run my_kern --psdk-path "$sdk" --soc j784s4)"
expect "host never uses the name macro: no node creation" '[ "$rc" = "1" ] && grep -q "^MISSING  node creation function" "$tmp/out.txt"'
build; printf 'void init(void){}\n' >"$sdk/platform/rtos/j784s4/common/src/app_init.c"
rc="$(run my_kern --psdk-path "$sdk" --soc j784s4)"
expect "register function never called by app_init" '[ "$rc" = "1" ] && grep -q "^MISSING  j784s4 app_init calls it" "$tmp/out.txt"'
build; printf '# SYS_STATIC_LIBS += vx_target_kernels_my_kern\n' >"$sdk/platform/rtos/j784s4/concerto_c7x_inc.mak"
rc="$(run my_kern --psdk-path "$sdk" --soc j784s4)"
expect "commented-out link line is not accepted silently" 'grep -q "every link line found is commented out" "$tmp/out.txt"'
build; : >"$sdk/platform/rtos/j784s4/concerto_c7x_inc.mak"
rc="$(run my_kern --psdk-path "$sdk" --soc j784s4)"
expect "library never linked" '[ "$rc" = "1" ] && grep -q "^MISSING  j784s4 links the library" "$tmp/out.txt"'
rc="$(run my_kern --psdk-path "$sdk" --soc j721e)"
expect "other SoC with no platform entry: app_init and link are missing" '[ "$rc" = "1" ] && grep -q "^MISSING  j721e app_init calls it" "$tmp/out.txt"'

build
rc="$(run --list --psdk-path "$sdk" --soc j784s4)"
expect "--list shows the kernel name" '[ "$rc" = "0" ] && grep -q "com.ti.img_proc.c7x.my_kern" "$tmp/out.txt"'
rc="$(run --psdk-path "$sdk" --soc j784s4)"
expect "no kernel and no --list is exit 2" '[ "$rc" = "2" ]'
rc="$(run 'x;rm' --psdk-path "$sdk" --soc j784s4)"
expect "odd kernel name is rejected" '[ "$rc" = "2" ]'
before="$(find "$tmp/sdk" -type f | sort | xargs md5sum | md5sum)"
run my_kern --psdk-path "$sdk" --soc j784s4 >/dev/null
after="$(find "$tmp/sdk" -type f | sort | xargs md5sum | md5sum)"
expect "nothing is written" '[ "$before" = "$after" ]'

real="${PSDK_TEST_PATH:-}"
if [ -d "$real/app_kernels/kernels/img_proc" ]; then
    for soc in j721e j721s2 j722s j742s2 j784s4; do
        rc="$(run img_add --psdk-path "$real" --soc "$soc")"
        expect "real checkout $soc: img_add fully wired" '[ "$rc" = "0" ]'
    done
fi

printf '\n%s failure(s)\n' "$fails"
[ "$fails" -eq 0 ]
