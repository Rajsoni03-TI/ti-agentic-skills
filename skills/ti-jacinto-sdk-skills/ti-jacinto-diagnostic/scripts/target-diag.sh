#!/bin/sh
# On-target health report for a Jacinto EVM running the PSDK Linux image. Read-only.
#
# Run it ON THE BOARD (copy it over, or pipe it: ssh root@<ip> sh -s < target-diag.sh).
# POSIX sh only, so it works with the busybox shell on the target. It reads /proc, /sys,
# /lib/firmware and /opt/vision_apps and runs 'dmesg' and 'ps'; it never writes, loads
# modules or starts or stops cores. Run it as root: without root, dmesg and /proc/iomem
# are restricted and the report says so instead of passing those checks.
#
# Usage: target-diag.sh [SOC]
#   SOC  j721e | j721s2 | j722s | j742s2 | j784s4; guessed from /proc/device-tree/model if omitted.
#
# Test hook: DIAG_ROOT=<dir> reads <dir>/sys, <dir>/proc, <dir>/lib/firmware, <dir>/opt and the
# kernel log from <dir>/dmesg.txt instead of the live system.
#
# Exit status: 0 no problems found, 1 at least one problem, 2 bad usage.

R="${DIAG_ROOT:-}"
problems=0
ok() { printf 'ok       %s\n' "$*"; }
warn() { printf 'warning  %s\n' "$*"; }
bad() {
    printf 'PROBLEM  %s\n' "$*"
    problems=$((problems + 1))
}
info() { printf 'info     %s\n' "$*"; }

case "${1:-}" in
    -h | --help)
        sed -n '2,16p' "$0"
        exit 0
        ;;
esac
if [ "$#" -gt 1 ]; then
    echo "target-diag: expected at most one argument (the SoC)" >&2
    exit 2
fi
soc="${1:-}"

model=""
[ -r "$R/proc/device-tree/model" ] && model="$(tr -d '\0' <"$R/proc/device-tree/model")"

guess=""
case "$model" in
    *J784S4* | *j784s4*) guess=j784s4 ;;
    *J742S2* | *j742s2*) guess=j742s2 ;;
    *J722S* | *j722s*) guess=j722s ;;
    *J721S2* | *j721s2*) guess=j721s2 ;;
    *J721E* | *j721e* | *TDA4VM* | *DRA829*) guess=j721e ;;
esac
[ -z "$soc" ] && soc="$guess"
case "$soc" in
    j721e | j721s2 | j722s | j742s2 | j784s4) ;;
    *)
        echo "target-diag: cannot tell the SoC from model '${model:-unknown}'; pass it as an argument" >&2
        exit 2
        ;;
esac

# Firmware link names from the SDK install rules; j721e uses the prefix j7 and has two C66x cores.
prefix="$soc"
[ "$soc" = "j721e" ] && prefix="j7"
case "$soc" in
    j721e) fwnames="mcu-r5f0_0 main-r5f0_0 main-r5f0_1 main-r5f1_0 main-r5f1_1 c66_0 c66_1 c71_0" ;;
    j721s2) fwnames="mcu-r5f0_0 main-r5f0_0 main-r5f0_1 main-r5f1_0 main-r5f1_1 c71_0 c71_1" ;;
    j722s) fwnames="main-r5f0_0 c71_0 c71_1" ;;
    j742s2) fwnames="mcu-r5f0_0 main-r5f0_0 main-r5f0_1 main-r5f1_0 main-r5f1_1 main-r5f2_0 main-r5f2_1 c71_0 c71_1 c71_2" ;;
    j784s4) fwnames="mcu-r5f0_0 main-r5f0_0 main-r5f0_1 main-r5f1_0 main-r5f1_1 main-r5f2_0 main-r5f2_1 c71_0 c71_1 c71_2 c71_3" ;;
esac

echo "== Board"
info "SoC: $soc; device-tree model: ${model:-unknown}"
if [ -z "$model" ]; then
    warn "no device-tree model: this does not look like a Jacinto board (running on a PC?). Results below are not meaningful"
elif [ -z "$guess" ]; then
    warn "model '$model' is not one of the five supported SoCs; the SoC argument was trusted"
elif [ "$guess" != "$soc" ]; then
    bad "SoC argument is $soc but the board model says $guess"
fi
info "kernel: $(uname -r)"
if [ -r "$R/etc/os-release" ]; then
    info "image: $(sed -n 's/^PRETTY_NAME=//p' "$R/etc/os-release" | tr -d '"')"
fi
[ -r "$R/proc/uptime" ] && info "uptime: $(cut -d' ' -f1 "$R/proc/uptime") s"
if [ "$(id -u 2>/dev/null)" != "0" ] && [ -z "$R" ]; then
    warn "not running as root: dmesg and /proc/iomem may be restricted"
fi

echo
echo "== Remote cores (/sys/class/remoteproc)"
if [ ! -d "$R/sys/class/remoteproc" ]; then
    bad "/sys/class/remoteproc is missing: the kernel has no remoteproc support or the drivers did not load"
