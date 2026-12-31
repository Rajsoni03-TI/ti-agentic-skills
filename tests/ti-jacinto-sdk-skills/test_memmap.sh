#!/usr/bin/env bash
# Offline test of memmap-check.py: small headers and overlays compiled with dtc, where the right answer
# is known. Skips the overlay cases when dtc is missing. Also runs on the real checkout when present.
# Run: bash tests/test_memmap.sh
# shellcheck disable=SC2034  # out, err and rc are read by the condition strings passed to expect
set -u
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
tool="$repo/shared/ti-jacinto-sdk-skills/memmap-check.py"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
fails=0
expect() {
    if eval "$2"; then printf 'PASS %s\n' "$1"; else printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); fi
}
run() { python3 "$tool" "$@" >"$tmp/out.txt" 2>"$tmp/err.txt"; echo $?; }

hdr() { # name addr size ...
    : >"$tmp/h.h"
    while [ $# -ge 3 ]; do
        printf '#define %s_ADDR (0x%Xu)\n#define %s_SIZE (0x%Xu)\n' "$1" "$2" "$1" "$3" >>"$tmp/h.h"
        shift 3
    done
}

hdr DDR_MCU2_0_IPC 0xA2000000 0x100000 DDR_MCU2_0_DTS 0xA2100000 0x1F00000 APP_LOG_MEM 0xAF000000 0x40000
rc="$(run --header "$tmp/h.h" --soc j784s4)"
expect "clean header: no problems" '[ "$rc" = "0" ] && grep -q "no problems found" "$tmp/out.txt"'

hdr A 0x1000 0x1000 B 0x1800 0x1000
rc="$(run --header "$tmp/h.h" --soc j784s4)"
expect "overlapping regions are a PROBLEM naming both" '[ "$rc" = "1" ] && grep -q "PROBLEM  A \[0x1000, 0x2000) overlaps B" "$tmp/out.txt"'

hdr A 0x1000 0x1000 B 0x2000 0x1000
rc="$(run --header "$tmp/h.h" --soc j784s4)"
expect "adjacent regions are not an overlap" '[ "$rc" = "0" ]'

# Overlaps the SDK headers have on purpose.
hdr DDR_MCU1_0_DTS 0x1000 0x3000 DDR_MCU1_0_RESOURCE_TABLE 0x1000 0x400 DDR_MCU1_0 0x1400 0x2C00 \
    DDR_SHARED_MEM 0x8000 0x2000 DDR_SHARED_MEM_HOST0 0x8000 0x1000 DDR_SHARED_MEM_HOST1 0x9000 0x1000 \
    DDR_C7X_1_SCRATCH_PHYS 0x880000000 0x1000 DDR_C7X_2_1_SCRATCH_PHYS 0x880000000 0x1000 \
    L2RAM_C66x_1 0x800000 0x1000 L2RAM_C66x_2 0x800000 0x1000
rc="$(run --header "$tmp/h.h" --soc j784s4)"
expect "carve-outs, shared-memory parts, C7x views and local SRAM are not problems" '[ "$rc" = "0" ]'

hdr DDR_MCU1_0_DTS 0x1000 0x3000 DDR_MCU2_0 0x2000 0x400
rc="$(run --header "$tmp/h.h" --soc j784s4)"
expect "another core inside a carve-out is a PROBLEM" '[ "$rc" = "1" ]'

hdr DDR_MCU1_0_DTS 0x1000 0x3000 DDR_MCU1_0 0x2000 0x4000
rc="$(run --header "$tmp/h.h" --soc j784s4)"
expect "a region that sticks out of its carve-out is a PROBLEM" '[ "$rc" = "1" ]'

hdr DDR_C7X_1_SCRATCH_PHYS 0x880000000 0x1000 DDR_C7X_2_SCRATCH_PHYS 0x880000000 0x1000
rc="$(run --header "$tmp/h.h" --soc j784s4)"
expect "two cores' own scratch at one address is a PROBLEM" '[ "$rc" = "1" ]'

printf '#define ONLY_ADDR (0x10u)\n' >"$tmp/h.h"
rc="$(run --header "$tmp/h.h" --soc j784s4)"
expect "a region with only ADDR is a PROBLEM" '[ "$rc" = "1" ] && grep -q "ONLY has only ADDR" "$tmp/out.txt"'

rc="$(run --header "$tmp/none.h" --soc j784s4)"
expect "missing header file: exit 2" '[ "$rc" = "2" ]'
rc="$(run --header "$tmp/h.h" --soc am62x)"
expect "unsupported SoC: exit 2" '[ "$rc" = "2" ]'

if command -v dtc >/dev/null 2>&1; then
    mkov() { # file, then lines of dts body
        local out="$1"; shift
        { printf '/dts-v1/;\n/plugin/;\n/ { fragment@0 { target-path = "/"; __overlay__ { reserved-memory { #address-cells = <2>; #size-cells = <2>; ranges;\n'
          cat; printf '}; }; }; };\n'; } >"$tmp/ov.dts"
        dtc -@ -I dts -O dtb -o "$out" "$tmp/ov.dts" 2>/dev/null
    }
    hdr DDR_MCU2_0_IPC 0xA2000000 0x100000 DDR_MCU2_0_DTS 0xA2100000 0x1F00000
    mkov "$tmp/good.dtbo" <<'DTS'
vision_apps_main_r5fss0_core0_dma_memory_region: vision-apps-r5f-dma-memory@a2000000 { reg = <0x00 0xa2000000 0x00 0x100000>; no-map; };
vision_apps_main_r5fss0_core0_memory_region: vision-apps-r5f-memory@a2100000 { reg = <0x00 0xa2100000 0x00 0x1f00000>; no-map; };
DTS
    rc="$(run --header "$tmp/h.h" --soc j784s4 --dtbo "$tmp/good.dtbo")"
    expect "matching overlay: per-core labels agree, no problems" '[ "$rc" = "0" ] && grep -q "all 2 per-core region label(s) in the overlay match the header exactly" "$tmp/out.txt"'

    mkov "$tmp/size.dtbo" <<'DTS'
vision_apps_main_r5fss0_core0_dma_memory_region: vision-apps-r5f-dma-memory@a2000000 { reg = <0x00 0xa2000000 0x00 0x100000>; no-map; };
vision_apps_main_r5fss0_core0_memory_region: vision-apps-r5f-memory@a2100000 { reg = <0x00 0xa2100000 0x00 0x2f00000>; no-map; };
DTS
    rc="$(run --header "$tmp/h.h" --soc j784s4 --dtbo "$tmp/size.dtbo")"
    expect "overlay region larger than the header's: PROBLEM from the label check" '[ "$rc" = "1" ] && grep -q "PROBLEM  core region vision_apps_main_r5fss0_core0_memory_region .* DDR_MCU2_0_DTS" "$tmp/out.txt"'
    expect "...and the overlay-not-covered check names the extra memory" 'grep -q "is not covered by header regions" "$tmp/out.txt"'

    mkov "$tmp/addr.dtbo" <<'DTS'
vision_apps_main_r5fss0_core0_dma_memory_region: vision-apps-r5f-dma-memory@a3000000 { reg = <0x00 0xa3000000 0x00 0x100000>; no-map; };
vision_apps_main_r5fss0_core0_memory_region: vision-apps-r5f-memory@a2100000 { reg = <0x00 0xa2100000 0x00 0x1f00000>; no-map; };
DTS
    rc="$(run --header "$tmp/h.h" --soc j784s4 --dtbo "$tmp/addr.dtbo")"
    expect "overlay core region at another address: PROBLEM naming DDR_MCU2_0_IPC" '[ "$rc" = "1" ] && grep -q "DDR_MCU2_0_IPC" "$tmp/out.txt" && grep -q "header DDR_MCU2_0_IPC .* is not inside any overlay" "$tmp/out.txt"'

    mkov "$tmp/merged.dtbo" <<'DTS'
vision_apps_main_r5fss0_core0_dma_memory_region: vision-apps-r5f-dma-memory@a2000000 { reg = <0x00 0xa2000000 0x00 0x100000>; no-map; };
vision-apps-r5f-memory@a2100000 { reg = <0x00 0xa2100000 0x00 0x1000000>; no-map; };
vision-apps-r5f-memory@a3100000 { reg = <0x00 0xa3100000 0x00 0xf00000>; no-map; };
DTS
    rc="$(run --header "$tmp/h.h" --soc j784s4 --dtbo "$tmp/merged.dtbo")"
    expect "a header region split across two touching nodes is covered" '[ "$rc" = "0" ]'

    mkdir -p "$tmp/root/boot/dtb/ti"; cp "$tmp/good.dtbo" "$tmp/root/boot/dtb/ti/k3-j784s4-vision-apps.dtbo"
    rc="$(run --header "$tmp/h.h" --soc j784s4 --root-dir "$tmp/root")"
    expect "--root-dir finds boot/dtb/ti/k3-<soc>-vision-apps.dtbo" '[ "$rc" = "0" ] && grep -q "Overlay:" "$tmp/out.txt"'
    rc="$(run --header "$tmp/h.h" --soc j784s4 --root-dir "$tmp/none")"
    expect "--root-dir without the overlay: exit 1 and the path named" '[ "$rc" = "1" ] && grep -q "k3-j784s4-vision-apps.dtbo not found" "$tmp/err.txt"'
    printf 'not a dtb' >"$tmp/bad.dtbo"
    rc="$(run --header "$tmp/h.h" --soc j784s4 --dtbo "$tmp/bad.dtbo")"
    expect "unreadable overlay: exit 1, not a crash" '[ "$rc" = "1" ]'
else
    echo "SKIP overlay cases: dtc not installed"
fi

snapshot() { find "$tmp" -type f ! -name out.txt ! -name err.txt | sort | xargs md5sum | md5sum; }
before="$(snapshot)"
run --header "$tmp/h.h" --soc j784s4 >/dev/null
after="$(snapshot)"
expect "nothing is written" '[ "$before" = "$after" ]'

real="${PSDK_TEST_PATH:-}"
if [ -d "$real/targetfs/usr/include/processor_sdk/platform/memory_map" ] && command -v dtc >/dev/null 2>&1; then
    rc="$(run --psdk-path "$real" --soc j784s4 --root-dir "$real/targetfs")"
    expect "real targetfs j784s4: runs to a RESULT line (0 or 1, never a crash)" '{ [ "$rc" = "0" ] || [ "$rc" = "1" ]; } && grep -q "^RESULT:" "$tmp/out.txt"'
fi

printf '\n%s failure(s)\n' "$fails"
[ "$fails" -eq 0 ]
