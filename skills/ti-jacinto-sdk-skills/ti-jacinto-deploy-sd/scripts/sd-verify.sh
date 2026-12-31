#!/usr/bin/env bash
# Read-only check of an installed Jacinto Linux SD card through its mount points.
#
# Usage: sd-verify.sh [--boot-mount PATH] [--root-mount PATH]
#   Defaults: /media/$USER/boot and /media/$USER/root (what the SDK scripts use).
#
# Reads the two mounted partitions only; never writes. Exits 1 if a required item is missing.
# The expected files come from a j784s4 SPL vision apps boot tarball and root tarball found
# locally (their release version is not recorded) and from the install rules. A card for
# another SoC or release may name things differently, so a MISSING line is a prompt to look,
# not proof of a bad card.

set -u

user="${USER:-$(id -un)}"
boot="/media/$user/boot"
root="/media/$user/root"

while [ $# -gt 0 ]; do
    case "$1" in
        --boot-mount)
            boot="${2:-}"
            shift 2 || break
            ;;
        --root-mount)
            root="${2:-}"
            shift 2 || break
            ;;
        -h | --help)
            sed -n '2,10p' "${BASH_SOURCE[0]}"
            exit 0
            ;;
        *)
            echo "sd-verify: unknown argument $1" >&2
            exit 2
            ;;
    esac
done

fail=0
ok() { printf 'ok       %s\n' "$*"; }
warn() { printf 'warning  %s\n' "$*"; }
miss() {
    printf 'MISSING  %s\n' "$*"
    fail=1
}

for pair in "boot:$boot" "root:$root"; do
    label="${pair%%:*}"
    path="${pair#*:}"
    if [ -z "$path" ] || [ ! -d "$path" ]; then
        miss "$label partition is not mounted at '$path'"
        continue
    fi
    if mountpoint -q "$path" 2>/dev/null; then
        ok "$label mounted at $path"
    else
        warn "$path exists but is not a mount point; you may be looking at a plain directory on the host disk"
        fail=1
    fi
done
[ "$fail" -ne 0 ] && {
    echo "sd-verify failed" >&2
    exit 1
}

echo
echo "== Boot partition"
for f in uEnv.txt u-boot.img tispl.bin; do
    if [ -f "$boot/$f" ]; then ok "$f"; else miss "$f"; fi
done
if compgen -G "$boot/tiboot3*.bin" >/dev/null; then
    ok "tiboot3*.bin: $(find "$boot" -maxdepth 1 -name 'tiboot3*.bin' -printf '%f ' | cut -c1-110)"
else
    miss "tiboot3*.bin"
fi
[ -f "$boot/version" ] && ok "version file: $(head -n 1 "$boot/version")"

echo
echo "== Root partition"
if [ -f "$root/opt/vision_apps/vision_apps_init.sh" ]; then ok "opt/vision_apps/vision_apps_init.sh"; else miss "opt/vision_apps/vision_apps_init.sh"; fi
if [ -f "$root/opt/vision_apps/run_app_tidl.sh" ]; then ok "opt/vision_apps/run_app_tidl.sh"; else miss "opt/vision_apps/run_app_tidl.sh"; fi

outs="$(find "$root/opt/vision_apps" -maxdepth 1 -name '*.out' 2>/dev/null | wc -l)"
if [ "$outs" -gt 0 ]; then
    ok "$outs demo executable(s) in opt/vision_apps"
else
    miss "no *.out demo executables in opt/vision_apps (the build was not copied; build first)"
fi

fw="$root/usr/lib/firmware/vision_apps_evm"
if [ -d "$fw" ] && [ -n "$(find "$fw" -mindepth 1 -maxdepth 1 2>/dev/null | head -n 1)" ]; then
    ok "firmware directory has $(find "$fw" -mindepth 1 -maxdepth 1 | wc -l) entries"
else
    miss "usr/lib/firmware/vision_apps_evm is missing or empty"
fi

if [ -d "$root/opt/vision_apps/test_data" ] && [ -n "$(find "$root/opt/vision_apps/test_data" -mindepth 1 -maxdepth 1 2>/dev/null | head -n 1)" ]; then
    ok "test data present: $(find "$root/opt/vision_apps/test_data" -mindepth 1 -maxdepth 1 -printf '%f ' | cut -c1-100)"
else
    warn "opt/vision_apps/test_data is empty or absent; most demos need the data set (install it once)"
fi

used="$(df -Pk "$root" | awk 'NR==2 {print int($3/1024/1024*10)/10}')"
ok "root partition uses about ${used} GiB"

if [ "$fail" -ne 0 ]; then
    echo "sd-verify failed" >&2
    exit 1
fi
echo "sd-verify passed"