else
    count=0
    running=0
    for d in "$R"/sys/class/remoteproc/remoteproc*; do
        [ -d "$d" ] || continue
        count=$((count + 1))
        n="$(cat "$d/name" 2>/dev/null)"
        st="$(cat "$d/state" 2>/dev/null)"
        fw="$(cat "$d/firmware" 2>/dev/null)"
        line="$(basename "$d") $n state=$st firmware=$fw"
        case "$st" in
            running)
                running=$((running + 1))
                ok "$line"
                ;;
            offline) warn "$line (not started)" ;;
            crashed) bad "$line (the core crashed)" ;;
            *) warn "$line" ;;
        esac
    done
    if [ "$count" -eq 0 ]; then
        bad "no remoteproc devices registered"
    else
        info "$running of $count remote cores running"
    fi
fi

echo
echo "== Firmware files (/lib/firmware, link names the SDK installs for $soc)"
for n in $fwnames; do
    f="$R/lib/firmware/$prefix-$n-fw"
    if [ -L "$f" ] && [ -e "$f" ]; then
        ok "$prefix-$n-fw -> $(readlink "$f" | sed 's|.*/||')"
    elif [ -L "$f" ]; then
        bad "$prefix-$n-fw is a dangling link to $(readlink "$f")"
    elif [ -e "$f" ]; then
        warn "$prefix-$n-fw exists but is not a link"
    else
        warn "$prefix-$n-fw is absent (expected only if that core is not built)"
    fi
done

echo
echo "== Kernel messages about remote cores and IPC"
klog=""
klog_ok=0
if [ -n "$R" ]; then
    if [ -r "$R/dmesg.txt" ]; then
        klog="$(cat "$R/dmesg.txt")"
        klog_ok=1
    fi
elif command -v dmesg >/dev/null 2>&1; then
    if klog="$(dmesg 2>&1)" && [ -n "$klog" ]; then
        klog_ok=1
    fi
fi
if [ "$klog_ok" -eq 0 ]; then
    warn "cannot read the kernel log (needs root, or the log is empty); remoteproc and Oops checks were skipped"
else
    printf '%s\n' "$klog" | grep -iE 'remoteproc|rproc|rpmsg|virtio_rpmsg' | tail -n 12
    if printf '%s\n' "$klog" | grep -qiE 'remoteproc.*(crash|fail|error)|failed to (load|start|boot)|firmware.*(not found|failed)'; then
        bad "the kernel log reports a remoteproc or firmware failure (lines above)"
    else
        ok "no remoteproc failure strings in the kernel log"
    fi
    if printf '%s\n' "$klog" | grep -qiE 'Oops|Kernel panic|Unable to handle kernel|BUG:'; then
        bad "kernel Oops or panic text in the kernel log"
    fi
fi

echo
echo "== RPMsg devices"
if [ -d "$R/sys/bus/rpmsg/devices" ]; then
    n="$(ls "$R/sys/bus/rpmsg/devices" 2>/dev/null | wc -l)"
    if [ "$n" -gt 0 ]; then ok "$n rpmsg device(s)"; else warn "no rpmsg devices (cores may not be running yet)"; fi
else
    warn "/sys/bus/rpmsg is absent"
fi

echo
echo "== Shared memory (reserved-memory regions)"
if [ -d "$R/proc/device-tree/reserved-memory" ]; then
    for r in "$R"/proc/device-tree/reserved-memory/*; do
        [ -d "$r" ] && info "$(basename "$r")"
    done | head -n 24
else
    warn "no reserved-memory node in the device tree"
fi

echo
echo "== Memory and load"
grep -E '^(MemTotal|MemAvailable|CmaTotal|CmaFree):' "$R/proc/meminfo" 2>/dev/null | while read -r line; do info "$line"; done
[ -r "$R/proc/loadavg" ] && info "loadavg: $(cut -d' ' -f1-3 "$R/proc/loadavg")"

echo
echo "== Vision apps environment"
if [ -d "$R/opt/vision_apps" ]; then
    ok "/opt/vision_apps present"
    for f in vision_apps_init.sh run_app_tidl.sh; do
        if [ -e "$R/opt/vision_apps/$f" ]; then ok "$f"; else warn "$f missing"; fi
    done
    n="$(ls "$R"/opt/vision_apps/*.out 2>/dev/null | wc -l)"
    if [ "$n" -gt 0 ]; then ok "$n demo executable(s)"; else warn "no *.out demos in /opt/vision_apps"; fi
    if [ -d "$R/opt/vision_apps/test_data" ]; then ok "test_data present"; else warn "test_data missing: most demos need it"; fi
    if [ -z "$R" ]; then
        if ps 2>/dev/null | grep -v grep | grep -q vx_app_arm_remote_log; then
            ok "vx_app_arm_remote_log is running (remote core logs are being collected)"
        else
            warn "vx_app_arm_remote_log is not running: 'source ./vision_apps_init.sh' starts it"
        fi
    fi
else
    warn "/opt/vision_apps absent: not a vision apps image, or the install step was skipped"
fi

echo
if [ "$problems" -gt 0 ]; then
    echo "RESULT: $problems problem(s) found"
    exit 1
fi
echo "RESULT: no problems found by these checks"
exit 0
